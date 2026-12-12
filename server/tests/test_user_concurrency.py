import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event, Lock
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.core.security import (
    create_refresh_token,
    hash_password_reset_token,
    hash_refresh_token,
    verify_password,
)
from app.models.oauth_state import OAuthState
from app.models.refresh_session import RefreshSession
from app.models.user import User
from app.routers import users as users_router
from app.routers.lastfm import validate_lastfm_state
from app.schemas.user import (
    EmailChangeRequest,
    ForgotPasswordRequest,
    PasswordChangeRequest,
    PasswordResetRequest,
    RefreshRequest,
    UserLogin,
)


@pytest.fixture(autouse=True)
def mock_forgot_password_rate_limit(monkeypatch):
    monkeypatch.setattr(
        "app.routers.users.check_rate_limit",
        lambda **kwargs: (False, 3600),
    )


# Concurrent refresh requests using the same token must not both succeed.
def test_concurrent_refresh_requests_only_allow_one_success(
    test_engine,
    monkeypatch,
):
    # Preserve the original token-generation function before intercepting it.
    original_create_access_token = users_router.create_access_token

    # Coordinate both requests so the first holds the refresh-session row lock.
    first_refresh_locked = Event()
    release_first_refresh = Event()
    call_lock = Lock()
    call_count = 0

    # Pause the first request during token generation to keep its transaction open.
    def controlled_create_access_token(*args, **kwargs):
        nonlocal call_count

        with call_lock:
            call_count += 1
            is_first_call = call_count == 1

        if is_first_call:
            first_refresh_locked.set()
            assert release_first_refresh.wait(timeout=10)

        return original_create_access_token(*args, **kwargs)

    # Replace the router's token-generation function with the controlled version.
    monkeypatch.setattr(
        users_router,
        "create_access_token",
        controlled_create_access_token,
    )

    initial_token, initial_hash = create_refresh_token()
    now = datetime.now(timezone.utc)
    user_id = None

    # Commit the user and refresh session so both connections can access them.
    with Session(test_engine) as db:
        user = User(
            username=f"concurrent-{uuid4().hex}",
            email=f"{uuid4().hex}@example.com",
            hashed_password="unused-test-password-hash",
        )
        db.add(user)
        db.flush()
        user_id = user.id

        session = RefreshSession(
            user_id=user.id,
            token_hash=initial_hash,
            created_at=now,
            last_activity_at=now,
            expires_at=now + timedelta(days=7),
            absolute_expires_at=now + timedelta(days=90),
        )
        db.add(session)
        db.commit()
        session_id = session.id

    # Execute a refresh request using its own independent database session.
    def refresh_with_independent_session():
        with Session(test_engine) as db:
            try:
                return users_router.refresh_session(
                    RefreshRequest(refresh_token=initial_token),
                    db=db,
                )
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start the first request and wait until it reaches token generation.
            first = executor.submit(refresh_with_independent_session)
            assert first_refresh_locked.wait(timeout=10)

            # Start the second request while the first holds the session row lock.
            second = executor.submit(refresh_with_independent_session)

            # Wait until PostgreSQL confirms the second request is blocked
            # while trying to acquire the user row lock.
            deadline = monotonic() + 10
            second_is_waiting = False

            while monotonic() < deadline:
                with test_engine.connect() as connection:
                    second_is_waiting = connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                AND query ILIKE '%users%'
                                AND query ILIKE '%FOR UPDATE%'
                            )
                            """
                        )
                    ).scalar_one()

                if second_is_waiting:
                    break

                sleep(0.05)

            assert second_is_waiting, (
                "The second refresh request did not wait for the row lock."
            )

            # Allow the first request to finish and rotate the refresh token.
            release_first_refresh.set()

            first_result = first.result(timeout=10)
            second_result = second.result(timeout=10)

        # Verify that the first request succeeded and the second was rejected.
        assert isinstance(first_result, dict)
        assert isinstance(second_result, HTTPException)
        assert second_result.status_code == 401

        # Confirm that the stored refresh-token hash matches the newly issued token.
        with Session(test_engine) as db:
            stored_session = db.get(RefreshSession, session_id)

            assert stored_session is not None
            assert stored_session.token_hash == hash_refresh_token(
                first_result["refresh_token"]
            )
            assert stored_session.token_hash != initial_hash

    finally:
        # Always release the first request, including when an assertion fails.
        release_first_refresh.set()

        # Remove the committed test user and its associated session.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()


# Concurrent password resets using the same token must not both succeed.
def test_concurrent_password_resets_only_allow_one_success(
    test_engine,
    monkeypatch,
):
    # Coordinate both requests while the first holds the user row lock.
    first_reset_locked = Event()
    release_first_reset = Event()
    call_lock = Lock()
    call_count = 0

    # Preserve the original password-hashing function.
    original_hash_password = users_router.hash_password

    # Pause the first request during password hashing.
    def controlled_hash_password(password):
        nonlocal call_count

        with call_lock:
            call_count += 1
            is_first_call = call_count == 1

        if is_first_call:
            first_reset_locked.set()
            assert release_first_reset.wait(timeout=10)

        return original_hash_password(password)

    # Replace the router's password-hashing function.
    monkeypatch.setattr(
        users_router,
        "hash_password",
        controlled_hash_password,
    )

    reset_token = "concurrent-password-reset-token"
    token_hash = hash_password_reset_token(reset_token)
    user_id = None

    # Commit the user so both independent connections can access the account.
    with Session(test_engine) as db:
        user = User(
            username=f"concurrent-reset-{uuid4().hex}",
            email=f"{uuid4().hex}@example.com",
            hashed_password="unused-test-password-hash",
            password_reset_token_hash=token_hash,
            password_reset_expires_at=datetime.now(timezone.utc)
            + timedelta(minutes=30),
        )
        db.add(user)
        db.commit()
        user_id = user.id

    # Execute a password reset using its own independent database session.
    def reset_with_independent_session(new_password):
        with Session(test_engine) as db:
            try:
                return users_router.reset_password(
                    PasswordResetRequest(
                        token=reset_token,
                        new_password=new_password,
                    ),
                    db=db,
                )
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start the first request and wait until it reaches password hashing.
            first = executor.submit(
                reset_with_independent_session,
                "first-new-password123",
            )
            assert first_reset_locked.wait(timeout=10)

            # Start the second request while the first holds the user row lock.
            second = executor.submit(
                reset_with_independent_session,
                "second-new-password123",
            )

            # Wait until PostgreSQL confirms the second request is blocked
            # while trying to acquire the user row lock.
            deadline = monotonic() + 10
            second_is_waiting = False

            while monotonic() < deadline:
                with test_engine.connect() as connection:
                    second_is_waiting = connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                  AND query ILIKE '%password_reset_token_hash%'
                            )
                            """
                        )
                    ).scalar_one()

                if second_is_waiting:
                    break

                sleep(0.05)

            assert second_is_waiting, (
                "The second password-reset request did not wait for the row lock."
            )

            # Allow the first request to finish and consume the reset token.
            release_first_reset.set()

            first_result = first.result(timeout=10)
            second_result = second.result(timeout=10)

        # Verify that the first request succeeded and the second was rejected.
        assert isinstance(first_result, dict)
        assert isinstance(second_result, HTTPException)
        assert second_result.status_code == 400

        # Confirm that the first request changed the password and consumed the token.
        with Session(test_engine) as db:
            stored_user = db.get(User, user_id)

            assert stored_user is not None
            assert verify_password(
                "first-new-password123",
                stored_user.hashed_password,
            )
            assert stored_user.password_reset_token_hash is None
            assert stored_user.password_reset_expires_at is None
            assert stored_user.token_version == 1

    finally:
        # Always release the first request, including when an assertion fails.
        release_first_reset.set()

        # Remove the committed test user and its associated records.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()


# Concurrent password changes using the same current password must not both succeed.
def test_concurrent_password_changes_only_allow_one_success(
    test_engine,
    monkeypatch,
):
    # Preserve the original hashing function before intercepting it.
    original_hash_password = users_router.hash_password

    # Coordinate both requests so the first holds the user row lock.
    first_change_locked = Event()
    release_first_change = Event()
    call_lock = Lock()
    call_count = 0

    # Pause the first password hash operation to keep its transaction open.
    def controlled_hash_password(password):
        nonlocal call_count

        with call_lock:
            call_count += 1
            is_first_call = call_count == 1

        if is_first_call:
            first_change_locked.set()
            assert release_first_change.wait(timeout=10)

        return original_hash_password(password)

    # Replace the router's hashing function with the controlled version.
    monkeypatch.setattr(
        users_router,
        "hash_password",
        controlled_hash_password,
    )

    original_password = "original-password123"
    first_new_password = "first-new-password123"
    second_new_password = "second-new-password123"
    user_id = None

    # Commit the user so both independent connections can access the account.
    with Session(test_engine) as db:
        user = User(
            username=f"concurrent-change-{uuid4().hex}",
            email=f"{uuid4().hex}@example.com",
            hashed_password=original_hash_password(original_password),
        )
        db.add(user)
        db.commit()
        user_id = user.id

    # Execute a password change using its own independent database session.
    def change_with_independent_session(new_password):
        with Session(test_engine) as db:
            try:
                # Load the authenticated user within this request's session.
                current_user = db.get(User, user_id)

                return users_router.change_password(
                    PasswordChangeRequest(
                        current_password=original_password,
                        new_password=new_password,
                    ),
                    current_user=current_user,
                    db=db,
                )
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start the first request and wait until it reaches password hashing.
            first = executor.submit(
                change_with_independent_session,
                first_new_password,
            )
            assert first_change_locked.wait(timeout=10)

            # Start the second request while the first holds the user row lock.
            second = executor.submit(
                change_with_independent_session,
                second_new_password,
            )

            # Wait until PostgreSQL confirms the second request is blocked
            # while trying to acquire the user row lock.
            deadline = monotonic() + 10
            second_is_waiting = False

            while monotonic() < deadline:
                with test_engine.connect() as connection:
                    second_is_waiting = connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                  AND query ILIKE '%users%'
                                  AND query ILIKE '%FOR UPDATE%'
                            )
                            """
                        )
                    ).scalar_one()

                if second_is_waiting:
                    break

                sleep(0.05)

            assert second_is_waiting, (
                "The second password-change request did not wait for the row lock."
            )

            # Allow the first request to finish and commit its password change.
            release_first_change.set()

            first_result = first.result(timeout=10)
            second_result = second.result(timeout=10)

        # Verify that the first request succeeded and the second was rejected.
        assert isinstance(first_result, dict)
        assert isinstance(second_result, HTTPException)
        assert second_result.status_code == 401

        # Confirm that only the first request changed the password and
        # invalidated existing authentication tokens.
        with Session(test_engine) as db:
            stored_user = db.get(User, user_id)

            assert stored_user is not None
            assert verify_password(
                first_new_password,
                stored_user.hashed_password,
            )
            assert not verify_password(
                second_new_password,
                stored_user.hashed_password,
            )
            assert stored_user.token_version == 1
            assert stored_user.password_reset_token_hash is None
            assert stored_user.password_reset_expires_at is None

    finally:
        # Always release the first request, including when an assertion fails.
        release_first_change.set()

        # Remove the committed test user and its associated records.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()


# Concurrent email changes must not allow two users to claim the same email.
def test_concurrent_email_changes_only_allow_one_success(test_engine):
    original_password = "original-password123"
    shared_email = f"{uuid4().hex}@example.com"
    user_ids = []

    # Create two independent accounts with the same original password.
    with Session(test_engine) as db:
        users = [
            User(
                username=f"concurrent-email-{uuid4().hex}",
                email=f"{uuid4().hex}@example.com",
                hashed_password=users_router.hash_password(original_password),
            )
            for _ in range(2)
        ]

        db.add_all(users)
        db.commit()
        user_ids = [user.id for user in users]

    # Coordinate both requests immediately after their duplicate-email checks.
    duplicate_checks_complete = Event()
    query_lock = Lock()
    duplicate_check_count = 0

    # Pause each request until both duplicate-email queries have completed.
    def synchronize_duplicate_checks(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        nonlocal duplicate_check_count

        normalized_statement = statement.upper()

        if (
            normalized_statement.lstrip().startswith("SELECT")
            and "FROM USERS" in normalized_statement
            and "WHERE USERS.EMAIL" in normalized_statement
        ):
            with query_lock:
                duplicate_check_count += 1

                if duplicate_check_count == 2:
                    duplicate_checks_complete.set()

            assert duplicate_checks_complete.wait(timeout=10), (
                "Both duplicate-email checks did not complete."
            )

    # Register the synchronization callback on the test database engine.
    event.listen(
        test_engine,
        "after_cursor_execute",
        synchronize_duplicate_checks,
    )

    # Execute an email change using its own independent database session.
    def change_email_with_independent_session(user_id):
        with Session(test_engine) as db:
            try:
                current_user = db.get(User, user_id)

                return users_router.change_email(
                    EmailChangeRequest(
                        email=shared_email,
                        current_password=original_password,
                    ),
                    current_user=current_user,
                    db=db,
                )
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start both requests independently.
            first = executor.submit(
                change_email_with_independent_session,
                user_ids[0],
            )
            second = executor.submit(
                change_email_with_independent_session,
                user_ids[1],
            )

            first_result = first.result(timeout=15)
            second_result = second.result(timeout=15)

        # Exactly one request should succeed.
        results = [first_result, second_result]
        successful_results = [result for result in results if isinstance(result, dict)]
        rejected_results = [
            result for result in results if isinstance(result, HTTPException)
        ]

        assert len(successful_results) == 1
        assert len(rejected_results) == 1
        assert rejected_results[0].status_code == 409

        # Confirm that exactly one account owns the requested email.
        with Session(test_engine) as db:
            matching_users = db.query(User).filter(User.email == shared_email).all()

            assert len(matching_users) == 1
            assert matching_users[0].id in user_ids

    finally:
        # Remove the SQLAlchemy event listener.
        event.remove(
            test_engine,
            "after_cursor_execute",
            synchronize_duplicate_checks,
        )

        # Remove both committed test accounts.
        with Session(test_engine) as db:
            for user_id in user_ids:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)

            db.commit()


# Concurrent username changes must not allow two users to claim the same username.
def test_concurrent_username_changes_only_allow_one_success(test_engine):
    original_password = "original-password123"
    shared_username = f"shared-{uuid4().hex}"
    user_ids = []

    # Create two independent accounts with the same original password.
    with Session(test_engine) as db:
        users = [
            User(
                username=f"old-{uuid4().hex}",
                email=f"{uuid4().hex}@example.com",
                hashed_password=users_router.hash_password(original_password),
            )
            for _ in range(2)
        ]

        db.add_all(users)
        db.commit()
        user_ids = [user.id for user in users]

    # Coordinate both requests immediately after their duplicate-username checks.
    duplicate_checks_complete = Event()
    query_lock = Lock()
    duplicate_check_count = 0

    # Pause each request until both duplicate-username queries have completed.
    def synchronize_duplicate_checks(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        nonlocal duplicate_check_count

        normalized_statement = statement.upper()

        if (
            normalized_statement.lstrip().startswith("SELECT")
            and "FROM USERS" in normalized_statement
            and "WHERE USERS.USERNAME" in normalized_statement
        ):
            with query_lock:
                duplicate_check_count += 1

                if duplicate_check_count == 2:
                    duplicate_checks_complete.set()

            assert duplicate_checks_complete.wait(timeout=10), (
                "Both duplicate-username checks did not complete."
            )

    # Register the synchronization callback on the test database engine.
    event.listen(
        test_engine,
        "after_cursor_execute",
        synchronize_duplicate_checks,
    )

    # Execute a username change using its own independent database session.
    def change_username_with_independent_session(user_id):
        with Session(test_engine) as db:
            try:
                current_user = db.get(User, user_id)

                return users_router.change_username(
                    users_router.UsernameChangeRequest(
                        username=shared_username,
                        current_password=original_password,
                    ),
                    current_user=current_user,
                    db=db,
                )
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start both requests independently.
            first = executor.submit(
                change_username_with_independent_session,
                user_ids[0],
            )
            second = executor.submit(
                change_username_with_independent_session,
                user_ids[1],
            )

            first_result = first.result(timeout=15)
            second_result = second.result(timeout=15)

        # Exactly one request should succeed.
        results = [first_result, second_result]
        successful_results = [result for result in results if isinstance(result, dict)]
        rejected_results = [
            result for result in results if isinstance(result, HTTPException)
        ]

        assert len(successful_results) == 1
        assert len(rejected_results) == 1
        assert rejected_results[0].status_code == 409

        # Confirm that exactly one account owns the requested username.
        with Session(test_engine) as db:
            matching_users = (
                db.query(User).filter(User.username == shared_username).all()
            )

            assert len(matching_users) == 1
            assert matching_users[0].id in user_ids

    finally:
        # Remove the SQLAlchemy event listener.
        event.remove(
            test_engine,
            "after_cursor_execute",
            synchronize_duplicate_checks,
        )

        # Remove both committed test accounts.
        with Session(test_engine) as db:
            for user_id in user_ids:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)

            db.commit()


# A password change must revoke a refresh session created by a concurrent login.
def test_concurrent_login_and_password_change_revoke_login_session(
    test_engine,
    monkeypatch,
):
    # Preserve the original token-generation function.
    original_create_access_token = users_router.create_access_token

    # Coordinate both requests while login holds the user row lock.
    first_login_locked = Event()
    release_first_login = Event()

    # Pause login during token generation after it has acquired the user row lock.
    def controlled_create_access_token(*args, **kwargs):
        first_login_locked.set()
        assert release_first_login.wait(timeout=10)

        return original_create_access_token(*args, **kwargs)

    # Replace the router's token-generation function.
    monkeypatch.setattr(
        users_router,
        "create_access_token",
        controlled_create_access_token,
    )

    original_password = "original-password123"
    new_password = "new-password123"
    user_id = None

    # Commit the user so both independent connections can access the account.
    with Session(test_engine) as db:
        user = User(
            username=f"concurrent-login-{uuid4().hex}",
            email=f"{uuid4().hex}@example.com",
            hashed_password=users_router.hash_password(original_password),
        )
        db.add(user)
        db.commit()
        user_id = user.id

    # Execute login using its own independent database session.
    def login_with_independent_session():
        with Session(test_engine) as db:
            try:
                return users_router.login(
                    UserLogin(
                        username=user.username,
                        password=original_password,
                    ),
                    db=db,
                )
            except HTTPException as exc:
                return exc

    # Execute a password change using its own independent database session.
    def change_password_with_independent_session():
        with Session(test_engine) as db:
            try:
                current_user = db.get(User, user_id)

                return users_router.change_password(
                    PasswordChangeRequest(
                        current_password=original_password,
                        new_password=new_password,
                    ),
                    current_user=current_user,
                    db=db,
                )
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start login and wait until it holds the user row lock.
            login_future = executor.submit(login_with_independent_session)
            assert first_login_locked.wait(timeout=10)

            # Start the password change while login holds the user row lock.
            password_future = executor.submit(change_password_with_independent_session)

            # Wait until PostgreSQL confirms the password change is blocked
            # while trying to acquire the user row lock.
            deadline = monotonic() + 10
            password_change_is_waiting = False

            while monotonic() < deadline:
                with test_engine.connect() as connection:
                    password_change_is_waiting = connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                  AND query ILIKE '%users%'
                                  AND query ILIKE '%FOR UPDATE%'
                            )
                            """
                        )
                    ).scalar_one()

                if password_change_is_waiting:
                    break

                sleep(0.05)

            assert password_change_is_waiting, (
                "The password-change request did not wait for the login row lock."
            )

            # Allow login to finish creating its refresh session.
            release_first_login.set()

            login_result = login_future.result(timeout=10)
            password_result = password_future.result(timeout=10)

        # Confirm that both operations completed successfully.
        assert isinstance(login_result, dict)
        assert isinstance(password_result, dict)

        # Confirm that the password change invalidated the login access token.
        with Session(test_engine) as db:
            stored_user = db.get(User, user_id)

            assert stored_user is not None
            assert verify_password(new_password, stored_user.hashed_password)
            assert stored_user.token_version == 1

            # Confirm that the refresh session created by login was revoked.
            stored_session = (
                db.query(RefreshSession)
                .filter(
                    RefreshSession.user_id == user_id,
                    RefreshSession.token_hash
                    == hash_refresh_token(login_result["refresh_token"]),
                )
                .first()
            )

            assert stored_session is not None
            assert stored_session.revoked_at is not None

    finally:
        # Always release login, including when an assertion fails.
        release_first_login.set()

        # Remove the committed test user and its associated records.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()


# Logout must revoke a session even if a concurrent refresh rotates its token.
def test_concurrent_refresh_and_logout_revoke_rotated_session(
    test_engine,
    monkeypatch,
):
    # Preserve the original token-generation function.
    original_create_access_token = users_router.create_access_token

    # Coordinate both requests while refresh holds the user row lock.
    first_refresh_locked = Event()
    release_first_refresh = Event()

    # Pause refresh during token generation after it acquires the user lock.
    def controlled_create_access_token(*args, **kwargs):
        first_refresh_locked.set()
        assert release_first_refresh.wait(timeout=10)

        return original_create_access_token(*args, **kwargs)

    # Replace the router's token-generation function.
    monkeypatch.setattr(
        users_router,
        "create_access_token",
        controlled_create_access_token,
    )

    initial_token, initial_hash = create_refresh_token()
    now = datetime.now(timezone.utc)
    user_id = None

    # Commit the user and refresh session for both independent connections.
    with Session(test_engine) as db:
        user = User(
            username=f"concurrent-logout-{uuid4().hex}",
            email=f"{uuid4().hex}@example.com",
            hashed_password="unused-test-password-hash",
        )
        db.add(user)
        db.flush()
        user_id = user.id

        session = RefreshSession(
            user_id=user.id,
            token_hash=initial_hash,
            created_at=now,
            last_activity_at=now,
            expires_at=now + timedelta(days=7),
            absolute_expires_at=now + timedelta(days=90),
        )
        db.add(session)
        db.commit()
        session_id = session.id

    # Execute refresh using its own independent database session.
    def refresh_with_independent_session():
        with Session(test_engine) as db:
            try:
                return users_router.refresh_session(
                    RefreshRequest(refresh_token=initial_token),
                    db=db,
                )
            except HTTPException as exc:
                return exc

    # Execute logout using its own independent database session.
    def logout_with_independent_session():
        with Session(test_engine) as db:
            try:
                return users_router.logout(
                    RefreshRequest(refresh_token=initial_token),
                    db=db,
                )
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start refresh and wait until it holds the user row lock.
            refresh_future = executor.submit(refresh_with_independent_session)
            assert first_refresh_locked.wait(timeout=10)

            # Start logout while refresh holds the user row lock.
            logout_future = executor.submit(logout_with_independent_session)

            # Wait until PostgreSQL confirms logout is blocked on the user row.
            deadline = monotonic() + 10
            logout_is_waiting = False

            while monotonic() < deadline:
                with test_engine.connect() as connection:
                    logout_is_waiting = connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                  AND query ILIKE '%users%'
                                  AND query ILIKE '%FOR UPDATE%'
                            )
                            """
                        )
                    ).scalar_one()

                if logout_is_waiting:
                    break

                sleep(0.05)

            assert logout_is_waiting, (
                "The logout request did not wait for the refresh user lock."
            )

            # Allow refresh to rotate the token and commit.
            release_first_refresh.set()

            refresh_result = refresh_future.result(timeout=10)
            logout_result = logout_future.result(timeout=10)

        # Confirm that refresh succeeded and logout completed.
        assert isinstance(refresh_result, dict)
        assert logout_result is None

        # Confirm that logout revoked the session despite the token rotation.
        with Session(test_engine) as db:
            stored_session = db.get(RefreshSession, session_id)

            assert stored_session is not None
            assert stored_session.token_hash == hash_refresh_token(
                refresh_result["refresh_token"]
            )
            assert stored_session.token_hash != initial_hash
            assert stored_session.revoked_at is not None

    finally:
        # Always release refresh, including when an assertion fails.
        release_first_refresh.set()

        # Remove the committed test user and associated records.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()


# Concurrent password-reset requests must serialize on the user row.
def test_concurrent_forgot_password_requests_lock_user(
    test_engine,
    monkeypatch,
):
    original_create_password_reset_token = users_router.create_password_reset_token

    first_request_locked = Event()
    release_first_request = Event()

    # Pause the first request after it has acquired the user lock.
    def controlled_create_password_reset_token(*args, **kwargs):
        first_request_locked.set()
        assert release_first_request.wait(timeout=10)

        return original_create_password_reset_token(*args, **kwargs)

    monkeypatch.setattr(
        users_router,
        "create_password_reset_token",
        controlled_create_password_reset_token,
    )
    monkeypatch.setattr(
        users_router,
        "send_password_reset_email",
        lambda *args, **kwargs: None,
    )

    user_id = None

    # Create an account for the concurrent requests.
    with Session(test_engine) as db:
        user = User(
            username=f"concurrent-forgot-{uuid4().hex}",
            email=f"{uuid4().hex}@example.com",
            hashed_password="unused-test-password-hash",
        )
        db.add(user)
        db.commit()

        user_id = user.id
        email = user.email

    def request_password_reset():
        with Session(test_engine) as db:
            return users_router.forgot_password(
                ForgotPasswordRequest(email=email),
                db=db,
            )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start the first request and wait until it reaches token creation.
            first_future = executor.submit(request_password_reset)
            assert first_request_locked.wait(timeout=10)

            # Start the second request while the first is paused.
            second_future = executor.submit(request_password_reset)

            # Verify that the second request is waiting for the user row lock.
            deadline = monotonic() + 10
            second_request_is_waiting = False

            while monotonic() < deadline:
                with test_engine.connect() as connection:
                    second_request_is_waiting = connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                  AND query ILIKE '%users%'
                                  AND query ILIKE '%FOR UPDATE%'
                            )
                            """
                        )
                    ).scalar_one()

                if second_request_is_waiting:
                    break

                sleep(0.05)

            assert second_request_is_waiting, (
                "The second password-reset request did not wait for the user row lock."
            )

            # Allow the first request to finish before the second proceeds.
            release_first_request.set()

            first_result = first_future.result(timeout=10)
            second_result = second_future.result(timeout=10)

        assert first_result == second_result
        assert first_result["message"] == (
            "If an account exists with that email, a password-reset link will be sent."
        )

    finally:
        release_first_request.set()

        # Remove the test account.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()


# A failed older email request must not clear a newer reset token.
def test_forgot_password_failure_does_not_clear_newer_token(
    test_engine,
    monkeypatch,
):
    first_email_started = Event()
    release_first_email = Event()
    email_call_lock = Lock()
    email_call_count = 0

    # Make the first email fail only after the second request has completed.
    def controlled_send_email(email, reset_url):
        nonlocal email_call_count

        with email_call_lock:
            email_call_count += 1
            call_number = email_call_count

        if call_number == 1:
            first_email_started.set()
            assert release_first_email.wait(timeout=10)
            raise RuntimeError("Simulated email delivery failure.")

        return None

    monkeypatch.setattr(
        users_router,
        "send_password_reset_email",
        controlled_send_email,
    )

    user_id = None

    # Create an account for both requests.
    with Session(test_engine) as db:
        user = User(
            username=f"email-fail-{uuid4().hex[:12]}",
            email=f"{uuid4().hex}@example.com",
            hashed_password="unused-test-password-hash",
        )
        db.add(user)
        db.commit()

        user_id = user.id
        email = user.email

    def request_password_reset():
        with Session(test_engine) as db:
            return users_router.forgot_password(
                ForgotPasswordRequest(email=email),
                db=db,
            )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # The first request saves its token, then pauses during email delivery.
            first_future = executor.submit(request_password_reset)
            assert first_email_started.wait(timeout=10)

            # The second request issues a newer token and sends its email.
            second_future = executor.submit(request_password_reset)
            second_result = second_future.result(timeout=10)

            assert second_result["message"] == (
                "If an account exists with that email, "
                "a password-reset link will be sent."
            )

            # Capture the newer token before allowing the first email to fail.
            with Session(test_engine) as db:
                user = db.get(User, user_id)
                newer_token_hash = user.password_reset_token_hash

                assert newer_token_hash is not None

            release_first_email.set()
            first_result = first_future.result(timeout=10)

        assert first_result == second_result

        # The failed first request must not clear the newer token.
        with Session(test_engine) as db:
            user = db.get(User, user_id)

            assert user.password_reset_token_hash == newer_token_hash
            assert user.password_reset_expires_at is not None

    finally:
        release_first_email.set()

        # Remove the test account.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()


# Concurrent callbacks using the same OAuth state must only allow one success.
def test_concurrent_oauth_state_consumption_only_allows_one_success(test_engine):
    first_state_locked = Event()
    release_first_state = Event()
    call_lock = Lock()
    call_count = 0

    state = secrets.token_urlsafe(32)
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    user_id = None

    # Create a user and OAuth state accessible to independent sessions.
    with Session(test_engine) as db:
        user = User(
            username=f"concurrent-oauth-{uuid4().hex}",
            email=f"{uuid4().hex}@example.com",
            hashed_password="unused-test-password-hash",
        )
        db.add(user)
        db.flush()
        user_id = user.id

        oauth_state = OAuthState(
            user_id=user.id,
            state_hash=state_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        db.add(oauth_state)
        db.commit()

    # Pause the first request after PostgreSQL grants its row lock.
    def synchronize_state_queries(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        nonlocal call_count

        normalized_statement = statement.upper()

        if (
            normalized_statement.lstrip().startswith("SELECT")
            and "FROM OAUTH_STATES" in normalized_statement
            and "FOR UPDATE" in normalized_statement
        ):
            with call_lock:
                call_count += 1
                is_first_call = call_count == 1

            if is_first_call:
                first_state_locked.set()
                assert release_first_state.wait(timeout=10)

    # Register the synchronization callback.
    event.listen(
        test_engine,
        "after_cursor_execute",
        synchronize_state_queries,
    )

    # Consume the state using an independent database session.
    def consume_state():
        with Session(test_engine) as db:
            try:
                return validate_lastfm_state(state, db)
            except HTTPException as exc:
                return exc

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            # Start the first callback and wait until it holds the row lock.
            first = executor.submit(consume_state)
            assert first_state_locked.wait(timeout=10)

            # Start the second callback while the first holds the lock.
            second = executor.submit(consume_state)

            # Verify that PostgreSQL confirms the second query is waiting.
            deadline = monotonic() + 10
            second_is_waiting = False

            while monotonic() < deadline:
                with test_engine.connect() as connection:
                    second_is_waiting = connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                  AND query ILIKE '%oauth_states%'
                                  AND query ILIKE '%FOR UPDATE%'
                            )
                            """
                        )
                    ).scalar_one()

                if second_is_waiting:
                    break

                sleep(0.05)

            assert second_is_waiting, (
                "The second OAuth callback did not wait for the state row lock."
            )

            # Allow the first callback to consume and commit the state.
            release_first_state.set()

            first_result = first.result(timeout=10)
            second_result = second.result(timeout=10)

        # Only the first callback should successfully consume the state.
        assert first_result == user_id
        assert isinstance(second_result, HTTPException)
        assert second_result.status_code == 400

        # Confirm that the OAuth state was deleted.
        with Session(test_engine) as db:
            stored_state = (
                db.query(OAuthState).filter(OAuthState.state_hash == state_hash).first()
            )
            assert stored_state is None

    finally:
        # Always release the first callback and remove the event listener.
        release_first_state.set()
        event.remove(
            test_engine,
            "after_cursor_execute",
            synchronize_state_queries,
        )

        # Remove the committed test user.
        with Session(test_engine) as db:
            if user_id is not None:
                test_user = db.get(User, user_id)

                if test_user is not None:
                    db.delete(test_user)
                    db.commit()
