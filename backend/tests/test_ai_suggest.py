"""AI desk suggestions — endpoint shape + position-management rules."""
from app.options.ai import _local_suggestions


def _ctx(positions, market_open=True, regime="trending-up", mv=0.6, mins=120):
    return {"index": "NIFTY", "regime": regime, "spot": 25000.0, "day_move_pct": mv,
            "minutes_to_squareoff": mins, "market_open": market_open, "positions": positions}


def test_suggest_endpoint_shape(auth_client):
    client, h = auth_client
    r = client.post("/api/options/ai/suggest", json={"index": "NIFTY"}, headers=h).json()
    assert r["generated_by"] == "local"
    assert "context" in r and isinstance(r["suggestions"], list) and r["suggestions"]


def test_near_target_position_flags_booking():
    s = _local_suggestions(_ctx([
        {"symbol": "CE 25000", "option_type": "CE", "premium": 190, "unrealized_net": 5000,
         "to_target_pct": 5, "to_stop_pct": 40}]))
    assert any(x["severity"] == "good" and "near target" in x["title"] for x in s)


def test_near_stop_position_warns():
    s = _local_suggestions(_ctx([
        {"symbol": "PE 24800", "option_type": "PE", "premium": 120, "unrealized_net": -3000,
         "to_target_pct": 40, "to_stop_pct": 4}]))
    assert any(x["severity"] == "bad" and "near stop" in x["title"] for x in s)


def test_squareoff_warning_when_time_short():
    s = _local_suggestions(_ctx([
        {"symbol": "CE 25000", "option_type": "CE", "premium": 200, "unrealized_net": 100,
         "to_target_pct": 30, "to_stop_pct": 30}], mins=15))
    assert any("Square-off" in x["title"] for x in s)


def test_flat_desk_gives_market_bias():
    s = _local_suggestions(_ctx([], regime="trending-down", mv=-0.8))
    assert any("Flat" in x["title"] and "PE bias" in x["detail"] for x in s)
