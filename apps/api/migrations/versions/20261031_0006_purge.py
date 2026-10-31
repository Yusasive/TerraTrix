"""Coordinate purge: maintenance access to expired report_requests, and its audit log.

- Two extra policies on reports.report_requests let a transaction that sets
  app.maintenance = 'purge' see and delete rows whose purge_after has passed, across
  tenants. Nothing else becomes visible: unexpired rows stay tenant-isolated.
- audit.purge_log is append-only (tt_app has INSERT and SELECT, no UPDATE or DELETE).
  It holds counts only, never coordinates or tenant data.

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-31
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXPIRED = "purge_after < now() AND current_setting('app.maintenance', true) = 'purge'"


def upgrade() -> None:
    op.execute(
        f"CREATE POLICY purge_expired_select ON reports.report_requests FOR SELECT USING ({EXPIRED})"
    )
    op.execute(
        f"CREATE POLICY purge_expired_delete ON reports.report_requests FOR DELETE USING ({EXPIRED})"
    )
    op.execute("""
        CREATE TABLE audit.purge_log (
            id           BIGSERIAL PRIMARY KEY,
            ran_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            task         TEXT NOT NULL,
            rows_deleted INTEGER NOT NULL CHECK (rows_deleted >= 0),
            batches      INTEGER NOT NULL CHECK (batches >= 0),
            oldest_purge_after TIMESTAMPTZ
        )""")
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
        "GRANT SELECT, INSERT ON audit.purge_log TO tt_app; "
        "GRANT USAGE ON SEQUENCE audit.purge_log_id_seq TO tt_app; "
        "END IF; END $$;"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS audit.purge_log")
    op.execute("DROP POLICY IF EXISTS purge_expired_delete ON reports.report_requests")
    op.execute("DROP POLICY IF EXISTS purge_expired_select ON reports.report_requests")
