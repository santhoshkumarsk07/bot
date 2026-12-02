"""Strategy scheduler / automated runner.

When enabled (SCHEDULER_ENABLED=true), a background scheduler periodically
evaluates every strategy marked `live` for every user, computes its latest
signal on fresh market data, and routes the resulting order through the OMS
(which applies risk checks and the active broker — paper unless live is
explicitly enabled). At the configured square-off time it flattens open
intraday positions.

Safety: disabled by default. Even when enabled, orders go through the OMS, so
the kill switch and risk limits still apply, and live orders still require the
global `allow_live_trading` switch plus a per-account live flag.
"""
from __future__ import annotations

import logging
from datetime import datetime

import pandas as pd
from apscheduler.schedulers.background import BackgroundScheduler

from .. import market_data
from .. import strategies as strat_lib
from ..config import get_settings
from ..database import SessionLocal
from ..models import Strategy, Trade, User
from . import audit, oms, risk

log = logging.getLogger("algodesk.scheduler")

_scheduler: BackgroundScheduler | None = None


def _latest_signal(strategy: Strategy) -> tuple[bool, str]:
    data = market_data.get_price_data(strategy.symbol, days=400)
    df = pd.DataFrame(
        {"open": data.open, "high": data.high, "low": data.low,
         "close": data.close, "volume": data.volume},
        index=pd.to_datetime(data.dates),
    )
    params = strat_lib.resolve_params(strategy.strategy_type, strategy.params)
    signals = strat_lib.generate_signals(strategy.strategy_type, df, params)
    return bool(signals[-1] == 1), data.source


def run_live_strategies_once(owner_id: int | None = None) -> dict:
    """Evaluate live strategies and act. With owner_id, only that user's.

    Returns a summary (also used by the manual trigger and tests).
    """
    db = SessionLocal()
    acted = []
    try:
        q = db.query(Strategy).filter(Strategy.status == "live")
        if owner_id is not None:
            q = q.filter(Strategy.owner_id == owner_id)
        live = q.all()
        for strat in live:
            user = db.get(User, strat.owner_id)
            if user is None:
                continue
            try:
                want_long, source = _latest_signal(strat)
            except Exception as e:  # data failure shouldn't kill the loop
                log.warning("signal failed for strategy %s: %s", strat.id, e)
                continue

            open_trade = (
                db.query(Trade)
                .filter(
                    Trade.owner_id == user.id,
                    Trade.strategy_id == strat.id,
                    Trade.status == "OPEN",
                )
                .first()
            )
            rs = risk.load_settings(db, user.id)
            if want_long and open_trade is None:
                order = oms.place_order(
                    db, user, symbol=strat.symbol, side="BUY",
                    quantity=strat.quantity, strategy_id=strat.id, risk_settings=rs,
                )
                acted.append({"strategy": strat.id, "action": "BUY", "status": order.status})
            elif not want_long and open_trade is not None:
                order = oms.place_order(
                    db, user, symbol=strat.symbol, side="SELL",
                    quantity=open_trade.quantity, strategy_id=strat.id, risk_settings=rs,
                )
                acted.append({"strategy": strat.id, "action": "SELL", "status": order.status})
    finally:
        db.close()
    log.info("scheduler tick: %d actions", len(acted))
    return {"acted": acted, "ran_at": datetime.utcnow().isoformat()}


def check_exit_levels(owner_id: int | None = None) -> dict:
    """Auto-exit open positions that have hit their strategy's stop-loss or
    take-profit level, using the latest real price. Runs independently of the
    signal check so a position is protected intrabar, not only on a signal flip.
    """
    db = SessionLocal()
    exits = []
    try:
        q = db.query(Trade).filter(Trade.status == "OPEN", Trade.strategy_id.isnot(None))
        if owner_id is not None:
            q = q.filter(Trade.owner_id == owner_id)
        open_trades = q.all()

        # Cache quotes per symbol within a tick.
        quote_cache: dict[str, float] = {}

        for t in open_trades:
            strat = db.get(Strategy, t.strategy_id)
            user = db.get(User, t.owner_id)
            if strat is None or user is None:
                continue
            if strat.stop_loss_pct <= 0 and strat.take_profit_pct <= 0:
                continue

            if t.symbol not in quote_cache:
                try:
                    quote_cache[t.symbol] = market_data.get_last_price(t.symbol)["price"]
                except Exception as e:
                    log.warning("quote failed for %s: %s", t.symbol, e)
                    continue
            price = quote_cache[t.symbol]

            stop_price = (
                t.entry_price * (1 - strat.stop_loss_pct / 100.0)
                if strat.stop_loss_pct > 0 else None
            )
            target_price = (
                t.entry_price * (1 + strat.take_profit_pct / 100.0)
                if strat.take_profit_pct > 0 else None
            )

            reason = None
            if stop_price is not None and price <= stop_price:
                reason = "stop_loss"
            elif target_price is not None and price >= target_price:
                reason = "take_profit"
            if reason is None:
                continue

            order = oms.place_order(
                db, user, symbol=t.symbol, side="SELL", quantity=t.quantity,
                strategy_id=t.strategy_id, risk_settings=risk.load_settings(db, user.id),
            )
            exits.append(
                {"trade": t.id, "reason": reason, "price": price, "order": order.status}
            )
            audit.record(
                db, owner_id=user.id, category="order", action="auto_exit",
                detail={"trade": t.id, "reason": reason, "price": price,
                        "stop": stop_price, "target": target_price},
            )
    finally:
        db.close()
    if exits:
        log.info("level exits: %d", len(exits))
    return {"exits": exits}


def tick(owner_id: int | None = None) -> dict:
    """One full automation pass: enforce exit levels first, then act on signals."""
    levels = check_exit_levels(owner_id)
    signals = run_live_strategies_once(owner_id)
    return {"level_exits": levels["exits"], "signal_actions": signals["acted"]}


def square_off_all() -> dict:
    """Flatten all open positions (intraday square-off)."""
    db = SessionLocal()
    closed = []
    try:
        open_trades = db.query(Trade).filter(Trade.status == "OPEN").all()
        for t in open_trades:
            user = db.get(User, t.owner_id)
            if user is None:
                continue
            order = oms.place_order(
                db, user, symbol=t.symbol, side="SELL", quantity=t.quantity,
                strategy_id=t.strategy_id, risk_settings=risk.load_settings(db, user.id),
            )
            closed.append({"trade": t.id, "status": order.status})
    finally:
        db.close()
    log.info("square-off: %d positions", len(closed))
    return {"closed": closed}


def start_scheduler() -> None:
    global _scheduler
    settings = get_settings()
    if not settings.scheduler_enabled:
        log.info("scheduler disabled (SCHEDULER_ENABLED=false)")
        return
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(
        tick,
        "interval",
        seconds=max(settings.scheduler_interval_seconds, 30),
        id="automation_tick",
        max_instances=1,
        coalesce=True,
    )
    if settings.square_off_time:
        try:
            hh, mm = settings.square_off_time.split(":")
            _scheduler.add_job(
                square_off_all, "cron", hour=int(hh), minute=int(mm),
                id="square_off", max_instances=1,
            )
        except ValueError:
            log.warning("invalid square_off_time '%s'", settings.square_off_time)
    _scheduler.start()
    log.info("scheduler started: interval=%ss", settings.scheduler_interval_seconds)


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
