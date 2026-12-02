"""Organization + role-based access control tests."""
import uuid


def _signup(client):
    email = f"admin_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={"name": "Admin", "email": email, "password": "secret123"},
    )
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_signup_creates_org_and_admin(client):
    _, headers = _signup(client)
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["role"] == "admin"
    assert me["org_id"] is not None
    org = client.get("/api/org", headers=headers).json()
    assert org["organization"] is not None
    assert len(org["members"]) == 1


def test_admin_adds_member_and_member_is_scoped(client):
    _, admin = _signup(client)
    memail = f"trader_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/org/members",
        json={"name": "T", "email": memail, "password": "secret123", "role": "trader"},
        headers=admin,
    )
    assert r.status_code == 201
    org = client.get("/api/org", headers=admin).json()
    assert len(org["members"]) == 2


def test_viewer_cannot_trade_but_can_read(client):
    _, admin = _signup(client)
    vemail = f"viewer_{uuid.uuid4().hex[:8]}@example.com"
    client.post(
        "/api/org/members",
        json={"name": "V", "email": vemail, "password": "secret123", "role": "viewer"},
        headers=admin,
    )
    vtok = client.post(
        "/api/auth/login", json={"email": vemail, "password": "secret123"}
    ).json()["access_token"]
    vh = {"Authorization": f"Bearer {vtok}"}

    assert client.get("/api/dashboard/summary", headers=vh).status_code == 200
    assert client.post("/api/orders", json={"symbol": "TESTSYM", "side": "BUY", "quantity": 1}, headers=vh).status_code == 403
    assert client.post("/api/strategies", json={"name": "x", "symbol": "TESTSYM", "strategy_type": "sma_crossover", "params": {}}, headers=vh).status_code == 403
    assert client.put("/api/risk", json={"kill_switch": False, "max_open_positions": 5, "max_order_value": 1000, "max_daily_loss": 1000, "max_symbol_exposure": 1000}, headers=vh).status_code == 403


def test_trader_cannot_manage_org_or_risk_limits(client):
    _, admin = _signup(client)
    temail = f"trader_{uuid.uuid4().hex[:8]}@example.com"
    client.post(
        "/api/org/members",
        json={"name": "T", "email": temail, "password": "secret123", "role": "trader"},
        headers=admin,
    )
    ttok = client.post(
        "/api/auth/login", json={"email": temail, "password": "secret123"}
    ).json()["access_token"]
    th = {"Authorization": f"Bearer {ttok}"}

    # Trader can place orders...
    assert client.post("/api/orders", json={"symbol": "TESTSYM", "side": "BUY", "quantity": 1}, headers=th).status_code == 201
    # ...but cannot add members or set risk limits (admin-only).
    assert client.post("/api/org/members", json={"name": "Z", "email": "z@example.com", "password": "secret123", "role": "viewer"}, headers=th).status_code == 403
    assert client.put("/api/risk", json={"kill_switch": False, "max_open_positions": 5, "max_order_value": 1000000, "max_daily_loss": 1000000, "max_symbol_exposure": 1000000}, headers=th).status_code == 403


def test_last_admin_cannot_demote_self(client):
    _, admin = _signup(client)
    me = client.get("/api/auth/me", headers=admin).json()
    r = client.patch(f"/api/org/members/{me['id']}/role", json={"role": "viewer"}, headers=admin)
    assert r.status_code == 422
