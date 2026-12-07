from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event, Lock
from time import monotonic, sleep
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.core.security import (
    create_refresh_token,
    hash_password_reset_token,
    hash_refresh_token,
    verify_password,
)
from app.models.refresh_session import RefreshSession
from app.models.user import User
from app.routers import users as users_router
from app.schemas.user import (
    EmailChangeRequest,
    PasswordChangeRequest,
    PasswordResetRequest,
    RefreshRequest,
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
            # while trying to acquire the refresh-session row lock.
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
                                  AND query ILIKE '%refresh_sessions%'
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
