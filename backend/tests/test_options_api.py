"""Options API: catalog, expiries, variant lifecycle, RBAC."""


def test_options_catalog_and_expiries(auth_client):
    client, h = auth_client
    cat = client.get("/api/options/strategies", headers=h).json()
    assert any(s["key"] == "breakout_momentum" for s in cat)

    n = client.get("/api/options/expiries?index=NIFTY&count=2", headers=h).json()
    assert len(n["expiries"]) == 2


def test_chain_and_charges(auth_client):
    client, h = auth_client
    chain = client.get("/api/options/chain?index=NIFTY&depth=3", headers=h).json()
    assert chain["spot"] > 0 and len(chain["chain"]) == 7

    r = client.post(
        "/api/options/charges/preview",
        json={"index": "NIFTY", "entry_premium": 200, "exit_premium": 260, "quantity": 75},
        headers=h,
    ).json()
    assert r["net_pnl"] < r["gross_pnl"]  # charges applied


def test_variant_create_backtest_and_trades(auth_client):
    client, h = auth_client
    v = client.post(
        "/api/options/variants",
        json={"name": "T", "strategy_key": "breakout_momentum", "index": "NIFTY",
              "params": {"target_premium": 200}, "lots": 1, "mode": "paper"},
        headers=h,
    )
    assert v.status_code == 201, v.text
    vid = v.json()["id"]

    bt = client.post(
        f"/api/options/variants/{vid}/backtest",
        json={"start": "2026-11-16", "end": "2026-11-20"},
        headers=h,
    )
    assert bt.status_code == 200, bt.text
    summary = bt.json()
    assert summary["trading_days"] >= 1
    assert "booked_pnl" in summary

    trades = client.get(f"/api/options/variants/{vid}/trades", headers=h).json()
    for t in trades:
        assert t["net_pnl"] == round(t["gross_pnl"] - t["charges"], 2)
        assert t["premium_peak"] >= t["entry_premium"]


def test_variant_rerun_is_idempotent(auth_client):
    client, h = auth_client
    vid = client.post(
        "/api/options/variants",
        json={"name": "T2", "strategy_key": "breakout_momentum", "index": "NIFTY"},
        headers=h,
    ).json()["id"]
    body = {"start": "2026-11-16", "end": "2026-11-18"}
    client.post(f"/api/options/variants/{vid}/backtest", json=body, headers=h)
    n1 = len(client.get(f"/api/options/variants/{vid}/trades", headers=h).json())
    client.post(f"/api/options/variants/{vid}/backtest", json=body, headers=h)
    n2 = len(client.get(f"/api/options/variants/{vid}/trades", headers=h).json())
    assert n1 == n2  # re-run replaces, does not duplicate


def test_variant_summaries_detail_and_premium(auth_client):
    client, h = auth_client
    vid = client.post("/api/options/variants", json={
        "name": "S", "strategy_key": "breakout_momentum", "index": "NIFTY",
    }, headers=h).json()["id"]
    client.post(f"/api/options/variants/{vid}/backtest",
                json={"start": "2026-11-02", "end": "2026-11-20"}, headers=h)

    summaries = client.get("/api/options/variants/summaries?index=NIFTY", headers=h).json()
    assert any(s["id"] == vid for s in summaries)
    mine = next(s for s in summaries if s["id"] == vid)
    assert "sparkline" in mine and "win_rate" in mine

    detail = client.get(f"/api/options/variants/{vid}/summary", headers=h).json()
    assert "equity_curve" in detail and "max_capital_used" in detail

    trades = client.get(f"/api/options/variants/{vid}/trades?limit=1", headers=h).json()
    if trades:
        tid = trades[0]["id"]
        pc = client.get(f"/api/options/trades/{tid}/premium", headers=h).json()
        assert len(pc["series"]) > 0
        assert pc["target"] > pc["stop"]


def test_analytics_chronicle_edge(auth_client):
    client, h = auth_client
    vid = client.post("/api/options/variants", json={
        "name": "A", "strategy_key": "breakout_momentum", "index": "NIFTY",
    }, headers=h).json()["id"]
    client.post(f"/api/options/variants/{vid}/backtest",
                json={"start": "2026-10-01", "end": "2026-11-20"}, headers=h)

    a = client.get("/api/options/analytics", headers=h).json()
    assert "calendar" in a and "by_weekday" in a and "premium_buckets" in a and "equity_curve" in a

    c = client.get("/api/options/chronicle", headers=h).json()
    assert "total" in c and "daily" in c and "monthly" in c and "profit_factor" in c

    e = client.get("/api/options/edge", headers=h).json()
    assert e["variants"] >= 1 and "counts" in e and "rule" in e
    assert all(r["classification"] in ("keep", "promising", "watch", "drop", "no_data") for r in e["rows"])


def test_phase7_analytics_pages(auth_client):
    client, h = auth_client
    vid = client.post("/api/options/variants", json={
        "name": "P7", "strategy_key": "breakout_momentum", "index": "NIFTY",
    }, headers=h).json()["id"]
    client.post(f"/api/options/variants/{vid}/backtest",
                json={"start": "2026-10-01", "end": "2026-11-20"}, headers=h)

    clk = client.get("/api/options/clock?mode=entry", headers=h).json()
    assert len(clk["buckets"]) == 13 and len(clk["weekday_heat"]) == 5

    wi = client.post("/api/options/whatif", json={"skip_weekdays": [0]}, headers=h).json()
    assert "actual_total" in wi and "filtered_total" in wi and wi["removed_trades"] >= 0

    reg = client.get("/api/options/regime", headers=h).json()
    assert "by_regime" in reg and "matrix" in reg

    fn = client.get("/api/options/funnel", headers=h).json()
    assert len(fn["stages"]) == 4

    cmb = client.post("/api/options/combos", json={"ids": [vid]}, headers=h).json()
    assert "combined_total" in cmb and "correlation" in cmb


def test_phase8_time_machine_replay(auth_client):
    client, h = auth_client
    vid = client.post("/api/options/variants", json={
        "name": "P8", "strategy_key": "breakout_momentum", "index": "NIFTY",
    }, headers=h).json()["id"]
    client.post(f"/api/options/variants/{vid}/backtest",
                json={"start": "2026-10-20", "end": "2026-11-20"}, headers=h)

    sessions = client.get("/api/options/replay/sessions", headers=h).json()
    assert sessions and all(s["variant_id"] == vid for s in sessions)
    day = sessions[0]

    rp = client.get(f"/api/options/replay?variant_id={vid}&date={day['date']}", headers=h).json()
    # bars and per-bar frames line up 1:1
    assert len(rp["bars"]) == len(rp["frames"]) and len(rp["bars"]) > 2
    assert rp["frames"][0]["label"] == "09:15"
    assert rp["regime"] in (
        "trend_up", "trend_down", "sideways", "gap_up", "gap_down", "wild", "mild_drift")
    # every trade that day produces an entry event; day_pnl matches the session row
    entries = [e for e in rp["events"] if e["kind"] == "entry"]
    assert len(entries) == len(rp["positions"]) >= 1
    assert rp["day_pnl"] == day["day_pnl"]
    # a frame with an open position reports a net "if exited now" number
    held = [f for f in rp["frames"] if f["position"]]
    assert held and "unrealized_net" in held[0]["position"]


def test_replay_unknown_day_is_empty(auth_client):
    client, h = auth_client
    vid = client.post("/api/options/variants", json={
        "name": "P8b", "strategy_key": "breakout_momentum", "index": "NIFTY",
    }, headers=h).json()["id"]
    rp = client.get(f"/api/options/replay?variant_id={vid}&date=2026-01-06", headers=h).json()
    assert rp["events"] == [] and rp["positions"] == [] and rp["day_pnl"] == 0.0


def test_viewer_cannot_create_variant(client):
    import uuid
    admin_email = f"a_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/signup", json={"name": "A", "email": admin_email, "password": "secret123"})
    ah = {"Authorization": f"Bearer {r.json()['access_token']}"}
    vemail = f"v_{uuid.uuid4().hex[:8]}@example.com"
    client.post("/api/org/members", json={"name": "V", "email": vemail, "password": "secret123", "role": "viewer"}, headers=ah)
    vtok = client.post("/api/auth/login", json={"email": vemail, "password": "secret123"}).json()["access_token"]
    vh = {"Authorization": f"Bearer {vtok}"}
    resp = client.post("/api/options/variants", json={"name": "x", "strategy_key": "breakout_momentum", "index": "NIFTY"}, headers=vh)
    assert resp.status_code == 403
