from app.core.security import (
    DUMMY_PASSWORD_HASH,
    decode_access_token,
    verify_password,
)
from app.models.user import User


# successful user registration
def test_create_user(client, db_session):
    response = client.post(
        "/api/users/",
        json={
            "username": "gavin",
            "email": "gavin@example.com",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 201

    # verify account creation
    data = response.json()

    assert data["username"] == "gavin"
    assert data["email"] == "gavin@example.com"

    # passwords shouldn't be exposed
    assert "password" not in data
    assert "hashed_password" not in data

    user = db_session.query(User).filter(User.username == "gavin").first()

    assert user is not None
    assert user.hashed_password != "securepassword123"


# duplicate usernames
def test_create_user_duplicate_username(client, user):
    response = client.post(
        "/api/users/",
        json={
            "username": user["username"],
            "email": "another@example.com",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Username or email already registered."


# duplicate email addresses
def test_create_user_duplicate_email(client, user):
    response = client.post(
        "/api/users/",
        json={
            "username": "another_user",
            "email": user["email"],
            "password": "securepassword123",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Username or email already registered."


# password validation
def test_create_user_short_password(client):
    response = client.post(
        "/api/users/",
        json={
            "username": "another_user",
            "email": "another@example.com",
            "password": "short",
        },
    )

    # rejected by min_length=8
    assert response.status_code == 422


# whitespace name
def test_create_user_whitespace_username(client):
    response = client.post(
        "/api/users/",
        json={
            "username": "   ",
            "email": "another@example.com",
            "password": "securepassword123",
        },
    )

    # rejected by trim
    assert response.status_code == 422


# whitespace trimming
def test_create_user_trims_username(client):
    response = client.post(
        "/api/users/",
        json={
            "username": "  gavin  ",
            "email": "gavin@example.com",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 201
    assert response.json()["username"] == "gavin"


# invalid email address
def test_create_user_invalid_email(client):
    response = client.post(
        "/api/users/",
        json={
            "username": "gavin",
            "email": "not-an-email",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 422


# username too short
def test_create_user_username_too_short(client):
    response = client.post(
        "/api/users/",
        json={
            "username": "ab",
            "email": "gavin@example.com",
            "password": "securepassword123",
        },
    )

    # rejected by min_length=3
    assert response.status_code == 422


# username too long
def test_create_user_username_too_long(client):
    response = client.post(
        "/api/users/",
        json={
            "username": "a" * 51,
            "email": "gavin@example.com",
            "password": "securepassword123",
        },
    )

    # rejected by max_length=50
    assert response.status_code == 422


# registration is rejected when the IP rate limit is exceeded
def test_create_user_rate_limited(client, monkeypatch):
    from app.core import rate_limit

    def mock_check_rate_limit(**kwargs):
        assert kwargs["scope"] == "register"
        assert kwargs["limit"] == 5
        assert kwargs["window_seconds"] == 900
        return True, 120

    monkeypatch.setattr(rate_limit, "check_rate_limit", mock_check_rate_limit)

    response = client.post(
        "/api/users/",
        json={
            "username": "gavin",
            "email": "gavin@example.com",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "Too many requests. Please try again later."
    assert response.headers["Retry-After"] == "120"


# password verification
def test_create_user_password_hash(client, db_session):
    client.post(
        "/api/users/",
        json={
            "username": "gavin",
            "email": "gavin@example.com",
            "password": "securepassword123",
        },
    )

    user = db_session.query(User).filter(User.username == "gavin").first()

    assert user is not None
    assert verify_password("securepassword123", user.hashed_password)  # successful
    assert not verify_password("wrong-password", user.hashed_password)  # unsuccessful


# valid credentials return an access token
def test_login_success(client, user):
    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 200
    assert "access_token" in response.json()
    assert response.json()["token_type"] == "bearer"


# an incorrect password returns 401
def test_login_incorrect_password(client, user):
    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "wrongpassword",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username or password."


# a nonexistent username also returns 401
def test_login_nonexistent_user(client):
    response = client.post(
        "/api/users/login",
        json={
            "username": "unknown",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username or password."


# Password verification still occurs when the username doesn't exist.
def test_login_nonexistent_user_verifies_dummy_hash(client, monkeypatch):
    from app.routers import users as users_router

    verification_calls = []

    def mock_verify_password(password, hashed_password):
        verification_calls.append(hashed_password)
        return False

    monkeypatch.setattr(users_router, "verify_password", mock_verify_password)

    response = client.post(
        "/api/users/login",
        json={
            "username": "unknown",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 401
    assert verification_calls == [DUMMY_PASSWORD_HASH]


# user can retrieve their own profile (valid token)
def test_get_current_user(client, user):
    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )

    token = response.json()["access_token"]

    response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == user["id"]
    assert response.json()["username"] == user["username"]


# request is rejected (no token)
def test_get_current_user_unauthenticated(client):
    response = client.get("/api/users/me")

    assert response.status_code == 401


# request is rejected (invalid token)
def test_get_current_user_invalid_token(client):
    response = client.get(
        "/api/users/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


# access tokens include the user's current token version
def test_login_token_version(client, user):
    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )

    token = response.json()["access_token"]

    payload = decode_access_token(token)

    assert payload["ver"] == 0


# previously issued access tokens are rejected after token version changes
def test_get_current_user_invalidated_token(client, user, db_session):
    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )

    token = response.json()["access_token"]

    user_record = db_session.query(User).filter(User.id == user["id"]).first()
    user_record.token_version += 1
    db_session.commit()

    response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


# login is rejected when the IP rate limit is exceeded
def test_login_rate_limited(client, monkeypatch):
    from app.core import rate_limit

    def mock_check_rate_limit(**kwargs):
        return True, 120

    monkeypatch.setattr(rate_limit, "check_rate_limit", mock_check_rate_limit)

    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "Too many requests. Please try again later."
    assert response.headers["Retry-After"] == "120"
