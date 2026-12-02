"""Phase 11 live scaffolding — safe-by-default gating (master switch off in tests)."""
import uuid

from app.database import SessionLocal
from app.models import OptionVariant, User
from app.options import live


def _admin(client):
    email = f"lv_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/signup", json={"name": "A", "email": email, "password": "secret123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_status_is_paper_and_not_live_ready_by_default(client):
    h = _admin(client)
    s = client.get("/api/options/live/status", headers=h).json()
    assert s["can_trade_live"] is False
    assert any(c["key"] == "master_switch" and c["ok"] is False for c in s["checks"])
    assert s["live_lot_cap"] == 1


def test_connect_dhan_masks_and_does_not_enable_live(client):
    h = _admin(client)
    r = client.post("/api/options/live/dhan/connect",
                    json={"client_id": "1100123456", "access_token": "secret-tok"}, headers=h).json()
    assert r["connected"] is True and r["live_enabled"] is False
    assert "•" in r["client_id"] and "secret-tok" not in str(r)


def test_arm_live_refused_while_master_switch_off(client):
    h = _admin(client)
    vid = client.post("/api/options/variants",
                      json={"name": "LV", "strategy_key": "breakout_momentum", "index": "NIFTY", "lots": 1},
                      headers=h).json()["id"]
    client.post("/api/options/live/dhan/connect", json={"client_id": "11", "access_token": "t"}, headers=h)
    client.post("/api/options/live/dhan/routing", json={"on": True}, headers=h)
    r = client.post(f"/api/options/live/variants/{vid}/arm", json={"live": True}, headers=h)
    assert r.status_code == 422 and "master switch" in r.json()["detail"].lower()


def test_kill_switch_toggles_and_blocks(client):
    h = _admin(client)
    on = client.post("/api/options/live/kill", json={"on": True}, headers=h).json()
    assert on["kill_switch"] is True
    off = client.post("/api/options/live/kill", json={"on": False}, headers=h).json()
    assert off["kill_switch"] is False


def test_non_admin_cannot_connect_dhan(client):
    admin = _admin(client)
    vemail = f"v_{uuid.uuid4().hex[:8]}@example.com"
    client.post("/api/org/members", json={"name": "V", "email": vemail, "password": "secret123", "role": "viewer"}, headers=admin)
    vtok = client.post("/api/auth/login", json={"email": vemail, "password": "secret123"}).json()["access_token"]
    r = client.post("/api/options/live/dhan/connect", json={"client_id": "1", "access_token": "2"},
                    headers={"Authorization": f"Bearer {vtok}"})
    assert r.status_code == 403


def test_live_order_allowed_false_for_paper_variant():
    db = SessionLocal()
    u = User(name="X", email=f"g_{uuid.uuid4().hex[:8]}@ex.com", password_hash="x", role="admin")
    db.add(u); db.commit(); db.refresh(u)
    v = OptionVariant(owner_id=u.id, name="p", strategy_key="breakout_momentum", index="NIFTY", mode="paper", lots=1)
    db.add(v); db.commit(); db.refresh(v)
    ok, reason = live.live_order_allowed(db, u, v)
    assert ok is False and "paper" in reason
    db.close()
