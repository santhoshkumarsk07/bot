"""Live auto-exit: a position must close when price hits the strategy's level."""
from app.database import SessionLocal
from app.models import Strategy, Trade, User, utcnow
from app.security import hash_password
from app.services import scheduler


def _seed_user_with_open_position(stop_loss_pct, take_profit_pct, entry_price):
    db = SessionLocal()
    try:
        import uuid

        user = User(
            name="AutoExit", email=f"ax_{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("secret123"),
        )
        db.add(user)
        db.flush()
        strat = Strategy(
            owner_id=user.id, name="S", symbol="TESTSYM",
            strategy_type="sma_crossover", params={"fast_period": 10, "slow_period": 30},
            quantity=1, capital=100000,
            stop_loss_pct=stop_loss_pct, take_profit_pct=take_profit_pct,
            status="live",
        )
        db.add(strat)
        db.flush()
        trade = Trade(
            owner_id=user.id, strategy_id=strat.id, symbol="TESTSYM", side="BUY",
            quantity=1, entry_price=entry_price, status="OPEN", pnl=0.0,
            opened_at=utcnow(),
        )
        db.add(trade)
        db.commit()
        return user.id, trade.id
    finally:
        db.close()


def test_stop_loss_level_closes_position(monkeypatch):
    # Current price well below the stop level -> must exit with reason stop_loss.
    user_id, trade_id = _seed_user_with_open_position(
        stop_loss_pct=5, take_profit_pct=20, entry_price=1000.0
    )
    monkeypatch.setattr(
        scheduler.market_data, "get_last_price",
        lambda symbol: {"symbol": symbol, "resolved": symbol, "source": "test",
                        "price": 900.0, "as_of": "2024-01-01"},
    )
    result = scheduler.check_exit_levels(owner_id=user_id)
    assert any(e["reason"] == "stop_loss" for e in result["exits"])

    db = SessionLocal()
    try:
        t = db.get(Trade, trade_id)
        assert t.status == "CLOSED"
    finally:
        db.close()


def test_take_profit_level_closes_position(monkeypatch):
    user_id, trade_id = _seed_user_with_open_position(
        stop_loss_pct=5, take_profit_pct=10, entry_price=1000.0
    )
    monkeypatch.setattr(
        scheduler.market_data, "get_last_price",
        lambda symbol: {"symbol": symbol, "resolved": symbol, "source": "test",
                        "price": 1200.0, "as_of": "2024-01-01"},
    )
    result = scheduler.check_exit_levels(owner_id=user_id)
    assert any(e["reason"] == "take_profit" for e in result["exits"])


def test_no_exit_when_price_between_levels(monkeypatch):
    user_id, _ = _seed_user_with_open_position(
        stop_loss_pct=5, take_profit_pct=10, entry_price=1000.0
    )
    monkeypatch.setattr(
        scheduler.market_data, "get_last_price",
        lambda symbol: {"symbol": symbol, "resolved": symbol, "source": "test",
                        "price": 1010.0, "as_of": "2024-01-01"},
    )
    result = scheduler.check_exit_levels(owner_id=user_id)
    assert result["exits"] == []
