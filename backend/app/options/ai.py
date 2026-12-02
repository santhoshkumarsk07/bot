"""AI Analyst: strategy review + chat.

Offline-first. With no ANTHROPIC_API_KEY the review and chat are produced by a
local rule-based analyst from stored aggregates — zero external calls. When a key
is configured, the same aggregates (summaries only — never individual trades or
identifiers) are sent to the Claude API for a richer narrative, with the local
findings always computed alongside as a reliable backbone.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import User
from . import analytics

log = logging.getLogger("algodesk.ai")

WD = ["Mon", "Tue", "Wed", "Thu", "Fri"]
REGIME_LABEL = {
    "trend_up": "trending-up", "trend_down": "trending-down", "sideways": "sideways",
    "gap_up": "gap-up", "gap_down": "gap-down", "wild": "high-volatility", "mild_drift": "mild-drift",
}


class AIError(Exception):
    pass


def ai_status() -> dict:
    s = get_settings()
    return {
        "enabled": bool(s.anthropic_api_key),
        "model": s.ai_model if s.anthropic_api_key else None,
        "mode": "claude" if s.anthropic_api_key else "local",
        "data_policy": s.ai_send_data,
        "note": ("Claude is connected — only summarized aggregates are sent, never "
                 "individual trades or account details."
                 if s.anthropic_api_key else
                 "Running the local analyst. Add ANTHROPIC_API_KEY to backend/.env to "
                 "enable Claude; only summarized aggregates would ever be sent."),
    }


def build_summary(db: Session, user: User) -> dict:
    """Aggregate-only snapshot of the book. No trade rows, no identifiers."""
    chron = analytics.chronicle(db, user)
    edge = analytics.edge(db, user)
    an = analytics.analytics(db, user)
    reg = analytics.regime(db, user)
    clk = analytics.clock(db, user, "entry")
    wi_best = _best_skip(db, user)

    return {
        "overall": {
            "trades": chron["trades"], "win_rate": chron["win_rate"],
            "booked_pnl": chron["total"], "profit_factor": chron["profit_factor"],
            "avg_per_day": chron["avg_per_day"], "best_day": chron["best_day"],
            "worst_day": chron["worst_day"], "max_drawdown": chron["max_drawdown"],
        },
        "ce_pnl": an["ce_pnl"], "pe_pnl": an["pe_pnl"],
        "by_weekday": an["by_weekday"],
        "by_time": [b for b in clk["buckets"] if b["pnl"]],
        "by_regime": [r for r in reg["by_regime"] if r["trades"] > 0],
        "premium_buckets": [b for b in an["premium_buckets"] if b["trades"] > 0],
        "variants": [
            {"name": r["name"], "trades": r["trades"], "win_rate": r["win_rate"],
             "profit_factor": r["profit_factor"], "total_pnl": r["total_pnl"],
             "classification": r["classification"], "trend": r["trend"]}
            for r in edge["rows"]
        ],
        "best_skip_weekday": wi_best,
    }


def _best_skip(db: Session, user: User) -> dict | None:
    """The single skip-a-weekday filter that helps most (if any)."""
    best = None
    for wd in range(5):
        r = analytics.whatif(db, user, {"skip_weekdays": [wd]})
        if r["improvement"] > 0 and (best is None or r["improvement"] > best["improvement"]):
            best = {"weekday": WD[wd], "improvement": r["improvement"]}
    return best


# ---------------- local rule-based analyst ----------------
def local_findings(s: dict) -> list[dict]:
    o = s["overall"]
    f: list[dict] = []

    if o["trades"] == 0:
        return [{"title": "No trades yet", "severity": "info",
                 "detail": "Run a backtest or let a variant trade, then I can review the edge."}]

    pf, booked = o["profit_factor"], o["booked_pnl"]
    if booked > 0 and pf >= 1.3:
        f.append({"title": "The book has a real edge", "severity": "good",
                  "detail": f"Net +₹{booked:,.0f} at a profit factor of {pf} over {o['trades']} trades. Above 1.3 is a keeper."})
    elif booked > 0:
        f.append({"title": "Marginally positive", "severity": "warn",
                  "detail": f"Net +₹{booked:,.0f} but profit factor is only {pf}. The edge is thin — size down and tighten entries."})
    else:
        f.append({"title": "The book is net negative", "severity": "bad",
                  "detail": f"Net ₹{booked:,.0f} at profit factor {pf}. This is bleeding — the filters below are where to cut."})

    wd = sorted(s["by_weekday"], key=lambda x: x["pnl"])
    if wd:
        f.append({"title": f"{wd[-1]['label']} is your best day, {wd[0]['label']} your worst",
                  "severity": "info",
                  "detail": f"{wd[-1]['label']} nets ₹{wd[-1]['pnl']:,.0f}; {wd[0]['label']} nets ₹{wd[0]['pnl']:,.0f}."})

    reg = sorted(s["by_regime"], key=lambda x: x["pnl"])
    if reg and reg[0]["pnl"] < 0:
        r = reg[0]
        f.append({"title": f"Weak in {REGIME_LABEL.get(r['regime'], r['regime'])} markets",
                  "severity": "warn",
                  "detail": f"₹{r['pnl']:,.0f} over {r['trades']} trades at {r['win_rate']}% win in that regime. Consider standing aside there."})

    tm = sorted(s["by_time"], key=lambda x: x["pnl"])
    if tm and tm[0]["pnl"] < 0:
        f.append({"title": f"The {tm[0]['label']} slot loses", "severity": "warn",
                  "detail": f"Entries around {tm[0]['label']} net ₹{tm[0]['pnl']:,.0f}. The clock page shows the full profile."})

    drops = [v for v in s["variants"] if v["classification"] == "drop"]
    keeps = [v for v in s["variants"] if v["classification"] == "keep"]
    if drops:
        f.append({"title": f"Retire {len(drops)} strategy variant(s)", "severity": "bad",
                  "detail": "Profit factor below 0.8: " + ", ".join(f"{v['name']} (pf {v['profit_factor']})" for v in drops) + "."})
    if keeps:
        f.append({"title": f"Keep {len(keeps)} variant(s)", "severity": "good",
                  "detail": "Pulling their weight: " + ", ".join(f"{v['name']} (+₹{v['total_pnl']:,.0f})" for v in keeps) + "."})

    pb = [b for b in s["premium_buckets"] if b["trades"] >= 5]
    if pb:
        best = max(pb, key=lambda b: b["pnl"])
        f.append({"title": f"The ₹{best['label']} premium band works best", "severity": "info",
                  "detail": f"₹{best['pnl']:,.0f} over {best['trades']} trades buying in that band."})

    if s.get("best_skip_weekday"):
        b = s["best_skip_weekday"]
        f.append({"title": f"Skipping {b['weekday']} would add ₹{b['improvement']:,.0f}", "severity": "good",
                  "detail": "Counterfactual from the What-If Lab — the single highest-impact weekday filter."})

    ce, pe = s["ce_pnl"], s["pe_pnl"]
    if (ce > 0) != (pe > 0):
        side = "CE (calls)" if ce > pe else "PE (puts)"
        f.append({"title": f"Your edge is one-sided — {side}", "severity": "info",
                  "detail": f"CE nets ₹{ce:,.0f}, PE nets ₹{pe:,.0f}. The losing side is dragging the book."})

    return f


def _narrative_from_findings(s: dict, findings: list[dict]) -> str:
    o = s["overall"]
    head = (f"Across {o['trades']} trades the book is "
            f"{'up' if o['booked_pnl'] >= 0 else 'down'} ₹{abs(o['booked_pnl']):,.0f} "
            f"at a {o['win_rate']}% win rate (profit factor {o['profit_factor']}).")
    bullets = " ".join(x["detail"] for x in findings[1:4])
    return head + " " + bullets


# ---------------- Claude ----------------
def _call_claude(system: str, user_text: str) -> str:
    s = get_settings()
    body = json.dumps({
        "model": s.ai_model, "max_tokens": s.ai_max_tokens,
        "system": system, "messages": [{"role": "user", "content": user_text}],
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body,
        headers={"content-type": "application/json", "x-api-key": s.anthropic_api_key,
                 "anthropic-version": "2023-06-01"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        raise AIError(f"Claude API error {e.code}.")
    except Exception as e:  # network/timeout
        raise AIError("Could not reach the Claude API.") from e
    parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
    text = "".join(parts).strip()
    if not text:
        raise AIError("Claude returned an empty response.")
    return text


_REVIEW_SYSTEM = (
    "You are a sober options-trading analyst reviewing an index-options BUYING book "
    "(Nifty/Sensex CE/PE, intraday). You are given summarized aggregates only. Write a "
    "concise, specific review in plain English: lead with the verdict, then the two or "
    "three changes that would help most. No hype, no financial-advice disclaimers, no "
    "invented numbers — use only what is given. 150 words max."
)
_CHAT_SYSTEM = (
    "You are the analyst for an index-options BUYING book. Answer the user's question "
    "using only the summarized aggregates provided. Be specific and brief (under 120 "
    "words). If the data does not cover it, say so. Never invent numbers."
)


def review(db: Session, user: User) -> dict:
    s = get_settings()
    summary = build_summary(db, user)
    findings = local_findings(summary)
    out = {
        "findings": findings,
        "summary_sent": summary if s.ai_send_data != "none" else None,
        "data_policy": s.ai_send_data,
    }
    if s.anthropic_api_key and s.ai_send_data != "none" and summary["overall"]["trades"] > 0:
        try:
            narrative = _call_claude(_REVIEW_SYSTEM, json.dumps(summary))
            out["generated_by"] = "claude"
            out["model"] = s.ai_model
            out["narrative"] = narrative
            return out
        except AIError as e:
            out["note"] = f"{e} Showing the local analysis instead."
    out["generated_by"] = "local"
    out["narrative"] = _narrative_from_findings(summary, findings)
    return out


def chat(db: Session, user: User, message: str, history: list | None = None) -> dict:
    s = get_settings()
    summary = build_summary(db, user)
    if s.anthropic_api_key and s.ai_send_data != "none":
        try:
            ctx = "Book summary (aggregates):\n" + json.dumps(summary) + f"\n\nQuestion: {message}"
            reply = _call_claude(_CHAT_SYSTEM, ctx)
            return {"generated_by": "claude", "model": s.ai_model, "reply": reply}
        except AIError as e:
            return {"generated_by": "local", "reply": local_chat(summary, message),
                    "note": str(e)}
    return {"generated_by": "local", "reply": local_chat(summary, message)}


_SUGGEST_SYSTEM = (
    "You are a disciplined options-trading copilot for an index-option BUYING desk "
    "(paper). You are given the open positions (with distance to target/stop and "
    "unrealized P&L), the time left in the session, and the day's market regime. "
    "Give 2–4 short, concrete, risk-first suggestions — manage stops, book near "
    "target, respect square-off, avoid averaging losers. No hype, no financial-advice "
    "disclaimers, no invented numbers. Under 120 words."
)


def suggest_desk(db: Session, user: User, index: str = "NIFTY") -> dict:
    """Contextual trade suggestions for the Chart Desk: open-position management
    plus a market read. Local rules by default; Claude narrative when configured."""
    from .charges import net_pnl
    from .desk import SESSION_END_MIN, SQUARE_OFF_MIN, _contract, _now_point
    from .service import active_provider
    from ..models import OptionTradeRecord

    index = index.upper()
    prov = active_provider()
    day, minute, now_dt, live = _now_point()
    try:
        regime = _day_regime(index, day)
    except Exception:
        regime = "mild_drift"
    path = prov._day_path(index, day)
    spot = float(path[minute])
    day_move = (spot - float(path[0])) / float(path[0]) * 100 if path[0] else 0.0
    mins_left = max(0, SQUARE_OFF_MIN - minute)

    opens = (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.owner_id == user.id, OptionTradeRecord.source == "manual",
                OptionTradeRecord.status == "OPEN")
        .all()
    )
    positions = []
    for t in opens:
        prem = prov.premium(_contract(t), now_dt)
        unreal = net_pnl(index=t.index, side=t.option_type, entry_premium=t.entry_premium,
                         exit_premium=prem, quantity=t.quantity)["net_pnl"]
        to_tp = round((t.target_premium - prem) / prem * 100, 1) if t.target_premium else None
        to_sl = round((prem - t.stop_premium) / prem * 100, 1) if t.stop_premium else None
        positions.append({
            "symbol": f"{t.option_type} {t.strike}", "option_type": t.option_type,
            "premium": round(prem, 2), "unrealized_net": unreal,
            "to_target_pct": to_tp, "to_stop_pct": to_sl,
        })

    ctx = {"index": index, "regime": REGIME_LABEL.get(regime, regime), "spot": round(spot, 2),
           "day_move_pct": round(day_move, 2), "minutes_to_squareoff": mins_left,
           "market_open": live, "positions": positions}
    suggestions = _local_suggestions(ctx)

    s = get_settings()
    out = {"context": ctx, "suggestions": suggestions, "data_policy": s.ai_send_data}
    if s.anthropic_api_key and s.ai_send_data != "none":
        try:
            out["narrative"] = _call_claude(_SUGGEST_SYSTEM, json.dumps(ctx))
            out["generated_by"] = "claude"
            out["model"] = s.ai_model
            return out
        except AIError as e:
            out["note"] = f"{e} Showing local suggestions."
    out["generated_by"] = "local"
    return out


def _local_suggestions(ctx: dict) -> list[dict]:
    f: list[dict] = []
    if not ctx["market_open"]:
        f.append({"title": "Desk is closed", "severity": "info",
                  "detail": "Market is shut. Plan setups now; the desk reopens at 09:15 and "
                            "auto-exits any position at 15:20."})
    pos = ctx["positions"]
    for p in pos:
        tag = p["symbol"]
        if p["to_target_pct"] is not None and p["to_target_pct"] <= 8:
            f.append({"title": f"{tag}: near target (+{p['to_target_pct']}% away)", "severity": "good",
                      "detail": f"Up ₹{p['unrealized_net']:,.0f}. Consider booking part or trailing the stop up to lock the move."})
        elif p["to_stop_pct"] is not None and p["to_stop_pct"] <= 8:
            f.append({"title": f"{tag}: near stop ({p['to_stop_pct']}% away)", "severity": "bad",
                      "detail": f"At ₹{p['unrealized_net']:,.0f}. Respect the stop — do not widen it or average down."})
        elif p["unrealized_net"] >= 0:
            f.append({"title": f"{tag}: in profit ₹{p['unrealized_net']:,.0f}", "severity": "good",
                      "detail": "Trail the stop toward break-even+ to protect the gain."})
        else:
            f.append({"title": f"{tag}: underwater ₹{p['unrealized_net']:,.0f}", "severity": "warn",
                      "detail": "Hold only to your pre-set stop. Buying options decays with time — don't hope."})
    if pos and ctx["minutes_to_squareoff"] <= 30:
        f.append({"title": f"Square-off in ~{ctx['minutes_to_squareoff']} min", "severity": "warn",
                  "detail": "Index options are intraday here — open positions auto-close at 15:20. Decide exits now."})
    if not pos:
        reg, mv = ctx["regime"], ctx["day_move_pct"]
        if ctx["market_open"]:
            if reg in ("trending-up",) or mv > 0.4:
                bias = "CE bias — trend is up; buy strength on a pullback, not extended."
            elif reg in ("trending-down",) or mv < -0.4:
                bias = "PE bias — trend is down; buy weakness on a bounce, not extended."
            elif reg in ("sideways", "mild-drift"):
                bias = "Range/chop — option buying bleeds here. Stand aside or wait for a clean break."
            else:
                bias = "High volatility — premiums are rich; size down and keep stops tight."
            f.append({"title": f"Flat · {reg} ({mv:+.2f}% today)", "severity": "info", "detail": bias})
    f.append({"title": "Paper & risk-first", "severity": "info",
              "detail": "All paper. Suggestions are mechanical reads, not advice — your stop and sizing rules come first."})
    return f


def local_chat(s: dict, message: str) -> str:
    m = (message or "").lower()
    o = s["overall"]
    if o["trades"] == 0:
        return "There are no trades on the book yet. Run a backtest and ask me again."

    def pnl(x):
        return f"₹{x:,.0f}"

    # Weekday first when "day" is in play, so "worst day" isn't read as "worst variant".
    if any(k in m for k in ("weekday", "monday", "tuesday", "wednesday", "thursday", "friday", "day")):
        wd = sorted(s["by_weekday"], key=lambda x: x["pnl"])
        if wd:
            extra = ""
            if s.get("best_skip_weekday"):
                extra = f" Skipping {s['best_skip_weekday']['weekday']} would add {pnl(s['best_skip_weekday']['improvement'])}."
            return f"Best day: {wd[-1]['label']} ({pnl(wd[-1]['pnl'])}). Worst: {wd[0]['label']} ({pnl(wd[0]['pnl'])})." + extra
    if any(k in m for k in ("best strateg", "which strateg", "keep", "top variant", "which variant", "best variant")):
        keeps = [v for v in s["variants"] if v["classification"] in ("keep", "promising")]
        if keeps:
            b = max(keeps, key=lambda v: v["total_pnl"])
            return f"{b['name']} is the strongest — {pnl(b['total_pnl'])} at profit factor {b['profit_factor']} ({b['win_rate']}% win, trend {b['trend']})."
        return "None of the variants clear the keep bar (profit factor ≥ 1.0 and net positive) yet."
    if any(k in m for k in ("worst", "drop", "retire", "cut")):
        drops = sorted(s["variants"], key=lambda v: v["total_pnl"])
        if drops:
            w = drops[0]
            return f"{w['name']} is the weakest — {pnl(w['total_pnl'])} at profit factor {w['profit_factor']}. Classed '{w['classification']}'."
        return "No variants to rank yet."
    if any(k in m for k in ("regime", "gap", "trend", "sideways", "volatil", "market condition")):
        reg = sorted(s["by_regime"], key=lambda x: x["pnl"])
        if reg:
            return (f"Strongest in {REGIME_LABEL.get(reg[-1]['regime'], reg[-1]['regime'])} ({pnl(reg[-1]['pnl'])}); "
                    f"weakest in {REGIME_LABEL.get(reg[0]['regime'], reg[0]['regime'])} ({pnl(reg[0]['pnl'])}).")
    if any(k in m for k in ("time", "when", "hour", "clock", "slot")):
        tm = sorted(s["by_time"], key=lambda x: x["pnl"])
        if tm:
            return f"Best entry slot: {tm[-1]['label']} ({pnl(tm[-1]['pnl'])}). Worst: {tm[0]['label']} ({pnl(tm[0]['pnl'])})."
    if any(k in m for k in ("ce", "pe", "call", "put", "side")):
        return f"CE (calls) net {pnl(s['ce_pnl'])}; PE (puts) net {pnl(s['pe_pnl'])}."
    # default
    verdict = "up" if o["booked_pnl"] >= 0 else "down"
    return (f"The book is {verdict} {pnl(abs(o['booked_pnl']))} across {o['trades']} trades at "
            f"{o['win_rate']}% win (profit factor {o['profit_factor']}). Ask me about your best/worst "
            f"strategy, weekday, regime, time slot, or CE vs PE.")
