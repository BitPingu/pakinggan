from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import models  # noqa: F401
from app.core.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.listening_history import ListeningHistory
from app.models.track import Track


# Prevent application tests from sharing real Redis rate-limit counters.
@pytest.fixture(autouse=True)
def mock_login_rate_limit(monkeypatch, request):
    # Rate-limit unit tests must exercise the real implementation.
    if request.module.__name__.endswith("test_rate_limit"):
        return

    from app.core import rate_limit

    monkeypatch.setattr(
        rate_limit,
        "check_rate_limit",
        lambda **kwargs: (False, 900),
    )


# Creates a database engine for the test session.
@pytest.fixture(scope="session")
def test_engine():
    # Verifies that the test database URL is configured.
    if not settings.TEST_DATABASE_URL:
        pytest.fail("TEST_DATABASE_URL is not configured in .env")

    # Extracts and validates the test database name.
    database_name = make_url(settings.TEST_DATABASE_URL).database

    if database_name != "pakinggan_test":
        pytest.fail(
            "Refusing to run tests: TEST_DATABASE_URL must point to pakinggan_test"
        )

    # Creates an engine connected to the test database.
    engine = create_engine(settings.TEST_DATABASE_URL)

    # Recreates the database schema before running tests.
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    yield engine

    # Removes the test tables and releases the engine resources.
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


# Creates an isolated database session for each test.
@pytest.fixture
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    # Creates a session that uses a savepoint within the test transaction.
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        # Closes the session and rolls back the test transaction.
        session.close()
        transaction.rollback()
        connection.close()


# Creates a FastAPI test client with an overridden database dependency.
@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise

    # Overrides the database dependency for the duration of the test.
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        # Removes the dependency override after the test.
        app.dependency_overrides.clear()


# Creates a test user.
@pytest.fixture
def user(client):
    response = client.post(
        "/api/users/",
        json={
            "username": "gavin",
            "email": "gavin@example.com",
            "password": "securepassword123",
        },
    )
    return response.json()


# Creates a test artist.
@pytest.fixture
def artist(client):
    response = client.post(
        "/api/artists/",
        json={"name": "Radiohead"},
    )
    return response.json()


# Creates a test album associated with the test artist.
@pytest.fixture
def album(client, artist):
    response = client.post(
        "/api/albums/",
        json={
            "title": "OK Computer",
            "artist_id": artist["id"],
        },
    )
    return response.json()


# Creates a test track associated with the test album.
@pytest.fixture
def track(client, album):
    response = client.post(
        "/api/tracks/",
        json={
            "title": "Paranoid Android",
            "duration": 383,
            "artist_id": album["artist_id"],
            "album_id": album["id"],
        },
    )
    return response.json()


# Authenticates the test user and returns their access token.
@pytest.fixture
def auth_headers(client, user):
    response = client.post(
        "/api/users/login",
        json={
            "username": "gavin",
            "password": "securepassword123",
        },
    )

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


# A public profile includes the user's recently played tracks and music metadata.
def test_get_public_profile_with_listening_history(client, user, track, db_session):
    played_at = datetime(2026, 12, 10, 18, 30, tzinfo=timezone.utc)

    db_session.add(
        ListeningHistory(
            user_id=user["id"],
            track_id=track["id"],
            played_at=played_at,
        )
    )
    db_session.flush()

    response = client.get(f"/api/users/{user['username']}")

    assert response.status_code == 200

    data = response.json()

    assert data["username"] == user["username"]
    assert len(data["recent_tracks"]) == 1

    recent_track = data["recent_tracks"][0]

    assert recent_track["title"] == "Paranoid Android"
    assert recent_track["artist"] == "Radiohead"
    assert recent_track["album"] == "OK Computer"
    assert recent_track["played_at"] == played_at.isoformat()

    # The public profile must not expose private account information.
    assert "email" not in data
    assert "id" not in data
    assert "hashed_password" not in data


# Recent listening history is returned newest first and limited to five plays.
def test_get_public_profile_recent_tracks_order_and_limit(
    client, user, artist, db_session
):
    base_time = datetime(2026, 12, 1, tzinfo=timezone.utc)

    tracks = [
        Track(
            title=f"Test Track {index}",
            artist_id=artist["id"],
        )
        for index in range(1, 7)
    ]

    db_session.add_all(tracks)
    db_session.flush()

    history = [
        ListeningHistory(
            user_id=user["id"],
            track_id=track.id,
            played_at=base_time + timedelta(days=index),
        )
        for index, track in enumerate(tracks)
    ]

    db_session.add_all(history)
    db_session.flush()

    response = client.get(f"/api/users/{user['username']}")

    assert response.status_code == 200

    recent_tracks = response.json()["recent_tracks"]

    assert len(recent_tracks) == 5
    assert [track["title"] for track in recent_tracks] == [
        "Test Track 6",
        "Test Track 5",
        "Test Track 4",
        "Test Track 3",
        "Test Track 2",
    ]


# A public profile with no listening history returns an empty list.
def test_get_public_profile_without_listening_history(client, user):
    response = client.get(f"/api/users/{user['username']}")

    assert response.status_code == 200
    assert response.json() == {
        "username": user["username"],
        "recent_tracks": [],
    }


# Tracks without an album can still appear in public listening history.
def test_get_public_profile_track_without_album(client, user, artist, db_session):
    track = Track(
        title="Standalone Track",
        artist_id=artist["id"],
        album_id=None,
    )

    db_session.add(track)
    db_session.flush()

    played_at = datetime(2026, 12, 10, tzinfo=timezone.utc)

    db_session.add(
        ListeningHistory(
            user_id=user["id"],
            track_id=track.id,
            played_at=played_at,
        )
    )
    db_session.flush()

    response = client.get(f"/api/users/{user['username']}")

    assert response.status_code == 200

    recent_track = response.json()["recent_tracks"][0]

    assert recent_track["title"] == "Standalone Track"
    assert recent_track["artist"] == "Radiohead"
    assert recent_track["album"] is None
    assert recent_track["album_image_url"] is None


# A nonexistent username returns 404.
def test_get_public_profile_not_found(client):
    response = client.get("/api/users/nonexistent")

    assert response.status_code == 404
    assert response.json()["detail"] == "Public profile not found."
