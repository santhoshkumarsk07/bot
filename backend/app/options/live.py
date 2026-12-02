"""Live-mode control center (scaffolding — stays paper until YOU arm it).

Live order placement is gated behind every one of these, all default-off:
  1. the ALLOW_LIVE_TRADING master switch (.env),
  2. a connected Dhan account with live routing explicitly enabled,
  3. the kill switch off,
  4. a per-strategy `mode = live` arm, capped at 1 lot.

Nothing in this module turns live on by itself. Arming requires an admin action
and refuses with a clear reason unless every gate is satisfied. Even when armed,
the actual order only routes live if `live_order_allowed` passes; otherwise it
stays paper. True Dhan order placement is still stubbed in the adapter, so a live
order safely refuses until that is wired with real credentials.
"""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from ..config import get_settings
from ..crypto import encrypt
from ..models import BrokerAccount, OptionVariant, RiskProfile, User
from .calendar import default_calendar

LIVE_LOT_CAP = 1


class LiveError(Exception):
    pass


def _dhan_account(db: Session, user: User) -> BrokerAccount | None:
    return (
        db.query(BrokerAccount)
        .filter(BrokerAccount.owner_id == user.id, BrokerAccount.provider == "dhan")
        .first()
    )


def _kill(db: Session, user: User) -> bool:
    rp = db.query(RiskProfile).filter(RiskProfile.owner_id == user.id).first()
    return bool(rp and rp.kill_switch)


def _risk_profile(db: Session, user: User) -> RiskProfile:
    rp = db.query(RiskProfile).filter(RiskProfile.owner_id == user.id).first()
    if rp is None:
        rp = RiskProfile(owner_id=user.id)
        db.add(rp)
        db.commit()
        db.refresh(rp)
    return rp


def preflight(db: Session, user: User) -> dict:
    """The live readiness checklist + currently armed variants."""
    s = get_settings()
    acct = _dhan_account(db, user)
    kill = _kill(db, user)
    checks = [
        {"key": "master_switch", "label": "Master switch (ALLOW_LIVE_TRADING)",
         "ok": s.allow_live_trading,
         "hint": "Set ALLOW_LIVE_TRADING=true in backend/.env and restart the server."},
        {"key": "dhan_connected", "label": "Dhan account connected",
         "ok": bool(acct and acct.secrets_enc),
         "hint": "Connect your Dhan client id + access token below."},
        {"key": "dhan_live_enabled", "label": "Dhan live routing enabled",
         "ok": bool(acct and acct.live_enabled),
         "hint": "Turn on live routing for the Dhan account (deliberate step)."},
        {"key": "kill_switch_off", "label": "Kill switch off", "ok": not kill,
         "hint": "The kill switch blocks all orders while on."},
        {"key": "market_open", "label": "Market open (09:15–15:30, trading day)",
         "ok": default_calendar.is_market_open(),
         "hint": "Live orders only fire during market hours."},
    ]
    armed = [
        {"id": v.id, "name": v.name, "index": v.index, "lots": v.lots}
        for v in db.query(OptionVariant).filter(
            OptionVariant.owner_id == user.id, OptionVariant.mode == "live").all()
    ]
    can_trade_live = all(c["ok"] for c in checks if c["key"] != "market_open")
    return {
        "checks": checks,
        "can_arm": checks[0]["ok"] and checks[1]["ok"] and checks[3]["ok"],
        "can_trade_live": can_trade_live,
        "live_lot_cap": LIVE_LOT_CAP,
        "armed_variants": armed,
        "kill_switch": _kill(db, user),
        "dhan": dhan_status(db, user),
        "paper_note": "The platform is in PAPER mode. Live routing is off until every "
                      "check above is green and you arm a strategy at 1 lot.",
    }


def dhan_status(db: Session, user: User) -> dict:
    acct = _dhan_account(db, user)
    if acct is None or not acct.secrets_enc:
        return {"connected": False, "live_enabled": False, "client_id": None}
    cid = (acct.config or {}).get("client_id", "")
    masked = (cid[:3] + "•••" + cid[-2:]) if len(cid) > 5 else "•••"
    return {"connected": True, "live_enabled": bool(acct.live_enabled),
            "client_id": masked, "status": acct.status}


def connect_dhan(db: Session, user: User, client_id: str, access_token: str) -> dict:
    """Store Dhan credentials encrypted. Does NOT enable live routing."""
    client_id = (client_id or "").strip()
    access_token = (access_token or "").strip()
    if not client_id or not access_token:
        raise LiveError("Both client_id and access_token are required.")
    acct = _dhan_account(db, user)
    blob = encrypt(json.dumps({"client_id": client_id, "access_token": access_token}))
    if acct is None:
        acct = BrokerAccount(owner_id=user.id, provider="dhan", label="Dhan")
        db.add(acct)
    acct.config = {"client_id": client_id}
    acct.secrets_enc = blob
    acct.status = "connected"
    acct.live_enabled = False          # explicit later step; never on by connecting
    db.commit()
    from ..services import audit
    audit.record(db, owner_id=user.id, category="broker", action="dhan_connected",
                 detail={"client_id_masked": dhan_status(db, user)["client_id"]})
    return dhan_status(db, user)


def set_dhan_live_routing(db: Session, user: User, on: bool) -> dict:
    acct = _dhan_account(db, user)
    if acct is None or not acct.secrets_enc:
        raise LiveError("Connect a Dhan account first.")
    acct.live_enabled = bool(on)
    db.commit()
    from ..services import audit
    audit.record(db, owner_id=user.id, category="broker",
                 action="dhan_live_" + ("enabled" if on else "disabled"), detail={})
    return dhan_status(db, user)


def arm_variant(db: Session, user: User, variant_id: int, live: bool) -> dict:
    v = db.get(OptionVariant, variant_id)
    if v is None or v.owner_id != user.id:
        raise LiveError("Variant not found.")
    if not live:
        v.mode = "paper"
        db.commit()
        return {"id": v.id, "mode": v.mode}
    # Arming live — every gate must pass.
    s = get_settings()
    if not s.allow_live_trading:
        raise LiveError("Master switch is off (ALLOW_LIVE_TRADING). Live arming refused.")
    acct = _dhan_account(db, user)
    if not (acct and acct.secrets_enc):
        raise LiveError("Connect a Dhan account before arming live.")
    if not acct.live_enabled:
        raise LiveError("Enable Dhan live routing before arming a strategy.")
    if _kill(db, user):
        raise LiveError("Kill switch is on. Turn it off before arming live.")
    if v.lots > LIVE_LOT_CAP:
        raise LiveError(f"Live is capped at {LIVE_LOT_CAP} lot. Set this variant to "
                        f"{LIVE_LOT_CAP} lot before arming.")
    v.mode = "live"
    db.commit()
    from ..services import audit
    audit.record(db, owner_id=user.id, category="options", action="variant_armed_live",
                 detail={"variant_id": v.id})
    return {"id": v.id, "mode": v.mode}


def set_kill_switch(db: Session, user: User, on: bool) -> dict:
    """Toggle the kill switch. Turning it ON disarms every live variant to paper."""
    rp = _risk_profile(db, user)
    rp.kill_switch = bool(on)
    disarmed = 0
    if on:
        for v in db.query(OptionVariant).filter(
                OptionVariant.owner_id == user.id, OptionVariant.mode == "live").all():
            v.mode = "paper"
            disarmed += 1
    db.commit()
    from ..services import audit
    audit.record(db, owner_id=user.id, category="risk",
                 action="kill_switch_" + ("on" if on else "off"),
                 detail={"disarmed_variants": disarmed})
    return {"kill_switch": rp.kill_switch, "disarmed_variants": disarmed}


def live_order_allowed(db: Session, user: User, variant: OptionVariant) -> tuple[bool, str]:
    """Guard the order path consults before routing live. Paper otherwise."""
    s = get_settings()
    if variant.mode != "live":
        return False, "variant is paper"
    if not s.allow_live_trading:
        return False, "master switch off"
    acct = _dhan_account(db, user)
    if not (acct and acct.secrets_enc and acct.live_enabled):
        return False, "dhan live routing not enabled"
    if _kill(db, user):
        return False, "kill switch on"
    if variant.lots > LIVE_LOT_CAP:
        return False, f"exceeds {LIVE_LOT_CAP}-lot live cap"
    return True, "ok"
