"""Analytics aggregations for the Analytics / Chronicle / Edge pages.

All computed from stored OptionTradeRecord rows (engine output), net of charges.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.orm import Session

from ..models import OptionTradeRecord, OptionVariant, User

WD_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _closed(db: Session, user: User):
    return (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.owner_id == user.id, OptionTradeRecord.status == "CLOSED")
        .order_by(OptionTradeRecord.session_date.asc(), OptionTradeRecord.id.asc())
        .all()
    )


def _by_day(trades) -> dict[str, float]:
    out: dict[str, float] = {}
    for t in trades:
        out[t.session_date] = out.get(t.session_date, 0.0) + t.net_pnl
    return out


def _equity_and_dd(by_day: dict[str, float]):
    curve, run, peak = [], 0.0, 0.0
    for d in sorted(by_day):
        run += by_day[d]
        peak = max(peak, run)
        curve.append({"date": d, "equity": round(run, 2),
                      "drawdown": round(run - peak, 2)})
    return curve


def analytics(db: Session, user: User) -> dict:
    trades = _closed(db, user)
    n = len(trades)
    booked = round(sum(t.net_pnl for t in trades), 2)
    wins = [t for t in trades if t.net_pnl > 0]
    by_day = _by_day(trades)

    by_weekday: dict[str, float] = {}
    by_hour: dict[int, float] = {}
    by_index: dict[str, float] = {}
    expiry_pnl = {"expiry": 0.0, "non_expiry": 0.0}
    for t in trades:
        try:
            dd = date.fromisoformat(t.session_date)
            by_weekday[WD_NAMES[dd.weekday()]] = by_weekday.get(WD_NAMES[dd.weekday()], 0.0) + t.net_pnl
        except Exception:
            pass
        try:
            hr = datetime.fromisoformat(t.entry_time).hour
            by_hour[hr] = by_hour.get(hr, 0.0) + t.net_pnl
        except Exception:
            pass
        by_index[t.index] = by_index.get(t.index, 0.0) + t.net_pnl
        key = "expiry" if t.session_date == t.expiry else "non_expiry"
        expiry_pnl[key] += t.net_pnl

    # Outcome histogram (net P&L bins).
    bins = [(-1e9, -5000), (-5000, -2000), (-2000, 0), (0, 2000), (2000, 5000), (5000, 1e9)]
    labels = ["<-5k", "-5k..-2k", "-2k..0", "0..2k", "2k..5k", ">5k"]
    hist = [0] * len(bins)
    for t in trades:
        for i, (lo, hi) in enumerate(bins):
            if lo <= t.net_pnl < hi:
                hist[i] += 1
                break

    # Premium buckets + move multiplier.
    bucket_edges = [0, 50, 100, 150, 200, 300, 400, 1e9]
    bucket_labels = ["0-50", "50-100", "100-150", "150-200", "200-300", "300-400", "400+"]
    buckets = [{"label": l, "trades": 0, "pnl": 0.0} for l in bucket_labels]
    mult_sum, mult_n = 0.0, 0
    for t in trades:
        for i in range(len(bucket_labels)):
            if bucket_edges[i] <= t.entry_premium < bucket_edges[i + 1]:
                buckets[i]["trades"] += 1
                buckets[i]["pnl"] = round(buckets[i]["pnl"] + t.net_pnl, 2)
                break
        if t.exit_premium is not None and t.index_at_exit is not None:
            dprem = abs(t.exit_premium - t.entry_premium)
            didx = abs(t.index_at_exit - t.index_at_entry)
            if didx > 1:
                mult_sum += dprem / didx
                mult_n += 1

    days = len(by_day)
    return {
        "trades": n, "booked_pnl": booked,
        "win_rate": round(len(wins) / n * 100, 2) if n else 0.0,
        "avg_per_trade": round(booked / n, 2) if n else 0.0,
        "avg_per_day": round(booked / days, 2) if days else 0.0,
        "ce_pnl": round(sum(t.net_pnl for t in trades if t.option_type == "CE"), 2),
        "pe_pnl": round(sum(t.net_pnl for t in trades if t.option_type == "PE"), 2),
        "calendar": [{"date": d, "pnl": round(p, 2)} for d, p in sorted(by_day.items())],
        "equity_curve": _equity_and_dd(by_day),
        "by_weekday": [{"label": k, "pnl": round(v, 2)} for k, v in by_weekday.items()],
        "by_hour": [{"label": str(h), "pnl": round(by_hour.get(h, 0.0), 2)} for h in range(9, 16)],
        "by_index": [{"label": k, "pnl": round(v, 2)} for k, v in by_index.items()],
        "by_expiry": [{"label": "Expiry day", "pnl": round(expiry_pnl["expiry"], 2)},
                      {"label": "Non-expiry", "pnl": round(expiry_pnl["non_expiry"], 2)}],
        "outcome_histogram": [{"label": labels[i], "count": hist[i]} for i in range(len(bins))],
        "premium_buckets": buckets,
        "move_multiplier": round(mult_sum / mult_n, 3) if mult_n else 0.0,
    }


def chronicle(db: Session, user: User) -> dict:
    trades = _closed(db, user)
    by_day = _by_day(trades)
    booked = round(sum(v for v in by_day.values()), 2)
    wins = [t for t in trades if t.net_pnl > 0]
    losses = [t for t in trades if t.net_pnl <= 0]
    gp = sum(t.net_pnl for t in wins)
    gl = abs(sum(t.net_pnl for t in losses))

    curve = _equity_and_dd(by_day)
    max_dd = min((c["drawdown"] for c in curve), default=0.0)
    day_vals = list(by_day.values())

    # Weekly / monthly aggregation.
    weekly: dict[str, float] = {}
    monthly: dict[str, float] = {}
    for d, p in by_day.items():
        dd = date.fromisoformat(d)
        wk = f"{dd.isocalendar().year}-W{dd.isocalendar().week:02d}"
        mo = f"{dd.year}-{dd.month:02d}"
        weekly[wk] = weekly.get(wk, 0.0) + p
        monthly[mo] = monthly.get(mo, 0.0) + p

    return {
        "total": booked,
        "win_rate": round(len(wins) / len(trades) * 100, 2) if trades else 0.0,
        "trades": len(trades),
        "wins": len(wins), "losses": len(losses),
        "avg_per_day": round(booked / len(by_day), 2) if by_day else 0.0,
        "best_day": round(max(day_vals), 2) if day_vals else 0.0,
        "worst_day": round(min(day_vals), 2) if day_vals else 0.0,
        "max_daily_loss": round(min(day_vals), 2) if day_vals else 0.0,
        "deepest_dip": round(max_dd, 2),
        "max_drawdown": round(max_dd, 2),
        "profit_factor": round(gp / gl, 2) if gl else (999.0 if gp else 0.0),
        "current_equity": round(booked, 2),
        "daily": [{"label": d, "pnl": round(p, 2)} for d, p in sorted(by_day.items())],
        "weekly": [{"label": k, "pnl": round(v, 2)} for k, v in sorted(weekly.items())],
        "monthly": [{"label": k, "pnl": round(v, 2)} for k, v in sorted(monthly.items())],
    }


MIN_TRADES, MIN_DAYS = 20, 8


def _classify(trades: int, days: int, pf: float, total: float) -> str:
    if trades < MIN_TRADES or days < MIN_DAYS:
        return "no_data"
    if pf >= 1.3 and total > 0:
        return "keep"
    if pf >= 1.0 and total > 0:
        return "promising"
    if pf >= 0.8:
        return "watch"
    return "drop"


def _bucket(hhmm: str) -> int:
    """30-min bucket index from an ISO time string (09:15 → 0)."""
    try:
        t = datetime.fromisoformat(hhmm)
        minute = (t.hour - 9) * 60 + (t.minute - 15)
        return max(0, min(12, minute // 30))
    except Exception:
        return 0


BUCKET_LABELS = [f"{9 + (15 + i*30)//60:02d}:{(15 + i*30)%60:02d}" for i in range(13)]


def clock(db: Session, user: User, mode: str = "entry") -> dict:
    trades = _closed(db, user)
    radial = [0.0] * 13
    wd_heat: dict[tuple[int, int], float] = {}
    exp_heat: dict[tuple[str, int], float] = {}
    for t in trades:
        ts = t.entry_time if mode == "entry" else (t.exit_time or t.entry_time)
        b = _bucket(ts)
        radial[b] += t.net_pnl
        try:
            wd = date.fromisoformat(t.session_date).weekday()
            wd_heat[(wd, b)] = wd_heat.get((wd, b), 0.0) + t.net_pnl
        except Exception:
            pass
        ekey = "Expiry" if t.session_date == t.expiry else "Non-expiry"
        exp_heat[(ekey, b)] = exp_heat.get((ekey, b), 0.0) + t.net_pnl

    return {
        "mode": mode,
        "total": round(sum(t.net_pnl for t in trades), 2),
        "buckets": [{"label": BUCKET_LABELS[i], "pnl": round(radial[i], 2)} for i in range(13)],
        "weekday_heat": [
            {"row": WD_NAMES[wd], "cells": [round(wd_heat.get((wd, b), 0.0), 2) for b in range(13)]}
            for wd in range(5)
        ],
        "expiry_heat": [
            {"row": r, "cells": [round(exp_heat.get((r, b), 0.0), 2) for b in range(13)]}
            for r in ("Expiry", "Non-expiry")
        ],
        "bucket_labels": BUCKET_LABELS,
    }


def whatif(db: Session, user: User, filters: dict) -> dict:
    """Recompute equity if the given filters had been applied. Supported:
    entry_after/entry_before ('HH:MM'), skip_weekdays (list of 0–4)."""
    trades = _closed(db, user)
    after = filters.get("entry_after")
    before = filters.get("entry_before")
    skip_wd = set(filters.get("skip_weekdays") or [])

    def kept(t) -> bool:
        hhmm = t.entry_time[11:16] if len(t.entry_time) >= 16 else "09:15"
        if after and hhmm < after:
            return False
        if before and hhmm > before:
            return False
        try:
            if date.fromisoformat(t.session_date).weekday() in skip_wd:
                return False
        except Exception:
            pass
        return True

    actual_by_day = _by_day(trades)
    filt = [t for t in trades if kept(t)]
    filt_by_day = _by_day(filt)
    actual_total = round(sum(actual_by_day.values()), 2)
    filt_total = round(sum(filt_by_day.values()), 2)
    improvement = round(filt_total - actual_total, 2)

    return {
        "actual_total": actual_total,
        "filtered_total": filt_total,
        "improvement": improvement,
        "improvement_pct": round(improvement / abs(actual_total) * 100, 2) if actual_total else 0.0,
        "removed_trades": len(trades) - len(filt),
        "kept_trades": len(filt),
        "actual_curve": _equity_and_dd(actual_by_day),
        "filtered_curve": _equity_and_dd(filt_by_day),
    }


def _day_regime(index: str, day: date) -> str:
    from .service import active_provider
    prov = active_provider()
    path = prov._day_path(index, day)
    o, c = float(path[0]), float(path[-1])
    hi, lo = float(max(path)), float(min(path))
    ret = (c - o) / o * 100
    rng = (hi - lo) / o * 100
    prev = active_provider()._day_path(index, _prev_trading(day))
    gap = (o - float(prev[-1])) / float(prev[-1]) * 100
    if gap > 0.7:
        return "gap_up"
    if gap < -0.7:
        return "gap_down"
    if rng > 2.5:
        return "wild"
    if ret > 0.5:
        return "trend_up"
    if ret < -0.5:
        return "trend_down"
    if rng < 0.8 and abs(ret) < 0.3:
        return "sideways"
    return "mild_drift"


def _prev_trading(d: date) -> date:
    from .calendar import default_calendar
    return default_calendar.previous_trading_day(d)


REGIMES = ["trend_up", "trend_down", "sideways", "gap_up", "gap_down", "wild", "mild_drift"]


def regime(db: Session, user: User) -> dict:
    trades = _closed(db, user)
    regime_cache: dict[tuple[str, str], str] = {}

    def reg_for(t):
        key = (t.index, t.session_date)
        if key not in regime_cache:
            try:
                regime_cache[key] = _day_regime(t.index, date.fromisoformat(t.session_date))
            except Exception:
                regime_cache[key] = "mild_drift"
        return regime_cache[key]

    by_regime: dict[str, dict] = {r: {"pnl": 0.0, "trades": 0, "wins": 0} for r in REGIMES}
    for t in trades:
        r = reg_for(t)
        by_regime[r]["pnl"] += t.net_pnl
        by_regime[r]["trades"] += 1
        if t.net_pnl > 0:
            by_regime[r]["wins"] += 1

    # Strategy × regime matrix (by variant).
    variants = db.query(OptionVariant).filter(OptionVariant.owner_id == user.id).all()
    matrix = []
    for v in variants:
        row = {"name": v.name, "cells": {}}
        for r in REGIMES:
            vt = [t for t in trades if t.variant_id == v.id and reg_for(t) == r]
            row["cells"][r] = round(sum(t.net_pnl for t in vt), 2)
        matrix.append(row)

    return {
        "regimes": REGIMES,
        "by_regime": [{
            "regime": r, "pnl": round(by_regime[r]["pnl"], 2), "trades": by_regime[r]["trades"],
            "win_rate": round(by_regime[r]["wins"] / by_regime[r]["trades"] * 100, 2) if by_regime[r]["trades"] else 0.0,
        } for r in REGIMES],
        "matrix": matrix,
    }


def funnel(db: Session, user: User) -> dict:
    """Signal funnel. In paper mode every entry fills; live mode surfaces
    margin / rejection / timeout reasons via the broker adapter."""
    trades = _closed(db, user)
    entries = len(trades)  # each trade is one entry signal that filled
    variants = db.query(OptionVariant).filter(OptionVariant.owner_id == user.id).all()
    per_variant = []
    for v in variants:
        vt = [t for t in trades if t.variant_id == v.id]
        per_variant.append({
            "name": v.name,
            "ce": sum(1 for t in vt if t.option_type == "CE"),
            "pe": sum(1 for t in vt if t.option_type == "PE"),
        })
    return {
        "stages": [
            {"label": "Rules fired", "count": entries},
            {"label": "Orders sent", "count": entries},
            {"label": "Accepted", "count": entries},
            {"label": "Filled", "count": entries},
        ],
        "fill_rate": 100.0 if entries else 0.0,
        "missed": 0,
        "missed_reasons": [],
        "per_variant": per_variant,
        "note": "Paper mode fills every signal. Live mode records missed signals "
                "(no margin, rejected, timeout, rate limit) from the broker.",
    }


def combos(db: Session, user: User, ids: list[int]) -> dict:
    trades = _closed(db, user)
    variants = {v.id: v for v in db.query(OptionVariant).filter(
        OptionVariant.owner_id == user.id, OptionVariant.id.in_(ids)).all()}
    series: dict[int, dict[str, float]] = {}
    for vid in variants:
        series[vid] = _by_day([t for t in trades if t.variant_id == vid])

    all_days = sorted(set().union(*[set(s) for s in series.values()]) if series else set())
    combined_by_day = {d: sum(series[vid].get(d, 0.0) for vid in series) for d in all_days}

    # Correlation matrix of daily P&L.
    import math
    def corr(a, b):
        xs = [series[a].get(d, 0.0) for d in all_days]
        ys = [series[b].get(d, 0.0) for d in all_days]
        n = len(xs)
        if n < 2:
            return 0.0
        mx, my = sum(xs) / n, sum(ys) / n
        cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
        sy = math.sqrt(sum((y - my) ** 2 for y in ys))
        return round(cov / (sx * sy), 2) if sx and sy else 0.0

    vids = list(variants)
    matrix = [[corr(a, b) for b in vids] for a in vids]
    best_single = max((round(sum(series[v].values()), 2) for v in series), default=0.0)

    return {
        "variants": [{"id": vid, "name": variants[vid].name} for vid in vids],
        "combined_total": round(sum(combined_by_day.values()), 2),
        "best_single": best_single,
        "combined_curve": _equity_and_dd(combined_by_day),
        "correlation": {"ids": vids, "names": [variants[v].name for v in vids], "matrix": matrix},
    }


def edge(db: Session, user: User) -> dict:
    variants = db.query(OptionVariant).filter(OptionVariant.owner_id == user.id).all()
    rows = []
    counts = {"keep": 0, "promising": 0, "watch": 0, "drop": 0, "no_data": 0}
    for v in variants:
        vt = [t for t in _closed(db, user) if t.variant_id == v.id]
        total = round(sum(t.net_pnl for t in vt), 2)
        wins = [t for t in vt if t.net_pnl > 0]
        gp = sum(t.net_pnl for t in wins)
        gl = abs(sum(t.net_pnl for t in vt if t.net_pnl <= 0))
        pf = round(gp / gl, 2) if gl else (999.0 if gp else 0.0)
        days = len(set(t.session_date for t in vt))
        n = len(vt)
        # Recent trend: last third vs first third booked.
        trend = "flat"
        if n >= 9:
            third = n // 3
            early = sum(t.net_pnl for t in vt[:third])
            late = sum(t.net_pnl for t in vt[-third:])
            trend = "improving" if late > early else "fading" if late < early else "flat"
        cls = _classify(n, days, pf, total)
        counts[cls] += 1
        rows.append({
            "id": v.id, "name": v.name, "index": v.index, "trades": n, "days": days,
            "win_rate": round(len(wins) / n * 100, 2) if n else 0.0,
            "profit_factor": pf, "total_pnl": total,
            "pnl_per_trade": round(total / n, 2) if n else 0.0,
            "classification": cls, "trend": trend,
        })
    return {
        "variants": len(variants),
        "counts": counts,
        "rows": rows,
        "rule": {
            "min_trades": MIN_TRADES, "min_days": MIN_DAYS,
            "keep": "profit factor ≥ 1.3 and net positive",
            "promising": "profit factor ≥ 1.0 and net positive",
            "watch": "profit factor 0.8–1.0",
            "drop": "profit factor < 0.8",
        },
    }
