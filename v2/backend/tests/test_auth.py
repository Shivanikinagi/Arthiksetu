import time

import jwt

from tests.conftest import dev_auth, supabase_token


def test_requires_token(client):
    assert client.get("/api/v1/me").status_code == 401


def test_rejects_garbage_token(client):
    r = client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_rejects_token_signed_with_wrong_secret(client):
    token = jwt.encode(
        {"sub": "x", "aud": "authenticated", "exp": int(time.time()) + 60},
        "some-other-secret-that-is-32-bytes-long",
        algorithm="HS256",
    )
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_rejects_expired_token(client):
    token = supabase_token("worker-1", exp=int(time.time()) - 10)
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_supabase_token_creates_user_on_first_sign_in(client):
    token = supabase_token(
        "supabase-user-1",
        email="rider@example.com",
        user_metadata={"full_name": "Test Rider"},
    )
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == "rider@example.com"
    assert body["display_name"] == "Test Rider"
    assert body["preferred_language"] == "hi"

    # Same subject again -> same user, not a duplicate.
    again = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert again.json()["id"] == body["id"]


def test_update_profile(client):
    r = client.patch(
        "/api/v1/me",
        json={"preferred_language": "mr", "city": "Pune"},
        headers=dev_auth(),
    )
    assert r.status_code == 200
    assert r.json()["preferred_language"] == "mr"
    assert r.json()["city"] == "Pune"


def test_rejects_unsupported_language(client):
    r = client.patch("/api/v1/me", json={"preferred_language": "fr"}, headers=dev_auth())
    assert r.status_code == 422


def test_users_are_isolated(client):
    a = client.get("/api/v1/me", headers=dev_auth("a")).json()
    b = client.get("/api/v1/me", headers=dev_auth("b")).json()
    assert a["id"] != b["id"]
