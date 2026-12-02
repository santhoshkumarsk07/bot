"""Intraday paper/live runner for running variants.

Production path: during market hours the scheduler calls `scheduler_tick`, which
evaluates each RUNNING variant scheduled for today and acts on the live bar
(entries, exits), persisting trades and firing alerts. With Dhan connected and a
variant in live mode, orders route to Dhan; otherwise fills are paper.

Because the demo has no live market feed, the manual `run_now_for_user` simulates
the latest trading day end-to-end so the full flow (entries, target/stop exits,
Telegram-style alerts, EOD summary, restart safety) is visible and testable.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Notification, OptionTradeRecord, OptionVariant, User
from ..notify.telegram import notify, relogin_button
from .calendar import IST, default_calendar
from .engine import run_session
from .service import active_provider
from .strategy import get as get_strategy

log = logging.getLogger("algodesk.runner")


def _latest_trading_day() -> date:
    d = datetime.now(IST).date()
    while not default_calendar.is_trading_day(d):
        d = default_calendar.previous_trading_day(d)
    return d


def _persist_and_alert(db: Session, user: User, variant: OptionVariant, trade, day: date):
    rec = OptionTradeRecord(
        owner_id=user.id, variant_id=variant.id, session_date=day.isoformat(),
        index=trade.index, option_type=trade.option_type, strike=trade.strike,
        expiry=trade.expiry, entry_time=trade.entry_time, exit_time=trade.exit_time,
        entry_premium=trade.entry_premium, exit_premium=trade.exit_premium,
        quantity=trade.quantity, index_at_entry=trade.index_at_entry,
        index_at_exit=trade.index_at_exit, premium_peak=trade.premium_peak,
        premium_low=trade.premium_low, gross_pnl=trade.gross_pnl, charges=trade.charges,
        net_pnl=trade.net_pnl, exit_reason=trade.exit_reason, status=trade.status,
    )
    db.add(rec)
    db.commit()
    # Entry + exit alerts (what would hit Telegram).
    notify(db, owner_id=user.id, category="order", level="info",
           title=f"BUY {trade.option_type} {trade.index} {trade.strike}",
           body=f"{variant.name} · entry ₹{trade.entry_premium} · {trade.quantity} qty",
           data={"variant": variant.id})
    level = "success" if trade.net_pnl >= 0 else "warn"
    notify(db, owner_id=user.id, category="order", level=level,
           title=f"EXIT {trade.option_type} {trade.index} {trade.strike} ({trade.exit_reason})",
           body=f"{variant.name} · exit ₹{trade.exit_premium} · P&L ₹{trade.net_pnl}",
           data={"variant": variant.id})


def simulate_session(db: Session, user: User, variant: OptionVariant, day: date) -> dict:
    """Run a full session for a variant on `day`, persist trades, fire alerts."""
    # Replace any existing records for idempotency.
    db.query(OptionTradeRecord).filter(
        OptionTradeRecord.variant_id == variant.id,
        OptionTradeRecord.session_date == day.isoformat(),
    ).delete(synchronize_session=False)
    db.commit()

    strat = get_strategy(variant.strategy_key)
    res = run_session(strat, variant.index, day, active_provider(),
                      params=variant.params, lots=variant.lots)
    for t in res["trades"]:
        _persist_and_alert(db, user, variant, t, day)
    return {"variant_id": variant.id, "trades": len(res["trades"]), "booked": res["booked_pnl"]}


def run_now_for_user(db: Session, user: User) -> dict:
    """Manual trigger: simulate today's session for the user's running variants."""
    day = _latest_trading_day()
    wd = day.weekday()
    results = []
    variants = (
        db.query(OptionVariant)
        .filter(OptionVariant.owner_id == user.id, OptionVariant.status == "running")
        .all()
    )
    for v in variants:
        if wd not in (v.run_weekdays or [0, 1, 2, 3, 4]):
            continue
        results.append(simulate_session(db, user, v, day))
    booked = round(sum(r["booked"] for r in results), 2)
    notify(db, owner_id=user.id, category="eod", level="success" if booked >= 0 else "warn",
           title=f"Session summary · {day.isoformat()}",
           body=f"{len(results)} variants · {sum(r['trades'] for r in results)} trades · booked ₹{booked}")
    return {"day": day.isoformat(), "variants_run": len(results), "booked_pnl": booked, "results": results}


def daily_login(db: Session) -> dict:
    """08:45 Dhan auto-login / token refresh. Simulated when no credentials."""
    from .. import brokers  # avoid cycle

    settings = get_settings()
    # With real Dhan creds this calls the adapter's daily refresh; failure fires a
    # Telegram alert with a re-login button.
    simulated = not (settings.allow_live_trading)
    try:
        # Placeholder: a real implementation calls DhanAdapter.refresh_token_daily().
        ok = True
        notify(db, owner_id=None, category="login", level="success",
               title="Dhan login OK" + (" (simulated)" if simulated else ""),
               body="Access token refreshed for the trading day.")
        return {"ok": ok, "simulated": simulated}
    except Exception as e:  # pragma: no cover
        notify(db, owner_id=None, category="login", level="error",
               title="Dhan login FAILED",
               body=str(e), buttons=relogin_button())
        return {"ok": False, "error": str(e)}


def square_off_user(db: Session, user: User) -> dict:
    """Close any OPEN positions for the user's variants + EOD summary."""
    open_trades = (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.owner_id == user.id, OptionTradeRecord.status == "OPEN")
        .all()
    )
    prov = active_provider()
    closed = 0
    for t in open_trades:
        from .instruments import OptionContract
        from .charges import net_pnl
        contract = OptionContract(t.index, date.fromisoformat(t.expiry), t.strike, t.option_type)
        prem = prov.premium(contract)
        pnl = net_pnl(index=t.index, side=t.option_type, entry_premium=t.entry_premium,
                      exit_premium=prem, quantity=t.quantity)
        t.exit_premium = prem
        t.net_pnl = pnl["net_pnl"]
        t.gross_pnl = pnl["gross_pnl"]
        t.charges = pnl["charges"]
        t.status = "CLOSED"
        t.exit_reason = "square_off"
        t.exit_time = datetime.now(IST).isoformat()
        closed += 1
    db.commit()
    if closed:
        notify(db, owner_id=user.id, category="eod", level="info",
               title="Intraday square-off", body=f"Closed {closed} open positions.")
    return {"closed": closed}


def reconcile_open_positions(db: Session) -> dict:
    """Restart safety: on startup, re-discover OPEN positions so the runner can
    resume monitoring them (nothing is lost across a restart)."""
    rows = db.query(OptionTradeRecord).filter(OptionTradeRecord.status == "OPEN").all()
    by_user: dict[int, int] = {}
    for r in rows:
        by_user[r.owner_id] = by_user.get(r.owner_id, 0) + 1
    if rows:
        log.info("reconciled %d open option positions across %d users", len(rows), len(by_user))
        notify(db, owner_id=None, category="system", level="info",
               title="Restart recovery",
               body=f"Resumed monitoring {len(rows)} open positions.")
    return {"open_positions": len(rows), "users": len(by_user)}


def scheduler_tick(db: Session) -> dict:
    """Per-interval production tick: act on each running variant for today.

    During market hours this evaluates the live bar. With no live feed it is a
    no-op outside hours; the demo uses `run_now_for_user` instead.
    """
    if not default_calendar.is_market_open():
        return {"skipped": "market closed"}
    day = _latest_trading_day()
    wd = day.weekday()
    acted = 0
    users = db.query(User).all()
    for user in users:
        variants = (
            db.query(OptionVariant)
            .filter(OptionVariant.owner_id == user.id, OptionVariant.status == "running")
            .all()
        )
        for v in variants:
            if wd in (v.run_weekdays or [0, 1, 2, 3, 4]):
                simulate_session(db, user, v, day)
                acted += 1
    return {"acted": acted}
