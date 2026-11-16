from __future__ import annotations

from enum import StrEnum
from functools import cache

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Runtime configuration. Every value comes from TT_* environment variables.

    Secrets (DB password, signing keys) are injected by ECS from Secrets Manager
    in deployed environments; never baked into images (TRD §25).
    """

    model_config = SettingsConfigDict(env_prefix="TT_", env_file=".env", extra="ignore")

    env: Environment = Environment.LOCAL
    service_name: str = "risk-api"
    release: str = "dev"

    # The API connects as tt_app: not the table owner, so Row-Level Security applies.
    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://tt_app:tt_app@localhost:5433/terratrix")
    )
    # Migrations run as the schema owner (tt_migrator in AWS; the local superuser here).
    migrator_database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://terratrix:terratrix@localhost:5433/terratrix")
    )
    database_pool_size: int = 10
    redis_url: RedisDsn = Field(default=RedisDsn("redis://localhost:6379/0"))

    # Model version served when the database has no system_config row yet (local dev).
    default_model_version: str = "1.0"

    # Error reporting. Off unless a DSN is set; events are scrubbed before they leave (app.core.sentry).
    sentry_dsn: SecretStr | None = None
    # Flood stack COG (local path, or s3:// / https:// read through GDAL). Unset: flood falls
    # back to the cell average (ARCHITECTURE §8.6).
    flood_stack_path: str | None = None
    log_level: str = "INFO"
    log_json: bool = True

    docs_base_url: str = "https://docs.terratrix.io"
    # Dashboard origin, used in links sent by email (verification, password reset).
    app_base_url: str = "http://localhost:3000"

    # Outgoing email through Amazon SES (required when deployed): a verified sender identity.
    email_from: str | None = None
    ses_configuration_set: str | None = None

    # Identity (ARCHITECTURE §12). The RS256 signing key is a secret: injected from
    # Secrets Manager when deployed; generated per process in local and test runs.
    jwt_private_key: SecretStr | None = None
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
    # KMS key (ARN) that wraps the data keys of exact coordinates. Required when deployed.
    coords_kms_key_id: str | None = None
    coords_master_key: SecretStr = SecretStr("00" * 32)
    live_api_hosts: list[str] = []
    sandbox_api_hosts: list[str] = []

    @property
    def is_deployed(self) -> bool:
        return self.env in {Environment.STAGING, Environment.PRODUCTION}


@cache
def get_settings() -> Settings:
    return Settings()
