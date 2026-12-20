"""Application configuration.

Settings are loaded from environment variables (prefixed ``BMA_``) and an
optional ``.env`` file. Secrets must never be committed; ``.env.example`` lists
every key with safe placeholder values.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    development = "development"
    test = "test"
    staging = "staging"
    production = "production"


class DataMode(StrEnum):
    """Global data-provenance mode.

    DEMO    -> deterministic fixtures, always labelled, never "live".
    DELAYED -> legally permitted delayed/end-of-day feed.
    LIVE    -> licensed real-time feed (requires vendor credentials).
    """

    DEMO = "DEMO"
    DELAYED = "DELAYED"
    LIVE = "LIVE"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Product
    product_name: str = "ArthaLens"
    environment: Environment = Environment.development
    api_prefix: str = "/api"

    # Data mode
    data_mode: DataMode = DataMode.DELAYED
    report_timezone: str = "Asia/Kolkata"

    # Security
    jwt_secret: str = "dev-only-change-me-please-0123456789abcdef0123456789abcdef"
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_minutes: int = 15
    jwt_refresh_ttl_days: int = 14
    cookie_secure: bool = False
    cookie_domain: str = ""
    field_encryption_key: str = ""

    # CORS
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Database / cache
    database_url: str = "sqlite:///./bma_dev.sqlite3"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # Observability
    log_level: str = "INFO"
    log_json: bool = True
    sentry_dsn: str = ""
    otel_exporter_otlp_endpoint: str = ""
    prometheus_enabled: bool = True

    # Rate limiting
    rate_limit_per_minute: int = 120

    # LIVE provider credentials (blank in DEMO)
    nse_api_base: str = ""
    nse_api_key: str = ""
    bse_api_base: str = ""
    bse_api_key: str = ""
    broker_name: str = ""
    broker_api_key: str = ""
    broker_api_secret: str = ""
    broker_access_token: str = ""
    broker_ws_url: str = "wss://api.upstox.com/v3/feed/market-data-feed"
    broker_instrument_key: str = ""
    # Path to local JSON mapping symbols to broker instrument keys.
    news_api_base: str = ""
    news_api_key: str = ""
    bullion_api_base: str = ""
    bullion_api_key: str = ""
    open_market_enabled: bool = True
    open_market_cache_minutes: int = 5
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "arthalens-market"
    # NIFTY50 or ALL. Broker mode uses the local symbol-to-instrument JSON map.
    report_universe: str = "NIFTY50"
    report_symbols: str = ""
    historical_years: int = 25
    rank_mlflow: bool = False
    rank_trials: int = 0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == Environment.production

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def live_market_configured(self) -> bool:
        """True only when LIVE mode is requested AND credentials are present."""
        if self.data_mode != DataMode.LIVE or self.broker_name.lower() != "upstox":
            return False
        from pathlib import Path
        from app.providers.upstox_auth import credential, DEFAULT_MASTER

        return bool(credential()[0]) and Path(self.broker_instrument_key or DEFAULT_MASTER).is_file()

    @property
    def effective_data_mode(self) -> DataMode:
        """Return the actual provider mode, never a configured-but-unavailable LIVE mode."""
        if self.data_mode == DataMode.LIVE and not self.live_market_configured:
            return DataMode.DELAYED
        return self.data_mode


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
