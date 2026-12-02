from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "AlgoDesk"
    secret_key: str = "dev-secret-change-me"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    algorithm: str = "HS256"

    # Auth hardening.
    max_login_attempts: int = 5
    lockout_minutes: int = 15
    auth_rate_limit_per_minute: int = 20
    database_url: str = "sqlite:///./algodesk.db"
    cors_origins: str = "http://localhost:5173"

    # Brokerage: "paper" (simulated, default) or "live" (requires adapter + creds).
    broker_mode: str = "paper"
    broker_provider: str = "paper"
    # Real-broker credentials are read from the environment only (never hard-coded).
    broker_api_key: str = ""
    broker_api_secret: str = ""

    # Optional dedicated Fernet key for credential encryption (else derived from
    # secret_key). Generate with: Fernet.generate_key().decode()
    fernet_key: str = ""

    # Master safety switch. Live order placement is refused unless this is true,
    # even if a broker account is connected. Default off.
    allow_live_trading: bool = False

    # Strategy scheduler: when on, live/paper strategies are evaluated on an
    # interval and routed through the OMS. Off by default.
    scheduler_enabled: bool = False
    scheduler_interval_seconds: int = 300
    # Intraday square-off time (local), HH:MM; empty disables auto square-off.
    square_off_time: str = "15:15"

    # Options intraday scheduler (08:45 login, 09:17 start, tick, 15:30 square-off).
    options_scheduler_enabled: bool = False
    options_tick_seconds: int = 60
    options_square_off_time: str = "15:15"

    # Telegram alerts. When unset, notifications are recorded only (visible in the
    # app) and clearly marked as simulated.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Dhan daily auto-login time (IST HH:MM).
    dhan_login_time: str = "08:45"

    # Options data source. When true (default) the engine uses real market data
    # (Yahoo Finance index OHLC + India VIX) with a synthetic fallback when the
    # network is unavailable. Set false to force the deterministic synthetic model.
    use_real_data: bool = True

    # AI Analyst (Review + Chat). Offline-first: with no key, Review/Chat use a
    # local rule-based analyst and make NO external calls. Set the key in .env to
    # enable real Claude calls. Per the data policy only summarized aggregates are
    # ever sent — never individual trades or identifiers.
    anthropic_api_key: str = ""
    ai_model: str = "claude-sonnet-5-5"
    ai_send_data: str = "summary"      # summary | trades | none
    ai_max_tokens: int = 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
