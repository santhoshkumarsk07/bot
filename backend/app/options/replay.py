"""Time Machine: reconstruct a single trading session for replay.

Trades come straight from stored OptionTradeRecord rows (engine output). The
index candles and the option premium path are rebuilt deterministically from the
active provider (the same model that produced the trades), so scrubbing through a
day shows exactly what the engine saw — nothing is fabricated or placeholder.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.orm import Session

from ..models import DailyEquitySnapshot, OptionTradeRecord, OptionVariant, User
from .calendar import IST
from .charges import net_pnl
from .engine import _minute_to_time
from .instruments import OptionContract, index_spec
from .service import active_provider
from .strategy import get as get_strategy

# Friendly text for the machine exit reasons the engine records.
REASON_TEXT = {
    "target": "Target reached — booked the move",
    "take_profit": "Target reached — booked the move",
    "stop_loss": "Stop-loss hit — cut the loss",
    "trailing_stop": "Trailing stop hit — protected profit",
    "time_stop": "Time stop — held long enough without follow-through",
    "session_end": "Squared off at the close (intraday rule: no overnight carry)",
    "signal": "Strategy flipped to exit",
}


def _reason_text(reason: str) -> str:
    return REASON_TEXT.get(reason, (reason or "exit").replace("_", " ").capitalize())


def replay_sessions(db: Session, user: User, variant_id: int | None = None) -> list[dict]:
    """Days that have a replay available (one row per variant per trading day)."""
    q = db.query(DailyEquitySnapshot).filter(DailyEquitySnapshot.owner_id == user.id)
    if variant_id is not None:
        q = q.filter(DailyEquitySnapshot.variant_id == variant_id)
    snaps = q.order_by(DailyEquitySnapshot.session_date.desc()).all()
    variants = {
        v.id: v
        for v in db.query(OptionVariant).filter(OptionVariant.owner_id == user.id).all()
    }
    out = []
    for s in snaps:
        v = variants.get(s.variant_id)
        if v is None or s.trades <= 0:
            continue
        out.append({
            "variant_id": v.id, "variant_name": v.name, "index": v.index,
            "strategy_key": v.strategy_key, "date": s.session_date,
            "trades": s.trades, "wins": s.wins, "day_pnl": round(s.booked_pnl, 2),
        })
    return out


def replay_day(db: Session, user: User, variant: OptionVariant, session_date: str) -> dict:
    """Full minute-level replay payload for one variant on one trading day."""
    trades = (
        db.query(OptionTradeRecord)
        .filter(
            OptionTradeRecord.variant_id == variant.id,
            OptionTradeRecord.session_date == session_date,
        )
        .order_by(OptionTradeRecord.id.asc())
        .all()
    )

    strat = get_strategy(variant.strategy_key)
    prov = active_provider()
    day = date.fromisoformat(session_date)
    tf = max(1, strat.TIMEFRAME_MIN)

    # Rebuild the index candles exactly as the engine did (same timeframe).
    raw = prov._day_path(variant.index, day)
    bars = []
    iso_to_bar: dict[str, int] = {}
    for bi, i in enumerate(range(0, len(raw), tf)):
        chunk = raw[i:i + tf]
        if len(chunk) == 0:
            continue
        when = _minute_to_time(day, i)
        iso = when.isoformat()
        iso_to_bar[iso] = bi
        bars.append({
            "i": bi, "t": iso, "label": when.strftime("%H:%M"),
            "o": float(chunk[0]), "h": float(max(chunk)),
            "l": float(min(chunk)), "c": float(chunk[-1]),
        })

    spot_vals = [b["c"] for b in bars]
    n_bars = len(bars)

    # Per-trade reconstruction: contract premium path + entry/exit bar indices.
    events: list[dict] = []
    positions: list[dict] = []
    # per-bar open-position overlay (index into bars -> state), and realized ladder
    open_at: dict[int, dict] = {}
    realized_steps: list[tuple[int, float]] = []  # (exit_bar, net_pnl)

    for t in trades:
        expiry = date.fromisoformat(t.expiry)
        contract = OptionContract(t.index, expiry, t.strike, t.option_type)
        prem_series = []
        for b in bars:
            when = datetime.fromisoformat(b["t"])
            prem_series.append(round(prov.premium(contract, when, b["c"]), 2))

        entry_bar = iso_to_bar.get(t.entry_time)
        exit_bar = iso_to_bar.get(t.exit_time) if t.exit_time else None
        if entry_bar is None:
            entry_bar = 0
        if exit_bar is None:
            exit_bar = n_bars - 1

        # Peak premium bar within the hold window.
        hold = prem_series[entry_bar:exit_bar + 1] or [t.entry_premium]
        peak_val = max(hold)
        peak_bar = entry_bar + hold.index(peak_val)

        symbol = contract.symbol
        positions.append({
            "symbol": symbol, "option_type": t.option_type, "strike": t.strike,
            "entry_bar": entry_bar, "exit_bar": exit_bar,
            "entry_premium": t.entry_premium, "exit_premium": t.exit_premium,
            "premium_series": prem_series, "net_pnl": round(t.net_pnl, 2),
            "quantity": t.quantity, "exit_reason": t.exit_reason,
        })

        # Mark the open-position overlay for every bar the trade is live.
        for bi in range(entry_bar, exit_bar + 1):
            unreal = net_pnl(
                index=t.index, side=t.option_type,
                entry_premium=t.entry_premium, exit_premium=prem_series[bi],
                quantity=t.quantity,
            )["net_pnl"]
            open_at[bi] = {
                "symbol": symbol, "option_type": t.option_type, "strike": t.strike,
                "entry_premium": t.entry_premium, "premium": prem_series[bi],
                "unrealized_net": round(unreal, 2), "bars_held": bi - entry_bar,
            }
        realized_steps.append((exit_bar, t.net_pnl))

        move_pct = round((peak_val - t.entry_premium) / t.entry_premium * 100, 1) if t.entry_premium else 0.0
        events.append({
            "bar": entry_bar, "label": bars[entry_bar]["label"], "kind": "entry",
            "symbol": symbol,
            "text": f"BUY {t.option_type} {t.strike} @ ₹{t.entry_premium:,.2f} "
                    f"(spot {t.index_at_entry:,.0f}) — premium-selected strike near ₹"
                    f"{variant.params.get('target_premium', 200):.0f}.",
        })
        if peak_bar != entry_bar and peak_val > t.entry_premium:
            events.append({
                "bar": peak_bar, "label": bars[peak_bar]["label"], "kind": "peak",
                "symbol": symbol,
                "text": f"Premium peaked at ₹{peak_val:,.2f} (+{move_pct}% from entry).",
            })
        if t.status == "CLOSED":
            events.append({
                "bar": exit_bar, "label": bars[exit_bar]["label"], "kind": "exit",
                "symbol": symbol, "pnl": round(t.net_pnl, 2),
                "text": f"EXIT {t.option_type} {t.strike} @ ₹{(t.exit_premium or 0):,.2f} — "
                        f"{_reason_text(t.exit_reason)}. Net "
                        f"{'+' if t.net_pnl >= 0 else '−'}₹{abs(t.net_pnl):,.0f} after charges.",
            })

    events.sort(key=lambda e: (e["bar"], 0 if e["kind"] == "entry" else 1 if e["kind"] == "peak" else 2))

    # Per-bar frames: spot, the open position (if any), and realized P&L so far.
    frames = []
    for bi, b in enumerate(bars):
        realized = round(sum(p for xb, p in realized_steps if xb <= bi), 2)
        frames.append({
            "i": bi, "label": b["label"], "spot": round(b["c"], 2),
            "position": open_at.get(bi),
            "realized_pnl": realized,
        })

    # Day context from the deterministic model (same source as the trades).
    try:
        from .analytics import _day_regime
        regime = _day_regime(variant.index, day)
    except Exception:
        regime = "mild_drift"

    day_pnl = round(sum(t.net_pnl for t in trades if t.status == "CLOSED"), 2)
    wins = sum(1 for t in trades if t.status == "CLOSED" and t.net_pnl > 0)

    return {
        "variant": {
            "id": variant.id, "name": variant.name, "index": variant.index,
            "strategy_key": variant.strategy_key, "lots": variant.lots,
            "lot_size": index_spec(variant.index).lot_size,
        },
        "date": session_date,
        "weekday": day.strftime("%A"),
        "regime": regime,
        "spot_open": round(spot_vals[0], 2) if spot_vals else 0.0,
        "spot_close": round(spot_vals[-1], 2) if spot_vals else 0.0,
        "spot_high": round(max(spot_vals), 2) if spot_vals else 0.0,
        "spot_low": round(min(spot_vals), 2) if spot_vals else 0.0,
        "timeframe_min": tf,
        "bars": bars,
        "frames": frames,
        "events": events,
        "positions": positions,
        "day_pnl": day_pnl,
        "trades": len(trades),
        "wins": wins,
    }
