"""Baseline: extensions and schemas (ARCHITECTURE §11.1).

Tables are added by later migrations, each alongside the module that owns them.
Database roles are created by infrastructure (Terraform / local init script),
not by migrations; grants here are applied only to roles that exist.

Revision ID: 0001
Revises:
Create Date: 2026-11-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMAS = ("tenant", "reports", "billing", "audit", "ref", "backtest")

# Which application roles may use which schemas. Table-level grants follow per table.
SCHEMA_USAGE = {
    "tt_app": ("tenant", "reports", "billing", "audit", "ref"),
    "tt_publisher": ("ref",),
    "tt_backtest": ("ref", "backtest"),
}


def upgrade() -> None:
    for ext in ("postgis", "pgcrypto", "citext"):
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")
    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    for role, schemas in SCHEMA_USAGE.items():
        grants = "; ".join(f"GRANT USAGE ON SCHEMA {s} TO {role}" for s in schemas)
        # Identifiers are module constants above, never external input.
        sql = (
            "DO $$ BEGIN "
            f"IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN {grants}; "
            "END IF; END $$;"
        )
        op.execute(sql)


def downgrade() -> None:
    for schema in reversed(SCHEMAS):
        op.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
