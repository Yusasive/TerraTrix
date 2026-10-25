"""Risk reports, encrypted request coordinates, usage ledger (TRD §21.2, ARCHITECTURE §11.2).

- reports.risk_reports: immutable (tt_app has no UPDATE); the payload never holds
  exact coordinates. composite_score, risk_level and confidence are nullable while
  a data version lacks a hazard (flood, heat): the API then returns no composite.
- reports.report_requests: AES-256-GCM coordinates with the wrapped data key,
  deleted after the organization's retention period (purge_after).
- billing.usage_events: append-only (INSERT/SELECT only), written in the same
  transaction as the report (ADR-012); idempotency_ref prevents double billing.
All three have forced RLS on org_id.

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-25
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORG = "current_setting('app.org_id', true)"
GRANTS = {
    "reports.risk_reports": "SELECT, INSERT",
    "reports.report_requests": "SELECT, INSERT, DELETE",
    "billing.usage_events": "SELECT, INSERT",
}


def upgrade() -> None:
    op.execute("""
        CREATE TABLE reports.risk_reports (
            id               TEXT PRIMARY KEY,
            org_id           TEXT NOT NULL REFERENCES tenant.organizations(id),
            livemode         BOOLEAN NOT NULL,
            created_by_key   TEXT REFERENCES tenant.api_keys(id),
            created_by_user  TEXT REFERENCES tenant.users(id),
            client_reference TEXT CHECK (length(client_reference) <= 64),
            cell_id          TEXT NOT NULL REFERENCES ref.grid_cells(cell_id),
            state            TEXT NOT NULL,
            lga              TEXT NOT NULL,
            crop_type        TEXT NOT NULL,
            season_start     DATE NOT NULL,
            planting_bucket  TEXT NOT NULL,
            agri_year        SMALLINT NOT NULL,
            hist_window      SMALLINT NOT NULL,
            composite_score  SMALLINT CHECK (composite_score BETWEEN 0 AND 100),
            risk_level       TEXT CHECK (risk_level IN ('LOW','MODERATE','HIGH','EXTREME')),
            confidence       REAL,
            model_version    TEXT NOT NULL,
            data_version     TEXT NOT NULL,
            policy_version   TEXT,
            is_repeat_cell   BOOLEAN NOT NULL DEFAULT false,
            idempotency_key  TEXT,
            request_hash     BYTEA,
            payload          JSONB NOT NULL,
            deleted_at       TIMESTAMPTZ,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute(
        "CREATE INDEX risk_reports_org_created_idx ON reports.risk_reports (org_id, created_at DESC, id DESC)"
    )
    op.execute(
        "CREATE INDEX risk_reports_repeat_idx ON reports.risk_reports "
        "(org_id, cell_id, crop_type, agri_year, planting_bucket) WHERE livemode"
    )
    op.execute(
        "CREATE UNIQUE INDEX risk_reports_idempotency_idx ON reports.risk_reports (org_id, idempotency_key) "
        "WHERE idempotency_key IS NOT NULL"
    )
    op.execute("""
        CREATE TABLE reports.report_requests (
            report_id   TEXT PRIMARY KEY REFERENCES reports.risk_reports(id) ON DELETE CASCADE,
            org_id      TEXT NOT NULL REFERENCES tenant.organizations(id),
            coords_enc  BYTEA NOT NULL,
            dek_enc     BYTEA NOT NULL,
            key_ref     TEXT NOT NULL,
            purge_after TIMESTAMPTZ NOT NULL
        )""")
    op.execute("CREATE INDEX report_requests_purge_idx ON reports.report_requests (purge_after)")
    op.execute("""
        CREATE TABLE billing.usage_events (
            id              BIGSERIAL PRIMARY KEY,
            org_id          TEXT NOT NULL REFERENCES tenant.organizations(id),
            report_id       TEXT REFERENCES reports.risk_reports(id),
            api_key_id      TEXT REFERENCES tenant.api_keys(id),
            event_type      TEXT NOT NULL CHECK (event_type IN
                              ('report_standard','report_repeat_cell','report_sandbox')),
            unit_price_kobo INTEGER NOT NULL CHECK (unit_price_kobo >= 0),
            idempotency_ref TEXT UNIQUE,
            occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("CREATE INDEX usage_events_org_idx ON billing.usage_events (org_id, occurred_at)")

    for table in GRANTS:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
        )
    for table, privileges in GRANTS.items():
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
            f"GRANT {privileges} ON {table} TO tt_app; "
            "END IF; END $$;"
        )
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
        "GRANT USAGE ON SEQUENCE billing.usage_events_id_seq TO tt_app; "
        "END IF; END $$;"
    )


def downgrade() -> None:
    for table in ("billing.usage_events", "reports.report_requests", "reports.risk_reports"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
