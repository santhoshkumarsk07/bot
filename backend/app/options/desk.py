"""Chart Desk: semi-algo manual trading.

The analyst watches the live (synthetic) index, places a paper CE/PE buy with a
target and stop, and the desk then manages it like the engine does: fills at the
current premium, books Indian charges, and auto-exits on the target/stop levels
or the intraday square-off — no overnight carry, matching the index-options rule.

Everything is paper. Live order routing stays behind the per-variant gate; the
desk never places a live order.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from ..models import OptionTradeRecord, User
from ..notify.telegram import notify
from .calendar import IST, default_calendar
from .charges import net_pnl
from .instruments import OptionContract, atm_strike, index_spec, select_by_premium
from .service import active_provider

SESSION_START_MIN = 0            # 09:15
SESSION_END_MIN = 374            # 15:29 (last index-path minute)
SQUARE_OFF_MIN = 365             # 15:20 — flatten intraday before the close


def _latest_trading_day(now: datetime) -> date:
    d = now.astimezone(IST).date()
    while not default_calendar.is_trading_day(d):
        d = default_calendar.previous_trading_day(d)
    return d


def _now_point(now: datetime | None = None):
    """Map the wall clock onto the current (or last) session.

    Returns (day, minute, now_dt, live) where `minute` indexes the per-minute
    index path and `live` is True only during real market hours today.
    """
    now = (now or datetime.now(IST))
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    now = now.astimezone(IST)
    day = _latest_trading_day(now)
    raw_minute = (now.hour - 9) * 60 + (now.minute - 15)
    # Live only during real session hours on today's trading day; derived from the
    # clock itself so behaviour is deterministic and testable.
    live = now.date() == day and SESSION_START_MIN <= raw_minute <= SESSION_END_MIN
    minute = raw_minute if live else SESSION_END_MIN
    minute = max(SESSION_START_MIN, min(SESSION_END_MIN, minute))
    now_dt = datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)
    return day, minute, now_dt, live


def _contract(t: OptionTradeRecord) -> OptionContract:
    return OptionContract(t.index, date.fromisoformat(t.expiry), t.strike, t.option_type)


def _position_view(t: OptionTradeRecord, prem: float) -> dict:
    live_pnl = net_pnl(index=t.index, side=t.option_type, entry_premium=t.entry_premium,
                       exit_premium=prem, quantity=t.quantity)
    return {
        "id": t.id, "index": t.index, "option_type": t.option_type, "strike": t.strike,
        "expiry": t.expiry, "entry_time": t.entry_time, "entry_premium": t.entry_premium,
        "premium": round(prem, 2), "quantity": t.quantity,
        "target_premium": t.target_premium, "stop_premium": t.stop_premium,
        "unrealized_net": live_pnl["net_pnl"], "unrealized_gross": live_pnl["gross_pnl"],
        "symbol": _contract(t).symbol,
    }


def desk_state(db: Session, user: User, index: str, now: datetime | None = None) -> dict:
    index = index.upper()
    prov = active_provider()
    day, minute, now_dt, live = _now_point(now)
    expiry = default_calendar.next_weekly_expiry(index, day)

    raw = prov._day_path(index, day)
    # 5-minute candles up to "now" so the chart matches the clock.
    bars = []
    for bi, i in enumerate(range(0, SESSION_END_MIN + 1, 5)):
        if i > minute:
            break
        chunk = raw[i:i + 5]
        if len(chunk) == 0:
            continue
        label = (datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST)
                 + timedelta(minutes=i)).strftime("%H:%M")
        bars.append({"i": bi, "label": label, "o": float(chunk[0]), "h": float(max(chunk)),
                     "l": float(min(chunk)), "c": float(chunk[-1])})
    spot = float(raw[minute])

    chain = prov.option_chain(index, expiry, when=now_dt, depth=6)
    atm = atm_strike(index, spot)

    opens = (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.owner_id == user.id, OptionTradeRecord.source == "manual",
                OptionTradeRecord.status == "OPEN")
        .order_by(OptionTradeRecord.id.desc())
        .all()
    )
    positions = [_position_view(t, prov.premium(_contract(t), now_dt, spot)) for t in opens]

    realized_today = round(sum(
        t.net_pnl for t in db.query(OptionTradeRecord).filter(
            OptionTradeRecord.owner_id == user.id, OptionTradeRecord.source == "manual",
            OptionTradeRecord.status == "CLOSED", OptionTradeRecord.session_date == day.isoformat(),
        ).all()
    ), 2)

    return {
        "index": index, "date": day.isoformat(), "expiry": expiry.isoformat(),
        "spot": round(spot, 2), "atm": atm, "lot_size": index_spec(index).lot_size,
        "now": now_dt.strftime("%H:%M"), "live": live,
        "market_open": live, "can_trade": minute < SQUARE_OFF_MIN and live,
        "square_off_after": "15:20",
        "bars": bars, "chain": chain["chain"],
        "data_source": prov.day_source(index, day) if hasattr(prov, "day_source") else "synthetic",
        "positions": positions, "realized_today": realized_today,
        "note": ("Live session — paper fills at the current premium."
                 if live else
                 "Market closed. The desk follows real NSE/BSE hours; it reopens at "
                 "09:15 on the next trading day. Open positions are squared off at 15:20 "
                 "(index options are intraday — no overnight carry)."),
    }


def premium_series(index: str, strike: int | None = None, now: datetime | None = None) -> dict:
    """Intraday CE & PE premium path for a strike (ATM if none), from the active
    provider, up to 'now' — the data behind the Chart Desk premium chart."""
    index = index.upper()
    prov = active_provider()
    day, minute, now_dt, live = _now_point(now)
    expiry = default_calendar.next_weekly_expiry(index, day)
    raw = prov._day_path(index, day)
    spot_now = float(raw[minute])
    strike = int(strike) if strike else atm_strike(index, spot_now)
    ce = OptionContract(index, expiry, strike, "CE")
    pe = OptionContract(index, expiry, strike, "PE")

    series = []
    for i in range(0, SESSION_END_MIN + 1, 5):
        if i > minute:
            break
        when = datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST) + timedelta(minutes=i)
        spot = float(raw[i])
        series.append({
            "t": when.strftime("%H:%M"), "spot": round(spot, 2),
            "ce": prov.premium(ce, when, spot), "pe": prov.premium(pe, when, spot),
        })
    src = prov.day_source(index, day) if hasattr(prov, "day_source") else "synthetic"
    return {
        "index": index, "strike": strike, "expiry": expiry.isoformat(),
        "date": day.isoformat(), "spot": round(spot_now, 2), "atm": atm_strike(index, spot_now),
        "lot_size": index_spec(index).lot_size, "data_source": src, "series": series,
    }


class DeskError(Exception):
    pass


def place_manual(db: Session, user: User, payload: dict, now: datetime | None = None) -> dict:
    """Place a paper CE/PE buy from the desk. Runs the options risk check and
    records target/stop levels for auto-exit."""
    from ..services import audit, risk

    index = str(payload.get("index", "NIFTY")).upper()
    opt_type = str(payload.get("option_type", "CE")).upper()
    if opt_type not in ("CE", "PE"):
        raise DeskError("option_type must be CE or PE.")
    lots = max(1, int(payload.get("lots", 1)))
    tp_pct = float(payload.get("tp_pct", 40))
    sl_pct = float(payload.get("sl_pct", 25))

    prov = active_provider()
    day, minute, now_dt, live = _now_point(now)
    if not live or minute >= SQUARE_OFF_MIN:
        raise DeskError("The desk is closed right now. Paper entries follow real market "
                        "hours (09:15–15:20, trading days) so auto-exit and square-off behave correctly.")
    expiry = default_calendar.next_weekly_expiry(index, day)
    spot = float(prov._day_path(index, day)[minute])

    strike = payload.get("strike")
    if strike:
        contract = OptionContract(index, expiry, int(strike), opt_type)
        prem = prov.premium(contract, now_dt, spot)
    else:
        target_prem = float(payload.get("target_premium", 150))
        contract, prem = select_by_premium(
            index, opt_type, expiry, spot, target_prem,
            lambda c: prov.premium(c, now_dt, spot),
        )
    qty = lots * index_spec(index).lot_size
    symbol = f"{index} {contract.strike} {opt_type}"

    settings = risk.load_settings(db, user.id)
    try:
        risk.check_option_order(db, owner_id=user.id, symbol=symbol, quantity=qty,
                                premium=prem, session_date=day.isoformat(), settings=settings)
    except risk.RiskRejection as e:
        notify(db, owner_id=user.id, category="risk", level="warn",
               title=f"Order blocked · {e.rule}", body=e.message)
        audit.record(db, owner_id=user.id, category="risk", action="desk_order_blocked",
                     detail={"rule": e.rule, "symbol": symbol})
        raise DeskError(e.message)

    target = round(prem * (1 + tp_pct / 100), 2)
    stop = round(prem * (1 - sl_pct / 100), 2)
    rec = OptionTradeRecord(
        owner_id=user.id, variant_id=None, session_date=day.isoformat(), index=index,
        option_type=opt_type, strike=contract.strike, expiry=expiry.isoformat(),
        entry_time=now_dt.isoformat(), entry_premium=round(prem, 2), quantity=qty,
        index_at_entry=round(spot, 2), premium_peak=round(prem, 2), premium_low=round(prem, 2),
        status="OPEN", source="manual", target_premium=target, stop_premium=stop,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    notify(db, owner_id=user.id, category="order", level="info",
           title=f"BUY {opt_type} {index} {contract.strike}",
           body=f"Desk · entry ₹{rec.entry_premium} · {qty} qty · target ₹{target} / stop ₹{stop}",
           data={"trade": rec.id, "source": "manual"})
    audit.record(db, owner_id=user.id, category="options", action="desk_order",
                 detail={"trade": rec.id, "symbol": symbol, "qty": qty})
    return _position_view(rec, prem)


def _close(db: Session, user: User, t: OptionTradeRecord, prem: float, reason: str,
           now_dt: datetime) -> dict:
    pnl = net_pnl(index=t.index, side=t.option_type, entry_premium=t.entry_premium,
                  exit_premium=prem, quantity=t.quantity)
    t.exit_premium = round(prem, 2)
    t.index_at_exit = round(float(active_provider()._day_path(t.index, date.fromisoformat(t.session_date))[-1]), 2)
    t.exit_time = now_dt.isoformat()
    t.exit_reason = reason
    t.status = "CLOSED"
    t.gross_pnl = pnl["gross_pnl"]
    t.charges = pnl["charges"]
    t.net_pnl = pnl["net_pnl"]
    t.premium_peak = max(t.premium_peak, prem)
    t.premium_low = min(t.premium_low, prem)
    db.commit()
    level = "success" if t.net_pnl >= 0 else "warn"
    notify(db, owner_id=user.id, category="order", level=level,
           title=f"EXIT {t.option_type} {t.index} {t.strike} ({reason})",
           body=f"Desk · exit ₹{t.exit_premium} · P&L ₹{t.net_pnl}", data={"trade": t.id})
    return {"id": t.id, "net_pnl": t.net_pnl, "exit_reason": reason, "exit_premium": t.exit_premium}


def exit_manual(db: Session, user: User, trade_id: int, now: datetime | None = None) -> dict:
    t = db.get(OptionTradeRecord, trade_id)
    if t is None or t.owner_id != user.id or t.source != "manual" or t.status != "OPEN":
        raise DeskError("No such open desk position.")
    _, _, now_dt, _ = _now_point(now)
    prem = active_provider().premium(_contract(t), now_dt)
    return _close(db, user, t, prem, "manual", now_dt)


def check_manual_exits(db: Session, user: User, now: datetime | None = None) -> dict:
    """Auto-exit engine for desk positions: target, stop, or square-off.

    Called on each desk poll (and would run on the scheduler tick in production).
    """
    day, minute, now_dt, live = _now_point(now)
    prov = active_provider()
    opens = (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.owner_id == user.id, OptionTradeRecord.source == "manual",
                OptionTradeRecord.status == "OPEN")
        .all()
    )
    closed = []
    for t in opens:
        prem = prov.premium(_contract(t), now_dt)
        t.premium_peak = max(t.premium_peak, prem)
        t.premium_low = min(t.premium_low, prem)
        reason = None
        if t.target_premium is not None and prem >= t.target_premium:
            reason = "target"
        elif t.stop_premium is not None and prem <= t.stop_premium:
            reason = "stop_loss"
        elif minute >= SQUARE_OFF_MIN:
            reason = "square_off"
        if reason:
            closed.append(_close(db, user, t, prem, reason, now_dt))
        else:
            db.commit()  # persist peak/low tracking
    return {"closed": closed, "checked": len(opens)}
