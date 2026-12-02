"""Pre-trade risk engine.

Every order passes through `check_order` before it reaches a broker. Limits are
per-user and configurable via RiskSettings (stored on the user's risk profile,
with safe defaults). A failed check blocks the order and is audited.

Checks implemented:
  - kill_switch: when on, all new orders are blocked.
  - max_open_positions: cap simultaneous open trades.
  - max_order_value: cap notional of a single order.
  - max_daily_loss: block new orders once realized loss today exceeds the limit.
  - max_symbol_exposure: cap notional per symbol across open positions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import OptionTradeRecord, RiskProfile, Trade


@dataclass
class RiskSettings:
    kill_switch: bool = False
    max_open_positions: int = 20
    max_order_value: float = 1_000_000.0
    max_daily_loss: float = 100_000.0
    max_symbol_exposure: float = 2_000_000.0


DEFAULT_RISK = RiskSettings()


def load_settings(db: Session, owner_id: int) -> RiskSettings:
    profile = (
        db.query(RiskProfile).filter(RiskProfile.owner_id == owner_id).first()
    )
    if profile is None:
        return RiskSettings()
    return RiskSettings(
        kill_switch=profile.kill_switch,
        max_open_positions=profile.max_open_positions,
        max_order_value=profile.max_order_value,
        max_daily_loss=profile.max_daily_loss,
        max_symbol_exposure=profile.max_symbol_exposure,
    )


class RiskRejection(Exception):
    def __init__(self, rule: str, message: str):
        self.rule = rule
        self.message = message
        super().__init__(message)


def _start_of_today_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def check_order(
    db: Session,
    *,
    owner_id: int,
    symbol: str,
    side: str,
    quantity: int,
    price: float,
    settings: RiskSettings = DEFAULT_RISK,
) -> None:
    """Raise RiskRejection if the order violates a limit."""
    if settings.kill_switch:
        raise RiskRejection("kill_switch", "Trading is halted by the kill switch.")

    order_value = abs(quantity * price)
    if order_value > settings.max_order_value:
        raise RiskRejection(
            "max_order_value",
            f"Order value ₹{order_value:,.0f} exceeds the limit ₹{settings.max_order_value:,.0f}.",
        )

    open_trades = (
        db.query(Trade)
        .filter(Trade.owner_id == owner_id, Trade.status == "OPEN")
        .all()
    )
    if side.upper() == "BUY" and len(open_trades) >= settings.max_open_positions:
        raise RiskRejection(
            "max_open_positions",
            f"Already at the max open positions limit ({settings.max_open_positions}).",
        )

    symbol_exposure = sum(
        t.quantity * t.entry_price for t in open_trades if t.symbol == symbol
    )
    if side.upper() == "BUY" and symbol_exposure + order_value > settings.max_symbol_exposure:
        raise RiskRejection(
            "max_symbol_exposure",
            f"Exposure in {symbol} would exceed ₹{settings.max_symbol_exposure:,.0f}.",
        )

    today_pnl = (
        db.query(Trade)
        .filter(
            Trade.owner_id == owner_id,
            Trade.status == "CLOSED",
            Trade.closed_at >= _start_of_today_utc(),
        )
        .all()
    )
    realized_today = sum(t.pnl for t in today_pnl)
    if realized_today <= -abs(settings.max_daily_loss):
        raise RiskRejection(
            "max_daily_loss",
            f"Daily loss limit reached (realized ₹{realized_today:,.0f}). New orders blocked.",
        )


def check_option_order(
    db: Session,
    *,
    owner_id: int,
    symbol: str,
    quantity: int,
    premium: float,
    session_date: str,
    settings: RiskSettings = DEFAULT_RISK,
) -> None:
    """Pre-trade risk check for an options BUY, mirroring `check_order` but
    against the options book (OptionTradeRecord). Index options are bought, so
    the order value is the full premium outlay (premium × quantity)."""
    if settings.kill_switch:
        raise RiskRejection("kill_switch", "Trading is halted by the kill switch.")

    order_value = abs(quantity * premium)
    if order_value > settings.max_order_value:
        raise RiskRejection(
            "max_order_value",
            f"Order value ₹{order_value:,.0f} exceeds the limit ₹{settings.max_order_value:,.0f}.",
        )

    open_opts = (
        db.query(OptionTradeRecord)
        .filter(OptionTradeRecord.owner_id == owner_id, OptionTradeRecord.status == "OPEN")
        .all()
    )
    if len(open_opts) >= settings.max_open_positions:
        raise RiskRejection(
            "max_open_positions",
            f"Already at the max open positions limit ({settings.max_open_positions}).",
        )

    exposure = sum(
        o.quantity * o.entry_premium for o in open_opts
        if f"{o.index} {o.strike} {o.option_type}" == symbol
    )
    if exposure + order_value > settings.max_symbol_exposure:
        raise RiskRejection(
            "max_symbol_exposure",
            f"Exposure in {symbol} would exceed ₹{settings.max_symbol_exposure:,.0f}.",
        )

    realized_today = sum(
        o.net_pnl for o in db.query(OptionTradeRecord).filter(
            OptionTradeRecord.owner_id == owner_id,
            OptionTradeRecord.status == "CLOSED",
            OptionTradeRecord.session_date == session_date,
        ).all()
    )
    if realized_today <= -abs(settings.max_daily_loss):
        raise RiskRejection(
            "max_daily_loss",
            f"Daily loss limit reached (realized ₹{realized_today:,.0f}). New orders blocked.",
        )
