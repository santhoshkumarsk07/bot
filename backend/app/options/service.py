"""Options service: run a variant over trading days and persist results.

Uses the active data provider (synthetic now; the Dhan adapter exposes the same
interface once connected) so paper runs and backtests share one code path.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from datetime import datetime

from ..models import (
    DailyEquitySnapshot,
    OptionTradeRecord,
    OptionVariant,
    User,
)
from .calendar import IST, default_calendar
from .engine import run_session
from .instruments import INDICES
from .strategy import get as get_strategy
from .synthetic import SyntheticOptionsProvider

_synth_provider = SyntheticOptionsProvider()
_real_provider = None


def active_provider():
    """The data provider the engine should use.

    Real market data (Yahoo Finance index OHLC + India VIX, Black–Scholes
    premiums) when `use_real_data` is on, else the deterministic synthetic model.
    The real provider itself falls back to synthetic for any date the source
    cannot cover, so this is always safe offline. The Dhan adapter would slot in
    here once connected (same spot/premium/_day_path interface)."""
    from ..config import get_settings
    global _real_provider
    if get_settings().use_real_data:
        if _real_provider is None:
            from .realdata import RealOptionsProvider
            _real_provider = RealOptionsProvider()
        return _real_provider
    return _synth_provider


def run_variant(
    db: Session,
    user: User,
    variant: OptionVariant,
    start: date,
    end: date,
    *,
    persist: bool = True,
) -> dict:
    """Run the variant across trading days in [start, end]. Returns a summary."""
    strat = get_strategy(variant.strategy_key)
    provider = active_provider()

    all_trades = []
    snapshots = []
    cur = start
    while cur <= end:
        if default_calendar.is_trading_day(cur):
            res = run_session(
                strat, variant.index, cur, provider,
                params=variant.params, lots=variant.lots,
            )
            day_trades = res["trades"]
            wins = sum(1 for t in day_trades if t.net_pnl > 0)
            snapshots.append((cur, res["booked_pnl"], len(day_trades), wins))
            all_trades.extend((cur, t) for t in day_trades)
        cur += timedelta(days=1)

    booked = round(sum(t.net_pnl for _, t in all_trades), 2)
    total = len(all_trades)
    wins = sum(1 for _, t in all_trades if t.net_pnl > 0)

    if persist:
        # Replace any prior records for this variant in the window (idempotent re-run).
        db.query(OptionTradeRecord).filter(
            OptionTradeRecord.variant_id == variant.id,
            OptionTradeRecord.session_date >= start.isoformat(),
            OptionTradeRecord.session_date <= end.isoformat(),
        ).delete(synchronize_session=False)
        db.query(DailyEquitySnapshot).filter(
            DailyEquitySnapshot.variant_id == variant.id,
            DailyEquitySnapshot.session_date >= start.isoformat(),
            DailyEquitySnapshot.session_date <= end.isoformat(),
        ).delete(synchronize_session=False)

        for d, t in all_trades:
            db.add(OptionTradeRecord(
                owner_id=user.id, variant_id=variant.id, session_date=d.isoformat(),
                index=t.index, option_type=t.option_type, strike=t.strike,
                expiry=t.expiry, entry_time=t.entry_time, exit_time=t.exit_time,
                entry_premium=t.entry_premium, exit_premium=t.exit_premium,
                quantity=t.quantity, index_at_entry=t.index_at_entry,
                index_at_exit=t.index_at_exit, premium_peak=t.premium_peak,
                premium_low=t.premium_low, gross_pnl=t.gross_pnl, charges=t.charges,
                net_pnl=t.net_pnl, exit_reason=t.exit_reason, status=t.status,
            ))
        for d, booked_day, n, w in snapshots:
            db.add(DailyEquitySnapshot(
                owner_id=user.id, variant_id=variant.id, session_date=d.isoformat(),
                booked_pnl=booked_day, trades=n, wins=w,
            ))
        db.commit()

    return {
        "variant_id": variant.id,
        "index": variant.index,
        "strategy": variant.strategy_key,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "trading_days": len(snapshots),
        "total_trades": total,
        "wins": wins,
        "win_rate": round(wins / total * 100, 2) if total else 0.0,
        "booked_pnl": booked,
        "equity_curve": [
            {"date": d.isoformat(), "booked": bp} for d, bp, _, _ in snapshots
        ],
    }


def _index_sparkline(index: str, days: int = 20) -> dict:
    """Recent daily index closes + current spot from the active provider."""
    prov = active_provider()
    cal = default_calendar
    today = datetime.now(IST).date()
    closes = []
    d = today
    while len(closes) < days:
        if cal.is_trading_day(d):
            closes.append(float(prov._day_path(index, d)[-1]))
        d -= timedelta(days=1)
    closes.reverse()
    spot = prov.spot(index)
    prev = closes[-2] if len(closes) > 1 else closes[-1]
    change_pct = round((spot - prev) / prev * 100, 2) if prev else 0.0
    return {"index": index, "spot": round(spot, 2), "change_pct": change_pct,
            "sparkline": [round(c, 2) for c in closes]}


def _variant_stats(trades: list) -> dict:
    closed = [t for t in trades if t.status == "CLOSED"]
    total = len(closed)
    wins = [t for t in closed if t.net_pnl > 0]
    losses = [t for t in closed if t.net_pnl <= 0]
    gp = sum(t.net_pnl for t in wins)
    gl = abs(sum(t.net_pnl for t in losses))
    booked = round(sum(t.net_pnl for t in closed), 2)

    by_day: dict[str, float] = {}
    for t in closed:
        by_day[t.session_date] = by_day.get(t.session_date, 0.0) + t.net_pnl
    equity, run, peak, dd = [], 0.0, 0.0, 0.0
    for d in sorted(by_day):
        run += by_day[d]
        peak = max(peak, run)
        dd = min(dd, run - peak)
        equity.append({"date": d, "equity": round(run, 2)})

    max_cap = max((t.entry_premium * t.quantity for t in closed), default=0.0)
    return {
        "trades": total,
        "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / total * 100, 2) if total else 0.0,
        "profit_factor": round(gp / gl, 2) if gl else (999.0 if gp else 0.0),
        "avg_win": round(gp / len(wins), 2) if wins else 0.0,
        "avg_loss": round(-gl / len(losses), 2) if losses else 0.0,
        "booked": booked,
        "ce_count": sum(1 for t in closed if t.option_type == "CE"),
        "pe_count": sum(1 for t in closed if t.option_type == "PE"),
        "max_capital_used": round(max_cap, 2),
        "worst_fall": round(dd, 2),
        "days_run": len(by_day),
        "equity_curve": equity,
    }


def variant_summaries(db: Session, user: User) -> list[dict]:
    """Lightweight per-variant cards for the family grids."""
    variants = (
        db.query(OptionVariant)
        .filter(OptionVariant.owner_id == user.id)
        .order_by(OptionVariant.created_at.desc())
        .all()
    )
    out = []
    for v in variants:
        trades = db.query(OptionTradeRecord).filter(OptionTradeRecord.variant_id == v.id).all()
        st = _variant_stats(trades)
        out.append({
            "id": v.id, "name": v.name, "index": v.index, "family": v.family,
            "mode": v.mode, "status": v.status, "lots": v.lots,
            "strategy_key": v.strategy_key, "params": v.params,
            "trades": st["trades"], "booked": st["booked"], "win_rate": st["win_rate"],
            "worst_fall": st["worst_fall"], "max_capital_used": st["max_capital_used"],
            "sparkline": [p["equity"] for p in st["equity_curve"]],
        })
    return out


def variant_summary(db: Session, user: User, variant: OptionVariant) -> dict:
    trades = db.query(OptionTradeRecord).filter(OptionTradeRecord.variant_id == variant.id).all()
    st = _variant_stats(trades)
    prems = [t.entry_premium for t in trades] + [t.exit_premium for t in trades if t.exit_premium]
    st.update({
        "id": variant.id, "name": variant.name, "index": variant.index,
        "family": variant.family, "mode": variant.mode, "status": variant.status,
        "lots": variant.lots, "strategy_key": variant.strategy_key,
        "params": variant.params, "run_weekdays": variant.run_weekdays,
        "premium_high": round(max(prems), 2) if prems else 0.0,
        "premium_low": round(min(prems), 2) if prems else 0.0,
    })
    return st


def trade_premium_path(db: Session, user: User, trade: OptionTradeRecord) -> dict:
    """Reconstruct the option premium path across the session for a trade, with
    entry/exit markers and the target/stop levels (from the variant's params)."""
    prov = active_provider()
    from .instruments import OptionContract
    from datetime import date as _date

    day = _date.fromisoformat(trade.session_date)
    expiry = _date.fromisoformat(trade.expiry)
    contract = OptionContract(trade.index, expiry, trade.strike, trade.option_type)

    variant = db.get(OptionVariant, trade.variant_id) if trade.variant_id else None
    tp = (variant.params.get("target_pct") if variant else None) or 40
    sl = (variant.params.get("stop_pct") if variant else None) or 25
    target = round(trade.entry_premium * (1 + tp / 100), 2)
    stop = round(trade.entry_premium * (1 - sl / 100), 2)

    step = 5
    series = []
    entry_idx = exit_idx = None
    entry_hhmm = trade.entry_time[11:16] if len(trade.entry_time) >= 16 else None
    exit_hhmm = trade.exit_time[11:16] if trade.exit_time and len(trade.exit_time) >= 16 else None
    for i, minute in enumerate(range(0, 375, step)):
        hh = 9 + (15 + minute) // 60
        mm = (15 + minute) % 60
        when = datetime(day.year, day.month, day.day, hh, mm, tzinfo=IST)
        prem = prov.premium(contract, when)
        label = f"{hh:02d}:{mm:02d}"
        series.append({"t": label, "premium": prem})
        if entry_hhmm and label == entry_hhmm and entry_idx is None:
            entry_idx = i
        if exit_hhmm and label == exit_hhmm:
            exit_idx = i

    return {
        "symbol": contract.symbol, "series": series,
        "entry_idx": entry_idx, "exit_idx": exit_idx,
        "entry_premium": trade.entry_premium, "exit_premium": trade.exit_premium,
        "target": target, "stop": stop,
    }


def options_dashboard(db: Session, user: User) -> dict:
    """Aggregate the user's options activity for the cockpit dashboard.

    All numbers are derived from stored OptionTradeRecord rows (engine output).
    """
    trades = (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.owner_id == user.id)
        .order_by(OptionTradeRecord.session_date.asc(), OptionTradeRecord.id.asc())
        .all()
    )
    closed = [t for t in trades if t.status == "CLOSED"]
    open_pos = [t for t in trades if t.status == "OPEN"]

    total = len(closed)
    wins = [t for t in closed if t.net_pnl > 0]
    losses = [t for t in closed if t.net_pnl <= 0]
    booked = round(sum(t.net_pnl for t in closed), 2)
    gross_profit = sum(t.net_pnl for t in wins)
    gross_loss = abs(sum(t.net_pnl for t in losses))
    win_rate = round(len(wins) / total * 100, 2) if total else 0.0
    pf = round(gross_profit / gross_loss, 2) if gross_loss else (gross_profit and 999.0 or 0.0)

    ce = [t for t in closed if t.option_type == "CE"]
    pe = [t for t in closed if t.option_type == "PE"]

    # Cumulative equity by session date → peak & drawdown.
    by_day: dict[str, float] = {}
    for t in closed:
        by_day[t.session_date] = by_day.get(t.session_date, 0.0) + t.net_pnl
    days_sorted = sorted(by_day)
    equity_curve, run, peak, max_dd = [], 0.0, 0.0, 0.0
    for d in days_sorted:
        run += by_day[d]
        peak = max(peak, run)
        max_dd = min(max_dd, run - peak)
        equity_curve.append({"date": d, "equity": round(run, 2)})
    today_pnl = round(by_day[days_sorted[-1]], 2) if days_sorted else 0.0

    # P&L booked per hour (entry hour).
    per_hour: dict[int, float] = {}
    for t in closed:
        try:
            hr = datetime.fromisoformat(t.entry_time).hour
        except Exception:
            continue
        per_hour[hr] = per_hour.get(hr, 0.0) + t.net_pnl
    pnl_by_hour = [{"hour": h, "pnl": round(per_hour.get(h, 0.0), 2)} for h in range(9, 16)]

    top = sorted(closed, key=lambda t: t.net_pnl, reverse=True)[:10]

    variants = db.query(OptionVariant).filter(OptionVariant.owner_id == user.id).all()
    variant_rows = []
    for v in variants:
        vt = [t for t in closed if t.variant_id == v.id]
        vwins = sum(1 for t in vt if t.net_pnl > 0)
        variant_rows.append({
            "id": v.id, "name": v.name, "index": v.index, "family": v.family,
            "mode": v.mode, "status": v.status, "lots": v.lots,
            "trades": len(vt), "booked": round(sum(t.net_pnl for t in vt), 2),
            "win_rate": round(vwins / len(vt) * 100, 2) if vt else 0.0,
        })

    return {
        "total_pnl": booked,
        "booked_pnl": booked,
        "today_pnl": today_pnl,
        "floating_pnl": round(sum(t.gross_pnl for t in open_pos), 2),
        "open_positions": len(open_pos),
        "trades": total,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": win_rate,
        "profit_factor": pf,
        "avg_win": round(gross_profit / len(wins), 2) if wins else 0.0,
        "avg_loss": round(-gross_loss / len(losses), 2) if losses else 0.0,
        "peak": round(peak, 2),
        "drawdown": round(max_dd, 2),
        "ce_pnl": round(sum(t.net_pnl for t in ce), 2),
        "pe_pnl": round(sum(t.net_pnl for t in pe), 2),
        "ce_count": len(ce),
        "pe_count": len(pe),
        "equity_curve": equity_curve,
        "pnl_by_hour": pnl_by_hour,
        "top_trades": [
            {"id": t.id, "index": t.index, "option_type": t.option_type, "strike": t.strike,
             "session_date": t.session_date, "net_pnl": t.net_pnl,
             "entry_premium": t.entry_premium, "exit_premium": t.exit_premium,
             "exit_reason": t.exit_reason} for t in top
        ],
        "variants": variant_rows,
        "indices": [_index_sparkline(ix) for ix in INDICES],
        "data_source": _data_source_label(),
    }


def _data_source_label() -> str:
    from ..config import get_settings
    return "real" if get_settings().use_real_data else "synthetic"
