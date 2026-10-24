"""Database engine and tenant-scoped transactions (ARCHITECTURE §11.3).

Every tenant table has Row-Level Security keyed on `app.org_id`. The setting is
applied with set_config(..., is_local => true), so it lives only for the current
transaction and a pooled connection can never carry a previous tenant's context.
If it is never set, RLS policies match nothing: the system fails closed.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        str(settings.database_url),
        pool_size=settings.database_pool_size,
        pool_pre_ping=True,
        connect_args={"server_settings": {"application_name": settings.service_name}},
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def scoped_transaction(
    sessions: async_sessionmaker[AsyncSession],
    *,
    org_id: str | None = None,
    user_id: str | None = None,
) -> AsyncIterator[AsyncSession]:
    """Transaction carrying the RLS context: the organization acted for and/or the user.

    `app.user_id` lets a user see the organizations and memberships they belong to
    (e.g. at login, before an organization is chosen). Both settings are
    transaction-local.
    """
    async with sessions() as session, session.begin():
        await session.execute(
            text(
                "SELECT set_config('app.org_id', :org_id, true), "
                "set_config('app.user_id', :user_id, true)"
            ),
            {"org_id": org_id or "", "user_id": user_id or ""},
        )
        yield session


@asynccontextmanager
async def tenant_transaction(
    sessions: async_sessionmaker[AsyncSession], org_id: str
) -> AsyncIterator[AsyncSession]:
    """Open a transaction bound to one organization for RLS."""
    if not org_id:
        raise ValueError("org_id is required for a tenant transaction")
    async with scoped_transaction(sessions, org_id=org_id) as session:
        yield session


@asynccontextmanager
async def system_transaction(
    sessions: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Transaction with no tenant context: only reference (ref.*) data is visible."""
    async with sessions() as session, session.begin():
        yield session
