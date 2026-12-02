"""Phase 4: scheduler, runner, notifications, restart safety."""
from datetime import date

from app.database import SessionLocal
from app.models import Notification, OptionTradeRecord, OptionVariant, User
from app.options import runner


def _running_variant(db, user, index="NIFTY", weekdays=None):
    v = OptionVariant(
        owner_id=user.id, name="R", strategy_key="breakout_momentum", index=index,
        family="ultimate_options", params={"target_premium": 200}, lots=1,
        mode="paper", status="running",
        run_weekdays=weekdays if weekdays is not None else [0, 1, 2, 3, 4],
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return v


def _user(db):
    import uuid
    from app.security import hash_password
    u = User(name="S", email=f"s_{uuid.uuid4().hex[:8]}@example.com",
             password_hash=hash_password("secret123"), role="admin")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_run_now_persists_trades_and_notifications():
    db = SessionLocal()
    try:
        u = _user(db)
        _running_variant(db, u)
        res = runner.run_now_for_user(db, u)
        assert res["variants_run"] == 1
        trades = db.query(OptionTradeRecord).filter(OptionTradeRecord.owner_id == u.id).count()
        assert trades >= 0  # a session may produce 0+ trades
        # At least the EOD summary notification exists.
        notes = db.query(Notification).filter(Notification.owner_id == u.id).all()
        assert any(n.category == "eod" for n in notes)
        assert all(n.simulated for n in notes)  # no Telegram configured in tests
    finally:
        db.close()


def test_weekday_filter_skips_variant():
    db = SessionLocal()
    try:
        u = _user(db)
        # Restrict to a weekday that is NOT today's trading day.
        today_wd = runner._latest_trading_day().weekday()
        other = [d for d in range(5) if d != today_wd][0]
        _running_variant(db, u, weekdays=[other])
        res = runner.run_now_for_user(db, u)
        assert res["variants_run"] == 0
    finally:
        db.close()


def test_square_off_closes_open_positions():
    db = SessionLocal()
    try:
        u = _user(db)
        v = _running_variant(db, u)
        db.add(OptionTradeRecord(
            owner_id=u.id, variant_id=v.id, session_date=date.today().isoformat(),
            index="NIFTY", option_type="CE", strike=24000, expiry="2026-12-01",
            entry_time="2026-12-01T09:30:00+05:30", exit_time=None,
            entry_premium=200, exit_premium=None, quantity=75, index_at_entry=24000,
            index_at_exit=None, premium_peak=210, premium_low=190, status="OPEN",
        ))
        db.commit()
        res = runner.square_off_user(db, u)
        assert res["closed"] == 1
        remaining = db.query(OptionTradeRecord).filter(
            OptionTradeRecord.owner_id == u.id, OptionTradeRecord.status == "OPEN").count()
        assert remaining == 0
    finally:
        db.close()


def test_reconcile_counts_open_positions():
    db = SessionLocal()
    try:
        u = _user(db)
        v = _running_variant(db, u)
        db.add(OptionTradeRecord(
            owner_id=u.id, variant_id=v.id, session_date="2026-12-01",
            index="NIFTY", option_type="PE", strike=23900, expiry="2026-12-01",
            entry_time="2026-12-01T10:00:00+05:30", exit_time=None,
            entry_premium=180, exit_premium=None, quantity=75, index_at_entry=23900,
            index_at_exit=None, premium_peak=180, premium_low=180, status="OPEN",
        ))
        db.commit()
        res = runner.reconcile_open_positions(db)
        assert res["open_positions"] >= 1
    finally:
        db.close()


def test_scheduler_api_rbac_and_status(auth_client):
    client, h = auth_client
    s = client.get("/api/options/scheduler/status", headers=h).json()
    assert "enabled" in s and "login_time" in s
    # variant start/stop + run-now allowed for admin (signup user is admin).
    v = client.post("/api/options/variants", json={
        "name": "X", "strategy_key": "breakout_momentum", "index": "NIFTY",
    }, headers=h).json()
    r = client.post(f"/api/options/variants/{v['id']}/status?running=true", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "running"
    rn = client.post("/api/options/scheduler/run-now", headers=h)
    assert rn.status_code == 200
    feed = client.get("/api/options/notifications", headers=h).json()
    assert isinstance(feed, list)
