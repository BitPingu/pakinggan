from datetime import datetime, timezone

import pytest

from app.models.collection_associations import user_artists
from app.models.listening_history import ListeningHistory


# Retrieves an empty personal collection.
def test_get_empty_collection(client, auth_headers):
    response = client.get(
        "/api/collection/",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "artists": [],
        "albums": [],
        "tracks": [],
    }


# Retrieves all artists, albums, and tracks saved by the authenticated user.
def test_get_collection(client, artist, album, track, auth_headers):
    # Adds an artist, album, and track to the collection.
    for category, item in (
        ("artists", artist),
        ("albums", album),
        ("tracks", track),
    ):
        response = client.post(
            f"/api/collection/{category}/{item['id']}",
            headers=auth_headers,
        )

        assert response.status_code == 204

    # Retrieves the user's personal collection.
    response = client.get(
        "/api/collection/",
        headers=auth_headers,
    )

    assert response.status_code == 200

    collection = response.json()

    assert [item["id"] for item in collection["artists"]] == [artist["id"]]
    assert [item["id"] for item in collection["albums"]] == [album["id"]]
    assert [item["id"] for item in collection["tracks"]] == [track["id"]]


# Only returns collection items belonging to the authenticated user.
def test_get_only_own_collection(client, user, artist, db_session, auth_headers):
    # Creates a second user.
    second_user_response = client.post(
        "/api/users/",
        json={
            "username": "anotheruser",
            "email": "another@example.com",
            "password": "securepassword123",
        },
    )

    assert second_user_response.status_code == 201
    second_user = second_user_response.json()

    # Adds an artist to the second user's collection.
    db_session.execute(
        user_artists.insert().values(
            user_id=second_user["id"],
            artist_id=artist["id"],
        )
    )
    db_session.flush()

    # Retrieves the first user's collection.
    response = client.get(
        "/api/collection/",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "artists": [],
        "albums": [],
        "tracks": [],
    }


# Prevents duplicate artists, albums, and tracks in a user's collection.
def test_add_duplicate_collection_items(client, artist, album, track, auth_headers):
    for category, item in (
        ("artists", artist),
        ("albums", album),
        ("tracks", track),
    ):
        # Adds the same item twice.
        for _ in range(2):
            response = client.post(
                f"/api/collection/{category}/{item['id']}",
                headers=auth_headers,
            )

            assert response.status_code == 204

    # Verifies that each item only appears once.
    response = client.get(
        "/api/collection/",
        headers=auth_headers,
    )

    assert response.status_code == 200

    collection = response.json()

    assert len(collection["artists"]) == 1
    assert len(collection["albums"]) == 1
    assert len(collection["tracks"]) == 1


# Removes artists, albums, and tracks from the user's collection.
def test_remove_collection_items(client, artist, album, track, auth_headers):
    for category, item in (
        ("artists", artist),
        ("albums", album),
        ("tracks", track),
    ):
        # Adds the item to the collection.
        response = client.post(
            f"/api/collection/{category}/{item['id']}",
            headers=auth_headers,
        )

        assert response.status_code == 204

        # Removes the item from the collection.
        response = client.delete(
            f"/api/collection/{category}/{item['id']}",
            headers=auth_headers,
        )

        assert response.status_code == 204

    # Verifies that the collection is empty.
    response = client.get(
        "/api/collection/",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "artists": [],
        "albums": [],
        "tracks": [],
    }


# Allows removing an item that is not already in the collection.
def test_remove_unsaved_collection_item(client, artist, auth_headers):
    response = client.delete(
        f"/api/collection/artists/{artist['id']}",
        headers=auth_headers,
    )

    assert response.status_code == 204


# Returns 404 when adding or removing a nonexistent catalogue item.
@pytest.mark.parametrize(
    ("method", "category"),
    [
        ("post", "artists"),
        ("delete", "artists"),
        ("post", "albums"),
        ("delete", "albums"),
        ("post", "tracks"),
        ("delete", "tracks"),
    ],
)
def test_collection_item_not_found(client, auth_headers, method, category):
    response = getattr(client, method)(
        f"/api/collection/{category}/999999",
        headers=auth_headers,
    )

    assert response.status_code == 404


# Requires authentication for every collection endpoint.
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/collection/"),
        ("post", "/api/collection/artists/1"),
        ("delete", "/api/collection/artists/1"),
        ("post", "/api/collection/albums/1"),
        ("delete", "/api/collection/albums/1"),
        ("post", "/api/collection/tracks/1"),
        ("delete", "/api/collection/tracks/1"),
    ],
)
def test_collection_unauthenticated(client, method, path):
    response = getattr(client, method)(path)

    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


# Removing a saved track does not delete its listening history.
def test_remove_track_preserves_listening_history(
    client, user, track, db_session, auth_headers
):
    # Creates a listening-history entry.
    played_at = datetime(2026, 11, 25, 15, 30, tzinfo=timezone.utc)

    history = ListeningHistory(
        user_id=user["id"],
        track_id=track["id"],
        played_at=played_at,
    )

    db_session.add(history)
    db_session.flush()

    # Saves the track to the user's collection.
    response = client.post(
        f"/api/collection/tracks/{track['id']}",
        headers=auth_headers,
    )

    assert response.status_code == 204

    # Removes the track from the user's collection.
    response = client.delete(
        f"/api/collection/tracks/{track['id']}",
        headers=auth_headers,
    )

    assert response.status_code == 204

    # Verifies that the listening-history entry still exists.
    remaining_history = (
        db_session.query(ListeningHistory)
        .filter(ListeningHistory.id == history.id)
        .first()
    )

    assert remaining_history is not None
    assert remaining_history.track_id == track["id"]
    assert remaining_history.played_at == played_at
