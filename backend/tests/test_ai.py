"""AI Analyst: offline-first review + chat, and the data-out guarantee."""


def _seed(client, headers):
    vid = client.post("/api/options/variants", json={
        "name": "AI", "strategy_key": "breakout_momentum", "index": "NIFTY",
    }, headers=headers).json()["id"]
    client.post(f"/api/options/variants/{vid}/backtest",
                json={"start": "2026-10-01", "end": "2026-11-20"}, headers=headers)


def test_ai_status_is_local_without_key(auth_client):
    client, h = auth_client
    s = client.get("/api/options/ai/status", headers=h).json()
    assert s["enabled"] is False and s["mode"] == "local"


def test_ai_review_local_findings(auth_client):
    client, h = auth_client
    _seed(client, h)
    r = client.get("/api/options/ai/review", headers=h).json()
    assert r["generated_by"] == "local"
    assert r["narrative"] and len(r["findings"]) >= 2
    assert all(f["severity"] in ("good", "warn", "bad", "info") for f in r["findings"])


def test_ai_review_sends_only_aggregates(auth_client):
    """The payload that would go to Claude must never contain trade rows or identifiers."""
    client, h = auth_client
    _seed(client, h)
    r = client.get("/api/options/ai/review", headers=h).json()
    sent = r["summary_sent"]
    assert set(sent.keys()) <= {
        "overall", "ce_pnl", "pe_pnl", "by_weekday", "by_time", "by_regime",
        "premium_buckets", "variants", "best_skip_weekday",
    }
    # no per-trade or identity fields leak through the variant rows
    for v in sent["variants"]:
        assert set(v.keys()) == {"name", "trades", "win_rate", "profit_factor",
                                 "total_pnl", "classification", "trend"}
    blob = client.get("/api/options/ai/review", headers=h).text
    assert "entry_time" not in blob and "owner_id" not in blob and "@" not in blob


def test_ai_chat_answers_from_book(auth_client):
    client, h = auth_client
    _seed(client, h)
    for q in ("how am I doing", "which strategy should I keep", "what is my worst day",
              "how about gap up regime", "CE or PE"):
        r = client.post("/api/options/ai/chat", json={"message": q}, headers=h).json()
        assert r["generated_by"] == "local" and len(r["reply"]) > 10


def test_ai_chat_requires_message(auth_client):
    client, h = auth_client
    assert client.post("/api/options/ai/chat", json={"message": "  "}, headers=h).status_code == 422
