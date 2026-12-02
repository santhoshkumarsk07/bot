from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Organization(Base):
    """A tenant. Every user belongs to one organization."""

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# Roles, most privileged first. admin: manage org/members/risk/brokers.
# trader: place orders and manage own strategies. viewer: read-only.
ROLES = ("admin", "trader", "viewer")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    org_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )
    role: Mapped[str] = mapped_column(String(20), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    strategies: Mapped[list["Strategy"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    trades: Mapped[list["Trade"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class Strategy(Base):
    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    symbol: Mapped[str] = mapped_column(String(40))
    # Strategy selection from the strategy library + its parameter dict.
    strategy_type: Mapped[str] = mapped_column(String(50), default="sma_crossover")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    capital: Mapped[float] = mapped_column(Float, default=100000.0)
    stop_loss_pct: Mapped[float] = mapped_column(Float, default=2.0)
    take_profit_pct: Mapped[float] = mapped_column(Float, default=4.0)
    # "live" | "paper" | "stopped"
    status: Mapped[str] = mapped_column(String(20), default="paper")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    owner: Mapped[User] = relationship(back_populates="strategies")
    trades: Mapped[list["Trade"]] = relationship(
        back_populates="strategy", cascade="all, delete-orphan"
    )


class Trade(Base):
    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    strategy_id: Mapped[int | None] = mapped_column(
        ForeignKey("strategies.id"), nullable=True
    )
    symbol: Mapped[str] = mapped_column(String(40))
    side: Mapped[str] = mapped_column(String(10))  # BUY | SELL
    quantity: Mapped[int] = mapped_column(Integer)
    entry_price: Mapped[float] = mapped_column(Float)
    exit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    pnl: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(10), default="OPEN")  # OPEN | CLOSED
    opened_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    owner: Mapped[User] = relationship(back_populates="trades")
    strategy: Mapped[Strategy | None] = relationship(back_populates="trades")


class BrokerAccount(Base):
    """A user's connection to a brokerage. Secrets are stored encrypted."""

    __tablename__ = "broker_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(30))  # paper | kotak_neo | alice_blue
    label: Mapped[str] = mapped_column(String(80), default="")
    # Non-secret connection fields (user id, client code, etc.).
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    # Encrypted secrets blob {api_key, api_secret, ...} (Fernet).
    secrets_enc: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    live_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="disconnected")
    last_connected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Order(Base):
    """An order with a full lifecycle, routed through the OMS to a broker."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    broker_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("broker_accounts.id"), nullable=True
    )
    strategy_id: Mapped[int | None] = mapped_column(
        ForeignKey("strategies.id"), nullable=True
    )
    trade_id: Mapped[int | None] = mapped_column(ForeignKey("trades.id"), nullable=True)

    provider: Mapped[str] = mapped_column(String(30), default="paper")
    broker_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Idempotency key so a retry never double-submits.
    client_order_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    symbol: Mapped[str] = mapped_column(String(40))
    side: Mapped[str] = mapped_column(String(4))  # BUY | SELL
    quantity: Mapped[int] = mapped_column(Integer)
    order_type: Mapped[str] = mapped_column(String(10), default="MARKET")  # MARKET|LIMIT
    product: Mapped[str] = mapped_column(String(10), default="MIS")  # MIS|CNC|NRML
    limit_price: Mapped[float | None] = mapped_column(Float, nullable=True)

    # PENDING -> SUBMITTED -> (FILLED|PARTIAL|REJECTED|CANCELLED)
    status: Mapped[str] = mapped_column(String(12), default="PENDING")
    filled_quantity: Mapped[int] = mapped_column(Integer, default=0)
    average_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    status_message: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )


class LoginGuard(Base):
    """Tracks failed login attempts per email for lockout (brute-force defense)."""

    __tablename__ = "login_guards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )


class RiskProfile(Base):
    """Per-user risk limits enforced by the OMS pre-trade check."""

    __tablename__ = "risk_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), unique=True, index=True
    )
    kill_switch: Mapped[bool] = mapped_column(Boolean, default=False)
    max_open_positions: Mapped[int] = mapped_column(Integer, default=20)
    max_order_value: Mapped[float] = mapped_column(Float, default=1_000_000.0)
    max_daily_loss: Mapped[float] = mapped_column(Float, default=100_000.0)
    max_symbol_exposure: Mapped[float] = mapped_column(Float, default=2_000_000.0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )


class OptionVariant(Base):
    """A configured instance of an options strategy (one strategy_key + params).

    Many variants of the same base strategy run in parallel, each 1 lot, each in
    paper mode by default. Live mode is per-variant and gated.
    """

    __tablename__ = "option_variants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    strategy_key: Mapped[str] = mapped_column(String(60))
    index: Mapped[str] = mapped_column(String(20))        # NIFTY | SENSEX
    family: Mapped[str] = mapped_column(String(30), default="index_options")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    lots: Mapped[int] = mapped_column(Integer, default=1)
    mode: Mapped[str] = mapped_column(String(10), default="paper")  # paper | live
    status: Mapped[str] = mapped_column(String(12), default="stopped")  # running|stopped
    # Weekdays this variant trades (Mon=0 … Fri=4). Default: all weekdays.
    run_weekdays: Mapped[list] = mapped_column(JSON, default=lambda: [0, 1, 2, 3, 4])
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class OptionTradeRecord(Base):
    """A completed (or open) options paper/live trade with rich detail."""

    __tablename__ = "option_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    variant_id: Mapped[int | None] = mapped_column(
        ForeignKey("option_variants.id"), nullable=True, index=True
    )
    session_date: Mapped[str] = mapped_column(String(10), index=True)
    index: Mapped[str] = mapped_column(String(20))
    option_type: Mapped[str] = mapped_column(String(2))   # CE | PE
    strike: Mapped[int] = mapped_column(Integer)
    expiry: Mapped[str] = mapped_column(String(12))
    entry_time: Mapped[str] = mapped_column(String(32))
    exit_time: Mapped[str | None] = mapped_column(String(32), nullable=True)
    entry_premium: Mapped[float] = mapped_column(Float)
    exit_premium: Mapped[float | None] = mapped_column(Float, nullable=True)
    quantity: Mapped[int] = mapped_column(Integer)
    index_at_entry: Mapped[float] = mapped_column(Float)
    index_at_exit: Mapped[float | None] = mapped_column(Float, nullable=True)
    premium_peak: Mapped[float] = mapped_column(Float, default=0.0)
    premium_low: Mapped[float] = mapped_column(Float, default=0.0)
    gross_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    charges: Mapped[float] = mapped_column(Float, default=0.0)
    net_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    exit_reason: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(10), default="CLOSED")
    # How this trade originated: "engine" (strategy/backtest) or "manual" (Chart Desk).
    source: Mapped[str] = mapped_column(String(10), default="engine", index=True)
    # Caller-set auto-exit levels for manual desk trades (absolute premium).
    target_premium: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_premium: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DailyEquitySnapshot(Base):
    """Per-variant per-day equity snapshot for analytics (booked/peak/drawdown)."""

    __tablename__ = "option_equity_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("option_variants.id"), index=True)
    session_date: Mapped[str] = mapped_column(String(10), index=True)
    booked_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    trades: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AppConfig(Base):
    """Key-value store for runtime, non-secret settings editable from the Settings
    page (e.g. the calendar overlay and expiry weekdays). Secrets stay in .env."""

    __tablename__ = "app_config"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Notification(Base):
    """An alert (login, order, risk, EOD, system). Mirrors what is/would be sent
    to Telegram; always recorded so the app shows the feed even without Telegram.
    """

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(20), index=True)  # login|order|risk|eod|system
    level: Mapped[str] = mapped_column(String(10), default="info")  # info|success|warn|error
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    delivered: Mapped[bool] = mapped_column(Boolean, default=False)  # sent to Telegram
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class AuditLog(Base):
    """Immutable-ish record of significant actions (orders, risk, auth, broker)."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(30), index=True)  # order|risk|auth|broker
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
