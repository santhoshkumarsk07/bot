"""Phase 13 charting data — candles shape + offline fallback (no network)."""
from app import market_data


def test_get_candles_offline_fallback_is_well_formed(monkeypatch):
    monkeypatch.setattr(market_data, "_YF_AVAILABLE", False)
    r = market_data.get_candles("NIFTY", interval="1d", limit=60)
    assert r["source"] == "synthetic" and r["interval"] == "1d"
    assert 2 < r["count"] <= 60
    c = r["candles"][0]
    assert set(c) == {"time", "open", "high", "low", "close", "volume"}
    assert c["high"] >= c["low"]


def test_unknown_interval_falls_back_to_daily(monkeypatch):
    monkeypatch.setattr(market_data, "_YF_AVAILABLE", False)
    r = market_data.get_candles("RELIANCE.NS", interval="bogus", limit=30)
    assert r["interval"] == "1d"


def test_universe_endpoint(auth_client):
    client, h = auth_client
    u = client.get("/api/market/universe", headers=h).json()
    assert "Indices" in u["groups"] and "1d" in u["intervals"]
    assert any(it["s"] == "NIFTY" for it in u["groups"]["Indices"])
