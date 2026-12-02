from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_role
from ..config import get_settings
from ..models import Notification, OptionTradeRecord, OptionVariant, User
from ..options import runner as options_runner
from ..options import strategy as strat_lib
from ..options.calendar import default_calendar
from ..options.charges import net_pnl
from ..options.service import (
    active_provider,
    options_dashboard,
    run_variant,
    trade_premium_path,
    variant_summaries,
    variant_summary,
)
from ..schemas import (
    ChargePreviewRequest,
    NotificationOut,
    OptionTradeOut,
    OptionVariantCreate,
    OptionVariantOut,
    VariantBacktestRequest,
)
from ..services import audit

router = APIRouter(prefix="/api/options", tags=["options"])


@router.get("/dashboard")
def dashboard(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """Aggregated cockpit dashboard data for the current user."""
    return options_dashboard(db, current_user)


@router.get("/analytics")
def analytics_page(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options.analytics import analytics
    return analytics(db, current_user)


@router.get("/chronicle")
def chronicle_page(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options.analytics import chronicle
    return chronicle(db, current_user)


@router.get("/edge")
def edge_page(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options.analytics import edge
    return edge(db, current_user)


@router.get("/clock")
def clock_page(
    mode: str = Query(default="entry", pattern="^(entry|exit)$"),
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    from ..options.analytics import clock
    return clock(db, current_user, mode)


@router.post("/whatif")
def whatif_page(
    filters: dict,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    from ..options.analytics import whatif
    return whatif(db, current_user, filters)


@router.get("/regime")
def regime_page(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options.analytics import regime
    return regime(db, current_user)


@router.get("/funnel")
def funnel_page(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options.analytics import funnel
    return funnel(db, current_user)


@router.post("/combos")
def combos_page(
    payload: dict,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    from ..options.analytics import combos
    ids = payload.get("ids", [])
    return combos(db, current_user, ids)


@router.get("/replay/sessions")
def replay_sessions_list(
    variant_id: int | None = Query(default=None),
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """Trading days that have a Time Machine replay available."""
    from ..options.replay import replay_sessions
    return replay_sessions(db, current_user, variant_id)


@router.get("/replay")
def replay_session(
    variant_id: int = Query(...),
    date_: str = Query(..., alias="date"),
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """Full minute-level replay of one variant on one trading day."""
    from ..options.replay import replay_day
    v = _owned(db, current_user, variant_id)
    try:
        date.fromisoformat(date_)
    except ValueError:
        raise HTTPException(status_code=422, detail="date must be an ISO date.")
    return replay_day(db, current_user, v, date_)


# ---- live control center (gated; stays paper until armed) ----
@router.get("/live/status")
def live_status(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options.live import preflight
    return preflight(db, current_user)


@router.post("/live/dhan/connect")
def live_dhan_connect(
    payload: dict, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    from ..options.live import LiveError, connect_dhan
    try:
        return connect_dhan(db, current_user, payload.get("client_id", ""),
                            payload.get("access_token", ""))
    except LiveError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/live/dhan/routing")
def live_dhan_routing(
    payload: dict, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    from ..options.live import LiveError, set_dhan_live_routing
    try:
        return set_dhan_live_routing(db, current_user, bool(payload.get("on", False)))
    except LiveError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/live/variants/{variant_id}/arm")
def live_arm_variant(
    variant_id: int, payload: dict, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    from ..options.live import LiveError, arm_variant
    try:
        return arm_variant(db, current_user, variant_id, bool(payload.get("live", False)))
    except LiveError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/live/kill")
def live_kill(
    payload: dict, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    from ..options.live import set_kill_switch
    return set_kill_switch(db, current_user, bool(payload.get("on", False)))


# ---- settings (calendar, expiry, integration status) ----
@router.get("/settings")
def settings_get(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options import settings_store as ss
    from ..options.ai import ai_status
    from ..options.charges import DEFAULT_CHARGES
    s = get_settings()
    c = DEFAULT_CHARGES
    return {
        "holidays": ss.holidays_view(db),
        "expiry_weekday": ss.expiry_view(db),
        "weekday_names": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "market_hours": {"open": "09:15", "close": "15:30"},
        "integrations": {
            "telegram": {"configured": bool(s.telegram_bot_token and s.telegram_chat_id)},
            "dhan": {"allow_live_trading": s.allow_live_trading,
                     "configured": bool(s.broker_api_key and s.broker_api_secret),
                     "login_time": s.dhan_login_time},
            "ai": ai_status(),
        },
        "charges": {
            "brokerage_per_order": c.brokerage_per_order, "stt_sell_pct": c.stt_sell_pct,
            "exchange_txn_pct_nse": c.exchange_txn_pct_nse, "exchange_txn_pct_bse": c.exchange_txn_pct_bse,
            "sebi_fee_pct": c.sebi_fee_pct, "stamp_duty_buy_pct": c.stamp_duty_buy_pct, "gst_pct": c.gst_pct,
        },
        "scheduler": {
            "enabled": s.options_scheduler_enabled, "tick_seconds": s.options_tick_seconds,
            "square_off_time": s.options_square_off_time,
        },
        "editable": current_user.role == "admin",
    }


@router.post("/settings/holidays/custom")
def settings_add_holiday(
    payload: dict, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    from ..options import settings_store as ss
    try:
        ss.add_custom_holiday(db, str(payload.get("date", "")), str(payload.get("name", "")).strip())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"holidays": ss.holidays_view(db)}


@router.delete("/settings/holidays/custom/{iso}")
def settings_remove_holiday(
    iso: str, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    from ..options import settings_store as ss
    try:
        ss.remove_custom_holiday(db, iso)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"holidays": ss.holidays_view(db)}


@router.post("/settings/holidays/baseline/toggle")
def settings_toggle_holiday(
    payload: dict, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    from ..options import settings_store as ss
    try:
        ss.toggle_baseline_holiday(db, str(payload.get("date", "")), bool(payload.get("active", True)))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"holidays": ss.holidays_view(db)}


@router.put("/settings/expiry")
def settings_set_expiry(
    payload: dict, db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    from ..options import settings_store as ss
    try:
        ss.set_expiry_weekdays(db, payload)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"expiry_weekday": ss.expiry_view(db)}


# ---- AI analyst (review + chat) ----
@router.get("/ai/status")
def ai_status_ep(current_user: User = Depends(get_current_user)):
    from ..options.ai import ai_status
    return ai_status()


@router.get("/ai/review")
def ai_review_ep(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    from ..options.ai import review
    return review(db, current_user)


@router.post("/ai/suggest")
def ai_suggest_ep(
    payload: dict,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """Contextual Chart Desk suggestions (open positions + market read)."""
    from ..options.ai import suggest_desk
    return suggest_desk(db, current_user, str(payload.get("index", "NIFTY")))


@router.post("/ai/chat")
def ai_chat_ep(
    payload: dict,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    from ..options.ai import chat
    message = str(payload.get("message", "")).strip()
    if not message:
        raise HTTPException(status_code=422, detail="message is required.")
    return chat(db, current_user, message, payload.get("history"))


# ---- chart desk (semi-algo manual trading) ----
@router.post("/desk/refresh")
def desk_refresh(
    payload: dict,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """One poll: run the desk auto-exit engine, then return live desk state.

    Combining them keeps the page to a single call per tick (the auto-exits that
    just fired are returned so the UI can surface them)."""
    from ..options.desk import check_manual_exits, desk_state
    index = str(payload.get("index", "NIFTY"))
    auto = check_manual_exits(db, current_user)
    state = desk_state(db, current_user, index)
    state["auto_closed"] = auto["closed"]
    return state


@router.get("/desk/live-chain")
def desk_live_chain(
    index: str = Query(default="NIFTY"),
    depth: int = Query(default=8, ge=1, le=20),
    current_user: User = Depends(get_current_user),
):
    """Real traded CE/PE premiums + OI from the live NSE option chain (best-effort;
    falls back with `available: false` when NSE is unreachable from this host)."""
    from ..options.nse_live import live_chain
    return live_chain(index, depth)


@router.get("/desk/premium")
def desk_premium(
    index: str = Query(default="NIFTY"),
    strike: int | None = Query(default=None),
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """Intraday CE & PE premium path for a strike (ATM if omitted)."""
    from ..options.desk import premium_series
    return premium_series(index, strike)


@router.post("/desk/order")
def desk_order(
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    from ..options.desk import DeskError, place_manual
    try:
        pos = place_manual(db, current_user, payload)
    except DeskError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return pos


@router.post("/desk/positions/{trade_id}/exit")
def desk_exit(
    trade_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    from ..options.desk import DeskError, exit_manual
    try:
        return exit_manual(db, current_user, trade_id)
    except DeskError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/strategies")
def strategies(current_user: User = Depends(get_current_user)):
    """The options strategy catalog with parameter schemas (UI auto-builds forms)."""
    return strat_lib.list_strategies()


@router.get("/expiries")
def expiries(
    index: str = Query(...),
    count: int = Query(default=4, ge=1, le=12),
    current_user: User = Depends(get_current_user),
):
    try:
        return {
            "index": index.upper(),
            "expiries": [d.isoformat() for d in default_calendar.weekly_expiries(index, count)],
        }
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/chain")
def chain(
    index: str = Query(...),
    expiry: str | None = Query(default=None),
    depth: int = Query(default=12, ge=1, le=30),
    current_user: User = Depends(get_current_user),
):
    exp = date.fromisoformat(expiry) if expiry else default_calendar.next_weekly_expiry(index)
    return active_provider().option_chain(index, exp, depth=depth)


@router.post("/charges/preview")
def charges_preview(
    payload: ChargePreviewRequest, current_user: User = Depends(get_current_user)
):
    r = net_pnl(
        index=payload.index, side="CE",
        entry_premium=payload.entry_premium, exit_premium=payload.exit_premium,
        quantity=payload.quantity,
    )
    b = r["breakdown"]
    return {
        "gross_pnl": r["gross_pnl"], "net_pnl": r["net_pnl"], "charges": r["charges"],
        "breakdown": {
            "brokerage": b.brokerage, "stt": b.stt, "exchange_txn": b.exchange_txn,
            "sebi_fee": b.sebi_fee, "stamp_duty": b.stamp_duty, "gst": b.gst,
        },
    }


# ---- variants ----
@router.get("/variants", response_model=list[OptionVariantOut])
def list_variants(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    rows = (
        db.query(OptionVariant)
        .filter(OptionVariant.owner_id == current_user.id)
        .order_by(OptionVariant.created_at.desc())
        .all()
    )
    return [OptionVariantOut.model_validate(r) for r in rows]


@router.get("/variants/summaries")
def variants_summaries(
    index: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = variant_summaries(db, current_user)
    if index:
        rows = [r for r in rows if r["index"] == index.upper()]
    return rows


@router.post("/variants", response_model=OptionVariantOut, status_code=status.HTTP_201_CREATED)
def create_variant(
    payload: OptionVariantCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    try:
        sdef = strat_lib.get(payload.strategy_key)
    except KeyError as e:
        raise HTTPException(status_code=422, detail=str(e))
    params = {**sdef.defaults(), **payload.params}
    variant = OptionVariant(
        owner_id=current_user.id, name=payload.name, strategy_key=payload.strategy_key,
        index=payload.index.upper(), family=payload.family, params=params,
        lots=payload.lots, mode=payload.mode, status="stopped",
        run_weekdays=payload.run_weekdays,
    )
    db.add(variant)
    db.commit()
    db.refresh(variant)
    audit.record(db, owner_id=current_user.id, category="options",
                 action="variant_created", detail={"variant_id": variant.id})
    return OptionVariantOut.model_validate(variant)


def _owned(db: Session, user: User, variant_id: int) -> OptionVariant:
    v = db.get(OptionVariant, variant_id)
    if v is None or v.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Variant not found.")
    return v


@router.delete("/variants/{variant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_variant(
    variant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    v = _owned(db, current_user, variant_id)
    db.delete(v)
    db.commit()


@router.post("/variants/{variant_id}/backtest")
def backtest_variant(
    variant_id: int,
    payload: VariantBacktestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    v = _owned(db, current_user, variant_id)
    try:
        start = date.fromisoformat(payload.start)
        end = date.fromisoformat(payload.end)
    except ValueError:
        raise HTTPException(status_code=422, detail="start/end must be ISO dates.")
    if end < start:
        raise HTTPException(status_code=422, detail="end must be on/after start.")
    if (end - start).days > 400:
        raise HTTPException(status_code=422, detail="Range too large (max 400 days).")
    summary = run_variant(db, current_user, v, start, end, persist=True)
    audit.record(db, owner_id=current_user.id, category="options",
                 action="variant_backtest", detail={"variant_id": v.id,
                 "start": payload.start, "end": payload.end, "booked": summary["booked_pnl"]})
    return summary


@router.post("/variants/{variant_id}/status", response_model=OptionVariantOut)
def set_variant_status(
    variant_id: int,
    running: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    v = _owned(db, current_user, variant_id)
    v.status = "running" if running else "stopped"
    db.commit()
    db.refresh(v)
    audit.record(db, owner_id=current_user.id, category="options",
                 action="variant_" + v.status, detail={"variant_id": v.id})
    return OptionVariantOut.model_validate(v)


# ---- scheduler + notifications ----
@router.get("/scheduler/status")
def scheduler_status(current_user: User = Depends(get_current_user)):
    s = get_settings()
    return {
        "enabled": s.options_scheduler_enabled,
        "login_time": s.dhan_login_time,
        "tick_seconds": s.options_tick_seconds,
        "square_off_time": s.options_square_off_time,
        "telegram_configured": bool(s.telegram_bot_token and s.telegram_chat_id),
        "note": ("When enabled, variants are evaluated intraday and squared off "
                 "automatically. Dhan login and live orders need your credentials; "
                 "alerts are recorded (and shown here) even without Telegram."),
    }


@router.post("/scheduler/run-now")
def scheduler_run_now(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    """Simulate today's session for your running variants (fires alerts)."""
    return options_runner.run_now_for_user(db, current_user)


@router.post("/scheduler/square-off")
def scheduler_square_off(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    return options_runner.square_off_user(db, current_user)


@router.get("/notifications", response_model=list[NotificationOut])
def notifications(
    limit: int = Query(default=50, ge=1, le=300),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(Notification)
        .filter((Notification.owner_id == current_user.id) | (Notification.owner_id.is_(None)))
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .all()
    )
    return [NotificationOut.model_validate(r) for r in rows]


@router.get("/variants/{variant_id}/summary")
def variant_detail(
    variant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    v = _owned(db, current_user, variant_id)
    return variant_summary(db, current_user, v)


@router.get("/trades/{trade_id}/premium")
def trade_premium(
    trade_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    t = db.get(OptionTradeRecord, trade_id)
    if t is None or t.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Trade not found.")
    return trade_premium_path(db, current_user, t)


@router.get("/variants/{variant_id}/trades", response_model=list[OptionTradeOut])
def variant_trades(
    variant_id: int,
    limit: int = Query(default=200, ge=1, le=2000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _owned(db, current_user, variant_id)
    rows = (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.variant_id == variant_id)
        .order_by(OptionTradeRecord.session_date.desc(), OptionTradeRecord.id.desc())
        .limit(limit)
        .all()
    )
    return [OptionTradeOut.model_validate(r) for r in rows]
