"""Chart Desk: manual paper trades, risk gate, and level-based auto-exit."""
import uuid
from datetime import datetime

from app.database import SessionLocal
from app.models import RiskProfile, User
from app.options import desk
from app.options.calendar import IST


def _mk_user(role="admin"):
    db = SessionLocal()
    u = User(name="Desk", email=f"d_{uuid.uuid4().hex[:8]}@ex.com", password_hash="x", role=role)
    db.add(u)
    db.commit()
    db.refresh(u)
    return db, u


def _t(h, m):
    return datetime(2026, 12, 2, h, m, tzinfo=IST)  # a Wednesday (trading day)


def test_desk_state_live_during_session():
    db, u = _mk_user()
    st = desk.desk_state(db, u, "NIFTY", now=_t(10, 0))
    assert st["live"] is True and st["can_trade"] is True
    assert st["spot"] > 0 and st["atm"] > 0
    assert len(st["bars"]) > 2 and len(st["chain"]) == 13
    db.close()


def test_desk_place_then_stop_or_squareoff_autoexits():
    db, u = _mk_user()
    pos = desk.place_manual(db, u, {"index": "NIFTY", "option_type": "CE",
                                    "tp_pct": 8, "sl_pct": 15, "lots": 1}, now=_t(10, 0))
    assert pos["target_premium"] > pos["entry_premium"] > pos["stop_premium"]
    assert pos["quantity"] == 75

    # by the square-off minute everything open must be closed with a real reason
    res = desk.check_manual_exits(db, u, now=_t(15, 25))
    # either it already auto-exited on a level earlier, or it squares off now
    still_open = desk.desk_state(db, u, "NIFTY", now=_t(15, 25))["positions"]
    assert still_open == []
    db.close()


def test_desk_manual_exit_is_net_of_charges():
    db, u = _mk_user()
    pos = desk.place_manual(db, u, {"index": "NIFTY", "option_type": "PE", "lots": 1}, now=_t(11, 0))
    r = desk.exit_manual(db, u, pos["id"], now=_t(11, 30))
    assert r["exit_reason"] == "manual" and "net_pnl" in r
    db.close()


def test_desk_closed_outside_hours_blocks_entry():
    db, u = _mk_user()
    try:
        desk.place_manual(db, u, {"index": "NIFTY", "option_type": "CE"}, now=_t(16, 30))
        assert False, "expected DeskError"
    except desk.DeskError as e:
        assert "closed" in str(e).lower()
    db.close()


def test_desk_kill_switch_blocks_entry():
    db, u = _mk_user()
    db.add(RiskProfile(owner_id=u.id, kill_switch=True))
    db.commit()
    try:
        desk.place_manual(db, u, {"index": "NIFTY", "option_type": "CE"}, now=_t(10, 0))
        assert False, "expected DeskError"
    except desk.DeskError as e:
        assert "kill switch" in str(e).lower()
    db.close()


def test_desk_refresh_api_shape(auth_client):
    client, h = auth_client
    s = client.post("/api/options/desk/refresh", json={"index": "NIFTY"}, headers=h).json()
    for k in ("index", "spot", "atm", "bars", "chain", "positions", "realized_today", "auto_closed"):
        assert k in s
    assert s["index"] == "NIFTY"


def test_desk_order_requires_trader_role(client):
    admin_email = f"a_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/signup", json={"name": "A", "email": admin_email, "password": "secret123"})
    ah = {"Authorization": f"Bearer {r.json()['access_token']}"}
    vemail = f"v_{uuid.uuid4().hex[:8]}@example.com"
    client.post("/api/org/members", json={"name": "V", "email": vemail, "password": "secret123", "role": "viewer"}, headers=ah)
    vtok = client.post("/api/auth/login", json={"email": vemail, "password": "secret123"}).json()["access_token"]
    resp = client.post("/api/options/desk/order", json={"index": "NIFTY", "option_type": "CE"},
                       headers={"Authorization": f"Bearer {vtok}"})
    assert resp.status_code == 403
