from app.config import get_settings


def test_weak_password_rejected(client):
    r = client.post(
        "/api/auth/signup",
        json={"name": "W", "email": "weak@example.com", "password": "short"},
    )
    assert r.status_code == 422
    r = client.post(
        "/api/auth/signup",
        json={"name": "W", "email": "weak2@example.com", "password": "allletters"},
    )
    assert r.status_code == 422  # no digit


def test_login_returns_access_and_refresh(client):
    client.post(
        "/api/auth/signup",
        json={"name": "R", "email": "ref@example.com", "password": "secret123"},
    )
    r = client.post(
        "/api/auth/login", json={"email": "ref@example.com", "password": "secret123"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"] and body["refresh_token"]


def test_refresh_issues_new_access_token(client):
    client.post(
        "/api/auth/signup",
        json={"name": "R2", "email": "ref2@example.com", "password": "secret123"},
    )
    login = client.post(
        "/api/auth/login", json={"email": "ref2@example.com", "password": "secret123"}
    ).json()
    r = client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert r.status_code == 200
    assert r.json()["access_token"]
    # An access token must not work as a refresh token.
    bad = client.post("/api/auth/refresh", json={"refresh_token": login["access_token"]})
    assert bad.status_code == 401


def test_account_lockout_after_repeated_failures(client):
    email = "lock@example.com"
    client.post(
        "/api/auth/signup",
        json={"name": "L", "email": email, "password": "secret123"},
    )
    settings = get_settings()
    for _ in range(settings.max_login_attempts):
        client.post("/api/auth/login", json={"email": email, "password": "wrong1"})
    # Now even the correct password is locked out.
    r = client.post("/api/auth/login", json={"email": email, "password": "secret123"})
    assert r.status_code == 429
    assert "locked" in r.json()["detail"].lower()
