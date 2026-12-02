def test_signup_login_me(client):
    email = "flow@example.com"
    r = client.post(
        "/api/auth/signup",
        json={"name": "Flow", "email": email, "password": "secret123"},
    )
    assert r.status_code == 201
    token = r.json()["access_token"]

    r = client.post("/api/auth/login", json={"email": email, "password": "secret123"})
    assert r.status_code == 200

    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == email


def test_login_wrong_password(client):
    client.post(
        "/api/auth/signup",
        json={"name": "X", "email": "wrong@example.com", "password": "secret123"},
    )
    r = client.post(
        "/api/auth/login", json={"email": "wrong@example.com", "password": "nope"}
    )
    assert r.status_code == 401


def test_protected_requires_token(client):
    assert client.get("/api/dashboard/summary").status_code == 401
    assert client.get("/api/orders").status_code == 401
