import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

_PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,128}$")


# ---- Auth ----
class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not _PASSWORD_RE.match(v):
            raise ValueError(
                "Password must be at least 8 characters and include both a letter "
                "and a number."
            )
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: EmailStr
    role: str = "admin"
    org_id: int | None = None
    created_at: datetime


# ---- Organization / members ----
class OrgOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    created_at: datetime


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: EmailStr
    role: str
    created_at: datetime


class MemberCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="trader")


class RoleUpdate(BaseModel):
    role: str


class OrgRename(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---- Strategy ----
class StrategyBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    symbol: str = Field(min_length=1, max_length=40)
    strategy_type: str = Field(default="sma_crossover")
    params: dict = Field(default_factory=dict)
    quantity: int = Field(default=1, ge=1)
    capital: float = Field(default=100000.0, gt=0)
    stop_loss_pct: float = Field(default=2.0, ge=0, le=100)
    take_profit_pct: float = Field(default=4.0, ge=0, le=1000)
    status: str = Field(default="paper")
    notes: str = ""


class StrategyCreate(StrategyBase):
    pass


class StrategyUpdate(StrategyBase):
    pass


class StrategyOut(StrategyBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


# ---- Dashboard ----
class TradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    symbol: str
    side: str
    quantity: int
    entry_price: float
    exit_price: float | None
    pnl: float
    status: str
    opened_at: datetime
    closed_at: datetime | None


class DashboardSummary(BaseModel):
    total_pnl: float
    realized_pnl: float
    unrealized_pnl: float
    open_positions: int
    closed_trades: int
    win_rate: float
    active_strategies: int
    equity_curve: list[dict]
    recent_trades: list[TradeOut]


# ---- Backtest ----
class BacktestRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    strategy_type: str = "sma_crossover"
    params: dict = Field(default_factory=dict)
    quantity: int = Field(default=1, ge=1)
    capital: float = Field(default=100000.0, gt=0)
    stop_loss_pct: float = Field(default=2.0, ge=0, le=100)
    take_profit_pct: float = Field(default=4.0, ge=0, le=1000)
    commission_pct: float = Field(default=0.03, ge=0, le=5)
    slippage_pct: float = Field(default=0.05, ge=0, le=5)
    days: int = Field(default=365, ge=30, le=2000)


class BacktestTrade(BaseModel):
    entry_index: int
    exit_index: int
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    side: str
    pnl: float
    reason: str


class BacktestResult(BaseModel):
    symbol: str
    resolved_symbol: str
    data_source: str
    strategy_type: str
    params: dict
    starting_capital: float
    ending_capital: float
    total_return_pct: float
    buy_hold_return_pct: float
    total_trades: int
    wins: int
    losses: int
    win_rate: float
    max_drawdown_pct: float
    sharpe_ratio: float
    profit_factor: float
    trades: list[BacktestTrade]
    equity_curve: list[float]
    price_series: list[float]
    dates: list[str]
    ohlc: list[dict]


# ---- Optimize ("train") ----
class OptimizeRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    strategy_type: str
    quantity: int = Field(default=1, ge=1)
    capital: float = Field(default=100000.0, gt=0)
    stop_loss_pct: float = Field(default=2.0, ge=0, le=100)
    take_profit_pct: float = Field(default=4.0, ge=0, le=1000)
    commission_pct: float = Field(default=0.03, ge=0, le=5)
    slippage_pct: float = Field(default=0.05, ge=0, le=5)
    days: int = Field(default=730, ge=60, le=2000)
    metric: str = Field(default="sharpe")  # total_return | sharpe | profit_factor
    use_split: bool = True
    train_fraction: float = Field(default=0.7, ge=0.3, le=0.9)
    top_n: int = Field(default=10, ge=1, le=50)


class OptimizeTrial(BaseModel):
    params: dict
    train_return_pct: float
    train_sharpe: float
    train_trades: int
    train_win_rate: float
    train_max_drawdown_pct: float
    score: float
    test_return_pct: float | None = None
    test_sharpe: float | None = None
    test_win_rate: float | None = None


class OptimizeResult(BaseModel):
    symbol: str
    resolved_symbol: str
    data_source: str
    strategy_type: str
    metric: str
    use_split: bool
    combinations_tested: int
    trials: list[OptimizeTrial]
    best_params: dict


# ---- Market / Broker ----
class QuoteOut(BaseModel):
    symbol: str
    resolved: str
    source: str
    price: float
    as_of: str


class PaperOrderRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    side: str = Field(pattern="^(BUY|SELL|buy|sell)$")
    quantity: int = Field(ge=1)
    strategy_id: int | None = None


# ---- Broker accounts ----
class BrokerAccountCreate(BaseModel):
    provider: str = Field(min_length=1, max_length=30)
    label: str = Field(default="", max_length=80)
    config: dict = Field(default_factory=dict)
    secrets: dict = Field(default_factory=dict)
    live_enabled: bool = False


class BrokerAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    provider: str
    label: str
    config: dict
    is_active: bool
    live_enabled: bool
    status: str
    last_connected_at: datetime | None
    created_at: datetime


# ---- Orders ----
class OrderCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    side: str = Field(pattern="^(BUY|SELL|buy|sell)$")
    quantity: int = Field(ge=1)
    order_type: str = Field(default="MARKET", pattern="^(MARKET|LIMIT|market|limit)$")
    product: str = Field(default="MIS", max_length=10)
    limit_price: float | None = Field(default=None, ge=0)
    strategy_id: int | None = None


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    provider: str
    broker_order_id: str | None
    client_order_id: str
    symbol: str
    side: str
    quantity: int
    order_type: str
    product: str
    limit_price: float | None
    status: str
    filled_quantity: int
    average_price: float | None
    status_message: str
    strategy_id: int | None
    created_at: datetime
    updated_at: datetime


# ---- Risk ----
class RiskSettingsSchema(BaseModel):
    kill_switch: bool = False
    max_open_positions: int = Field(default=20, ge=1, le=1000)
    max_order_value: float = Field(default=1_000_000.0, gt=0)
    max_daily_loss: float = Field(default=100_000.0, gt=0)
    max_symbol_exposure: float = Field(default=2_000_000.0, gt=0)


# ---- Audit ----
class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category: str
    action: str
    detail: dict
    created_at: datetime


# ---- Options ----
class OptionVariantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    strategy_key: str
    index: str = Field(pattern="^(NIFTY|SENSEX|nifty|sensex)$")
    family: str = "index_options"
    params: dict = Field(default_factory=dict)
    lots: int = Field(default=1, ge=1, le=100)
    mode: str = Field(default="paper", pattern="^(paper|live)$")
    run_weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])


class OptionVariantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    strategy_key: str
    index: str
    family: str
    params: dict
    lots: int
    mode: str
    status: str
    run_weekdays: list[int]
    created_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category: str
    level: str
    title: str
    body: str
    delivered: bool
    simulated: bool
    created_at: datetime


class VariantBacktestRequest(BaseModel):
    start: str   # ISO date
    end: str     # ISO date


class OptionTradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    session_date: str
    index: str
    option_type: str
    strike: int
    expiry: str
    entry_time: str
    exit_time: str | None
    entry_premium: float
    exit_premium: float | None
    quantity: int
    index_at_entry: float
    index_at_exit: float | None
    premium_peak: float
    premium_low: float
    gross_pnl: float
    charges: float
    net_pnl: float
    exit_reason: str
    status: str


class ChargePreviewRequest(BaseModel):
    index: str
    entry_premium: float = Field(gt=0)
    exit_premium: float = Field(ge=0)
    quantity: int = Field(ge=1)
