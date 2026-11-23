from __future__ import annotations

from enum import StrEnum
from functools import cache
from urllib.parse import quote

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Runtime configuration. Every value comes from TT_* environment variables.

    Secrets (DB password, signing keys, coordinate key ring) are set as secret environment
    variables on the hosting platform (Render); never baked into images (TRD §25).
    """

    model_config = SettingsConfigDict(env_prefix="TT_", env_file=".env", extra="ignore")

    env: Environment = Environment.LOCAL
    service_name: str = "risk-api"
    release: str = "dev"

    # The API connects as tt_app: not the table owner, so Row-Level Security applies.
    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://tt_app:tt_app@localhost:5433/terratrix")
    )
    # Migrations run as the schema owner (Render's database user; the local superuser here).
    migrator_database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://terratrix:terratrix@localhost:5433/terratrix")
    )
    # Alternative to a full `database_url`: a blueprint cannot join strings, so the app can
    # build the tt_app URL from parts (host and name from the database, a generated password).
    db_host: str | None = None
    db_port: int = 5432
    db_name: str = "terratrix"
    db_app_password: SecretStr | None = None
    database_pool_size: int = 10
    redis_url: RedisDsn = Field(default=RedisDsn("redis://localhost:6379/0"))

    # Model version served when the database has no system_config row yet (local dev).
    default_model_version: str = "1.0"

    # Error reporting. Off unless a DSN is set; events are scrubbed before they leave (app.core.sentry).
    sentry_dsn: SecretStr | None = None
    # Flood stack COG on a local or mounted path (a Render disk). Unset: flood falls
    # back to the cell average (ARCHITECTURE §8.6).
    flood_stack_path: str | None = None
    log_level: str = "INFO"
    log_json: bool = True

    docs_base_url: str = "https://docs.terratrix.io"
    # Dashboard origin, used in links sent by email (verification, password reset).
    app_base_url: str = "http://localhost:3000"

    # Outgoing email through an SMTP relay (required when deployed).
    email_from: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None

    # Identity (ARCHITECTURE §12). The RS256 signing key is a secret: injected from
    # Secrets Manager when deployed; generated per process in local and test runs.
    jwt_private_key: SecretStr | None = None
    # Demo stacks only (Render's free plan): sign with a key generated at start-up instead of
    # TT_JWT_PRIVATE_KEY, and ignore an unreadable TT_JWT_PRIVATE_KEY with a warning. Sessions
    # survive a restart through the refresh token; it needs a single worker (TT_WORKERS=1).
    jwt_ephemeral_key: bool = False
    jwt_issuer: str = "https://api.terratrix.io"
    jwt_audience: str = "terratrix-dashboard"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_days: int = 30
    email_verification_ttl_hours: int = 48
    password_reset_ttl_minutes: int = 60
    # Have I Been Pwned k-anonymity check (TRD §25): only a 5-character SHA-1 prefix leaves.
    breached_password_check: bool = True
    login_attempts_per_email: int = 10
    login_attempts_per_ip: int = 50
    login_window_seconds: int = 900

    # ADR-007: live and test keys are only accepted on their own host. Empty lists
    # (local runs) skip the check; deployed environments set both.
    # Local master key for coordinate encryption (hex, 32 bytes). Development and tests
    # only: deployed environments use KMS and refuse to start with this set.
    # Key ring for exact coordinates (required when deployed): `v1:<64 hex>,v2:<64 hex>`, newest last.
    coords_keys: SecretStr | None = None
    coords_master_key: SecretStr = SecretStr("00" * 32)
    live_api_hosts: list[str] = []
    sandbox_api_hosts: list[str] = []

    @field_validator("database_url", "migrator_database_url", mode="before")
    @classmethod
    def _asyncpg_scheme(cls, value: object) -> object:
        """Render hands out `postgresql://` and `postgres://` URLs; SQLAlchemy needs the driver."""
        if isinstance(value, str):
            for plain in ("postgres://", "postgresql://"):
                if value.startswith(plain):
                    return "postgresql+asyncpg://" + value[len(plain) :]
        return value

    @model_validator(mode="after")
    def _assemble_database_url(self) -> Settings:
        if self.db_host and self.db_app_password:
            password = quote(self.db_app_password.get_secret_value(), safe="")
            self.database_url = PostgresDsn(
                f"postgresql+asyncpg://tt_app:{password}@{self.db_host}:{self.db_port}/{self.db_name}"
            )
        return self

    @property
    def is_deployed(self) -> bool:
        return self.env in {Environment.STAGING, Environment.PRODUCTION}


@cache
def get_settings() -> Settings:
    return Settings()
