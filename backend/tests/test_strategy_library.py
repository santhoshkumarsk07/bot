"""Phase 12 strategy library — catalog + each strategy runs end to end."""
import pytest

from app.options import strategy as S

EXPECTED = {
    "breakout_momentum", "opening_range_breakout", "donchian_breakout", "ema_crossover",
    "ema_trend_pullback", "supertrend_follow", "macd_crossover", "rsi_momentum",
    "rsi_reversion", "bollinger_breakout", "bollinger_reversion", "vwap_trend",
    "vwap_reversion", "atr_breakout", "momentum_burst", "three_bar_thrust", "squeeze_breakout",
}


def test_catalog_has_full_library():
    keys = {s["key"] for s in S.list_strategies()}
    assert EXPECTED <= keys
    assert len(keys) >= 17


def test_every_strategy_exposes_common_params_for_the_form():
    for s in S.list_strategies():
        pkeys = {p["key"] for p in s["params"]}
        assert {"target_premium", "target_pct", "stop_pct", "entry_from", "no_entry_after"} <= pkeys
        for p in s["params"]:
            assert p["type"] in ("int", "float", "bool", "time", "enum")


def test_catalog_lists_via_api(auth_client):
    client, h = auth_client
    cat = client.get("/api/options/strategies", headers=h).json()
    assert len({c["key"] for c in cat}) >= 17


@pytest.mark.parametrize("key", sorted(EXPECTED))
def test_each_strategy_backtests(auth_client, key):
    client, h = auth_client
    vid = client.post("/api/options/variants", json={
        "name": key, "strategy_key": key, "index": "NIFTY",
    }, headers=h).json()["id"]
    bt = client.post(f"/api/options/variants/{vid}/backtest",
                     json={"start": "2026-02-02", "end": "2026-02-27"}, headers=h)
    assert bt.status_code == 200, bt.text
    assert bt.json()["trading_days"] >= 1
