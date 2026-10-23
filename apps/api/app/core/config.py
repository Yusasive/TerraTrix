from __future__ import annotations

from enum import StrEnum
from functools import cache

from pydantic import Field, PostgresDsn, RedisDsn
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

    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://terratrix:terratrix@localhost:5432/terratrix")
    )
    database_pool_size: int = 10
    redis_url: RedisDsn = Field(default=RedisDsn("redis://localhost:6379/0"))

    # Model version served when the database has no system_config row yet (local dev).
    default_model_version: str = "1.0"

    log_level: str = "INFO"
    log_json: bool = True

    docs_base_url: str = "https://docs.terratrix.io"

    @property
    def is_deployed(self) -> bool:
        return self.env in {Environment.STAGING, Environment.PRODUCTION}


@cache
def get_settings() -> Settings:
    return Settings()
