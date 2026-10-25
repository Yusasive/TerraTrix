from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from urllib.parse import unquote

import pytest
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from pydantic import PostgresDsn, RedisDsn
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Environment, Settings
from app.main import create_app
from app.modules.identity.email import MemoryEmailSender

API_DIR = Path(__file__).resolve().parents[1]
# Local docker compose publishes Postgres on 5433; CI overrides with TT_TEST_PG.
PG = os.environ.get("TT_TEST_PG", "localhost:5433")
TEST_DB = f"{PG}/terratrix_test"
APP_URL = f"postgresql+asyncpg://tt_app:tt_app@{TEST_DB}"
MIGRATOR_URL = f"postgresql+asyncpg://terratrix:terratrix@{TEST_DB}"
REDIS_URL = os.environ.get("TT_TEST_REDIS", "redis://localhost:6379/15")
TENANT_TABLES = (
    "tenant.api_keys, tenant.email_tokens, tenant.refresh_tokens, tenant.memberships, "
    "tenant.users, tenant.organizations"
)


@pytest.fixture
def settings() -> Settings:
    return Settings(env=Environment.TEST, log_json=True)


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# --- database-backed tests ------------------------------------------------------------


async def _reachable() -> bool:
    engine = create_async_engine(MIGRATOR_URL)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except OSError:
        return False
    except Exception:
        return False
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def migrated_db() -> None:
    if not asyncio.run(_reachable()):
        if os.environ.get("CI"):
            pytest.fail(f"test database {TEST_DB} is not reachable")
        pytest.skip(f"test database {TEST_DB} is not reachable (run docker compose up)")
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", MIGRATOR_URL)
    command.upgrade(cfg, "head")


@pytest.fixture
def db_settings(migrated_db: None) -> Settings:
    return Settings(
        env=Environment.TEST,
        log_json=True,
        database_url=PostgresDsn(APP_URL),
        migrator_database_url=PostgresDsn(MIGRATOR_URL),
        redis_url=RedisDsn(REDIS_URL),
        breached_password_check=False,
        app_base_url="https://app.test",
    )


@pytest.fixture
async def clean_db(db_settings: Settings) -> None:
    engine = create_async_engine(MIGRATOR_URL)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {TENANT_TABLES} CASCADE"))
    await engine.dispose()
    redis = Redis.from_url(REDIS_URL)
    await redis.flushdb()
    await redis.aclose()


@pytest.fixture
def app_db_url(migrated_db: None) -> str:
    """Connection URL for the app role (tt_app), to check RLS directly."""
    return APP_URL


@pytest.fixture
def outbox() -> MemoryEmailSender:
    return MemoryEmailSender()


@pytest.fixture
async def api(
    db_settings: Settings, clean_db: None, outbox: MemoryEmailSender
) -> AsyncIterator[AsyncClient]:
    app = create_app(db_settings, email_sender=outbox)
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
async def owner(api: AsyncClient, outbox: MemoryEmailSender) -> dict[str, str]:
    """A verified, signed-in organization owner: access token, org and user ids."""
    password = "a long enough passphrase"
    body = {
        "email": "owner@first.example",
        "password": password,
        "name": "Owner One",
        "organization_name": "First MFB",
        "organization_type": "mfb",
    }
    assert (await api.post("/api/v1/auth/signup", json=body)).status_code == 202
    token = unquote(re.search(r"\?token=(\S+)", outbox.sent[-1].body).group(1))  # type: ignore[union-attr]
    assert (await api.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 204
    session = (
        await api.post("/api/v1/auth/login", json={"email": body["email"], "password": password})
    ).json()
    return {
        "access_token": session["access_token"],
        "org_id": session["organization"]["organization_id"],
        "user_id": session["user"]["id"],
    }


MigratorSql = Callable[..., Awaitable[None]]


@pytest.fixture
def migrator_sql(migrated_db: None) -> MigratorSql:
    """Run SQL as the schema owner, for test setup the API has no endpoint for yet."""

    async def run(sql: str, **params: object) -> None:
        engine = create_async_engine(MIGRATOR_URL)
        async with engine.begin() as conn:
            await conn.execute(text(sql), params)
        await engine.dispose()

    return run
