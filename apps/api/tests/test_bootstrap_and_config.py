"""Database bootstrap for single-user managed Postgres, and Render-style settings."""

from __future__ import annotations

import uuid

import asyncpg
import pytest
from pydantic import SecretStr
from tests.conftest import MIGRATOR_URL

from app.bootstrap import ensure_roles
from app.core.config import Settings


def test_render_connection_strings_get_the_asyncpg_driver() -> None:
    for plain in ("postgresql://u:p@host/db", "postgres://u:p@host/db"):
        s = Settings(database_url=plain, migrator_database_url=plain)
        assert str(s.database_url).startswith("postgresql+asyncpg://u:p@host")
        assert str(s.migrator_database_url).startswith("postgresql+asyncpg://")
    already = Settings(database_url="postgresql+asyncpg://u:p@host/db")
    assert str(already.database_url) == "postgresql+asyncpg://u:p@host/db"


def test_the_app_url_is_built_from_parts_and_quotes_the_password() -> None:
    s = Settings(
        db_host="dpg-abc123-a",
        db_port=5432,
        db_name="terratrix_x1",
        db_app_password=SecretStr("p@ss/w:rd+&?#"),
    )
    url = str(s.database_url)
    assert url.startswith("postgresql+asyncpg://tt_app:")
    assert url.endswith("@dpg-abc123-a:5432/terratrix_x1")
    assert "p%40ss%2Fw%3Ard%2B%26%3F%23" in url  # nothing in the password can break the URL


def test_without_parts_the_explicit_url_wins() -> None:
    s = Settings(database_url="postgresql://x:y@h/d")
    assert str(s.database_url).startswith("postgresql+asyncpg://x:y@h")


@pytest.fixture
async def owner(migrated_db: None) -> asyncpg.Connection:
    conn = await asyncpg.connect(MIGRATOR_URL.replace("postgresql+asyncpg://", "postgresql://"))
    yield conn  # type: ignore[misc]
    await conn.close()


async def test_roles_are_created_can_log_in_and_are_reset_on_every_run(
    owner: asyncpg.Connection,
) -> None:
    role = f"tt_test_{uuid.uuid4().hex[:8]}"
    try:
        await ensure_roles(owner, {role: "first-password-1234"})
        host = MIGRATOR_URL.split("@")[1]
        first = await asyncpg.connect(f"postgresql://{role}:first-password-1234@{host}")
        assert await first.fetchval("SELECT current_user") == role
        assert not await first.fetchval(
            "SELECT rolsuper FROM pg_roles WHERE rolname = current_user"
        )
        await first.close()

        await ensure_roles(owner, {role: "second-password-5678"})  # idempotent, rotates
        with pytest.raises(asyncpg.InvalidPasswordError):
            await asyncpg.connect(f"postgresql://{role}:first-password-1234@{host}")
        second = await asyncpg.connect(f"postgresql://{role}:second-password-5678@{host}")
        await second.close()
    finally:
        await owner.execute(f'REASSIGN OWNED BY "{role}" TO CURRENT_USER')
        await owner.execute(f'DROP OWNED BY "{role}"')
        await owner.execute(f'DROP ROLE IF EXISTS "{role}"')


async def test_a_password_with_quotes_is_stored_literally_not_executed(
    owner: asyncpg.Connection,
) -> None:
    role = f"tt_test_{uuid.uuid4().hex[:8]}"
    password = "o'brien\"; DROP TABLE x; --"
    try:
        await ensure_roles(owner, {role: password})
        host = MIGRATOR_URL.split("@")[1]
        from urllib.parse import quote

        conn = await asyncpg.connect(f"postgresql://{role}:{quote(password, safe='')}@{host}")
        await conn.close()
    finally:
        await owner.execute(f'DROP OWNED BY "{role}"')
        await owner.execute(f'DROP ROLE IF EXISTS "{role}"')


async def test_short_passwords_are_refused(owner: asyncpg.Connection) -> None:
    with pytest.raises(ValueError, match="at least 16"):
        await ensure_roles(owner, {"tt_test_short": "short"})
