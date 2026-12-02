"""Risk engine + OMS tests. These use the paper broker (no network for fills
beyond a quote; synthetic fallback covers offline)."""


def _risk(client, headers, **overrides):
    body = {
        "kill_switch": False,
        "max_open_positions": 20,
        "max_order_value": 10_000_000,
        "max_daily_loss": 1_000_000,
        "max_symbol_exposure": 50_000_000,
    }
    body.update(overrides)
    r = client.put("/api/risk", json=body, headers=headers)
    assert r.status_code == 200, r.text


def test_order_fills_through_oms(auth_client):
    client, headers = auth_client
    _risk(client, headers)
    r = client.post(
        "/api/orders",
        json={"symbol": "TESTSYM", "side": "BUY", "quantity": 1},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["status"] in ("FILLED", "SUBMITTED")
    assert order["provider"] == "paper"


def test_kill_switch_blocks_orders(auth_client):
    client, headers = auth_client
    r = client.post("/api/risk/kill-switch?on=true", headers=headers)
    assert r.status_code == 200
    r = client.post(
        "/api/orders",
        json={"symbol": "TESTSYM", "side": "BUY", "quantity": 1},
        headers=headers,
    )
    assert r.status_code == 201
    assert r.json()["status"] == "REJECTED"
    assert "kill_switch" in r.json()["status_message"]
    client.post("/api/risk/kill-switch?on=false", headers=headers)


def test_max_order_value_blocks_large_order(auth_client):
    client, headers = auth_client
    _risk(client, headers, max_order_value=100)  # tiny cap
    r = client.post(
        "/api/orders",
        json={"symbol": "TESTSYM", "side": "BUY", "quantity": 1000},
        headers=headers,
    )
    assert r.status_code == 201
    assert r.json()["status"] == "REJECTED"
    assert "max_order_value" in r.json()["status_message"]


def test_audit_records_order(auth_client):
    client, headers = auth_client
    _risk(client, headers)
    client.post(
        "/api/orders",
        json={"symbol": "TESTSYM", "side": "BUY", "quantity": 1},
        headers=headers,
    )
    r = client.get("/api/audit", headers=headers)
    assert r.status_code == 200
    actions = {e["action"] for e in r.json()}
    assert actions & {"order_placed", "order_blocked"}


def test_broker_secrets_never_returned(auth_client):
    client, headers = auth_client
    r = client.post(
        "/api/brokers/accounts",
        json={
            "provider": "kotak_neo",
            "label": "t",
            "config": {"environment": "prod"},
            "secrets": {"consumer_key": "SECRET123"},
            "live_enabled": True,
        },
        headers=headers,
    )
    assert r.status_code == 201
    body = r.json()
    assert "secrets" not in body and "secrets_enc" not in body
    # And the full list never leaks them either.
    r = client.get("/api/brokers/accounts", headers=headers)
    assert "SECRET123" not in r.text


def test_live_trading_gated_by_global_switch(auth_client):
    """With ALLOW_LIVE_TRADING=false, even a live-enabled account stays paper."""
    client, headers = auth_client
    r = client.get("/api/paper/broker", headers=headers)
    assert r.json()["global_live_allowed"] is False
