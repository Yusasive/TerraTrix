"""Identity and tenancy: organizations, users, memberships, refresh and email tokens.

ARCHITECTURE §11.1 and §12; TRD §21.2.

Row-Level Security on organizations and memberships uses two transaction-local
settings: `app.org_id` (acting for one organization) and `app.user_id` (the
signed-in user, to list the organizations they belong to). With neither set,
nothing is visible. users, refresh_tokens and email_tokens are global identity
tables used only by the auth service, so they have no org_id and no RLS.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-25
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORG = "current_setting('app.org_id', true)"
USER = "current_setting('app.user_id', true)"

# tt_app privileges per table. No DELETE except memberships (removing a member).
GRANTS = {
    "tenant.organizations": "SELECT, INSERT, UPDATE",
    "tenant.users": "SELECT, INSERT, UPDATE",
    "tenant.memberships": "SELECT, INSERT, UPDATE, DELETE",
    "tenant.refresh_tokens": "SELECT, INSERT, UPDATE",
    "tenant.email_tokens": "SELECT, INSERT, UPDATE",
}


def upgrade() -> None:
    op.execute("""
        CREATE TABLE tenant.organizations (
            id                   TEXT PRIMARY KEY,
            name                 TEXT NOT NULL CHECK (length(name) BETWEEN 2 AND 120),
            type                 TEXT NOT NULL CHECK (type IN
                                   ('mfb','commercial_bank','insurer','dfi','aggregator','other')),
            plan                 TEXT NOT NULL DEFAULT 'pilot',
            monthly_quota        INTEGER,
            coord_retention_days INTEGER NOT NULL DEFAULT 90
                                   CHECK (coord_retention_days BETWEEN 0 AND 730),
            dpa_signed_at        TIMESTAMPTZ,
            created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("""
        CREATE TABLE tenant.users (
            id                  TEXT PRIMARY KEY,
            email               CITEXT NOT NULL UNIQUE,
            name                TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
            password_hash       TEXT,
            email_verified_at   TIMESTAMPTZ,
            password_changed_at TIMESTAMPTZ,
            mfa_secret_enc      BYTEA,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("""
        CREATE TABLE tenant.memberships (
            org_id     TEXT NOT NULL REFERENCES tenant.organizations(id) ON DELETE CASCADE,
            user_id    TEXT NOT NULL REFERENCES tenant.users(id) ON DELETE CASCADE,
            role       TEXT NOT NULL CHECK (role IN
                         ('owner','admin','risk_manager','credit_officer','developer','viewer')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (org_id, user_id)
        )""")
    op.execute("CREATE INDEX memberships_user_idx ON tenant.memberships (user_id)")
    op.execute("""
        CREATE TABLE tenant.refresh_tokens (
            id          TEXT PRIMARY KEY,
            family_id   TEXT NOT NULL,
            user_id     TEXT NOT NULL REFERENCES tenant.users(id) ON DELETE CASCADE,
            org_id      TEXT NOT NULL REFERENCES tenant.organizations(id) ON DELETE CASCADE,
            token_hash  BYTEA NOT NULL UNIQUE,
            expires_at  TIMESTAMPTZ NOT NULL,
            used_at     TIMESTAMPTZ,
            revoked_at  TIMESTAMPTZ,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("CREATE INDEX refresh_tokens_family_idx ON tenant.refresh_tokens (family_id)")
    op.execute("CREATE INDEX refresh_tokens_user_idx ON tenant.refresh_tokens (user_id)")
    op.execute("""
        CREATE TABLE tenant.email_tokens (
            token_hash  BYTEA PRIMARY KEY,
            user_id     TEXT NOT NULL REFERENCES tenant.users(id) ON DELETE CASCADE,
            purpose     TEXT NOT NULL CHECK (purpose IN ('verify_email','reset_password')),
            expires_at  TIMESTAMPTZ NOT NULL,
            used_at     TIMESTAMPTZ,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")

    for table in ("tenant.organizations", "tenant.memberships"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY memberships_access ON tenant.memberships
            USING (org_id = {ORG} OR user_id = {USER})
            WITH CHECK (org_id = {ORG})""")
    op.execute(f"""
        CREATE POLICY organizations_access ON tenant.organizations
            USING (id = {ORG} OR EXISTS (
                SELECT 1 FROM tenant.memberships m
                WHERE m.org_id = organizations.id AND m.user_id = {USER}))
            WITH CHECK (id = {ORG})""")

    for table, privileges in GRANTS.items():
        # Identifiers are module constants, never external input.
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
            f"GRANT {privileges} ON {table} TO tt_app; "
            "END IF; END $$;"
        )


def downgrade() -> None:
    # The organizations policy refers to memberships, so policies go before tables.
    op.execute("DROP POLICY IF EXISTS organizations_access ON tenant.organizations")
    op.execute("DROP POLICY IF EXISTS memberships_access ON tenant.memberships")
    for table in (
        "tenant.email_tokens",
        "tenant.refresh_tokens",
        "tenant.memberships",
        "tenant.users",
        "tenant.organizations",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table}")
