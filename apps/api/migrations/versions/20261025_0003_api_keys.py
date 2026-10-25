"""API keys (ARCHITECTURE §12.4, TRD §21.2).

Keys are stored as SHA-256 only. RLS (forced) lets a transaction see a key row when
it acts for the key's organization (`app.org_id`, key management) or when it
presents that exact key (`app.api_key_hash`, request authentication), so a
request can never read a key it does not hold.

Live keys need a signed DPA (CR-2): enforced here by a trigger as well as in the
service, so no code path can skip it.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-25
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE tenant.api_keys (
            id           TEXT PRIMARY KEY,
            org_id       TEXT NOT NULL REFERENCES tenant.organizations(id) ON DELETE CASCADE,
            label        TEXT NOT NULL CHECK (length(label) BETWEEN 1 AND 60),
            environment  TEXT NOT NULL CHECK (environment IN ('live','test')),
            prefix       TEXT NOT NULL,
            key_hash     BYTEA NOT NULL UNIQUE,
            scopes       TEXT[] NOT NULL,
            last_used_at TIMESTAMPTZ,
            revoked_at   TIMESTAMPTZ,
            created_by   TEXT REFERENCES tenant.users(id) ON DELETE SET NULL,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("CREATE INDEX api_keys_org_idx ON tenant.api_keys (org_id, created_at DESC)")
    op.execute("ALTER TABLE tenant.api_keys ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenant.api_keys FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY api_keys_access ON tenant.api_keys
            USING (org_id = current_setting('app.org_id', true)
                   OR encode(key_hash, 'hex') = current_setting('app.api_key_hash', true))
            WITH CHECK (org_id = current_setting('app.org_id', true))""")
    op.execute("""
        CREATE FUNCTION tenant.api_keys_require_dpa() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.environment = 'live' AND NOT EXISTS (
                SELECT 1 FROM tenant.organizations
                WHERE id = NEW.org_id AND dpa_signed_at IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'live API keys require a signed DPA'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END $$""")
    op.execute("""
        CREATE TRIGGER api_keys_require_dpa BEFORE INSERT ON tenant.api_keys
            FOR EACH ROW EXECUTE FUNCTION tenant.api_keys_require_dpa()""")
    # Keys are revoked, never deleted (the usage ledger refers to them).
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
        "GRANT SELECT, INSERT, UPDATE ON tenant.api_keys TO tt_app; "
        "END IF; END $$;"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tenant.api_keys")
    op.execute("DROP FUNCTION IF EXISTS tenant.api_keys_require_dpa()")
