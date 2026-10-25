"""Reference data published by the pipeline (ARCHITECTURE §7.3, §8.4, §8.9, §11.2).

- model_versions, data_versions, system_config: which versions the API serves.
- admin_boundaries, grid_cells: H3 res-7 cell index with state, LGA, AEZ, pixels.
- percentile_tables: 101-point quantiles per indicator, crop, bucket, window.
- cell_scores: list-partitioned by data_version, so a publish is an ATTACH and
  old versions stay queryable for reproducibility.

heat_score and flood_cell_score are nullable while those hazards are being
built (M1-A1, M1-A3); a data version's lineage lists the hazards it contains.
tt_app reads ref.*; only the publish task writes.

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-25
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "ref.model_versions",
    "ref.data_versions",
    "ref.system_config",
    "ref.admin_boundaries",
    "ref.grid_cells",
    "ref.percentile_tables",
    "ref.cell_scores",
)


def upgrade() -> None:
    op.execute("""
        CREATE TABLE ref.model_versions (
            version    TEXT PRIMARY KEY,
            config     JSONB NOT NULL,
            calendars  JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("""
        CREATE TABLE ref.data_versions (
            version       TEXT PRIMARY KEY,
            model_version TEXT NOT NULL REFERENCES ref.model_versions(version),
            lineage       JSONB NOT NULL,
            qa_report     JSONB NOT NULL DEFAULT '{}',
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            published_at  TIMESTAMPTZ
        )""")
    op.execute("""
        CREATE TABLE ref.system_config (
            id                   BOOLEAN PRIMARY KEY DEFAULT true CHECK (id),
            active_model_version TEXT NOT NULL REFERENCES ref.model_versions(version),
            active_data_version  TEXT NOT NULL REFERENCES ref.data_versions(version),
            updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("""
        CREATE TABLE ref.admin_boundaries (
            id     SERIAL PRIMARY KEY,
            level  TEXT NOT NULL CHECK (level IN ('country','state','lga')),
            name   TEXT NOT NULL,
            state  TEXT,
            geom   GEOGRAPHY(MULTIPOLYGON, 4326) NOT NULL,
            source TEXT NOT NULL
        )""")
    op.execute("CREATE INDEX admin_boundaries_geom_idx ON ref.admin_boundaries USING GIST (geom)")
    op.execute("""
        CREATE TABLE ref.grid_cells (
            cell_id           TEXT PRIMARY KEY,
            centroid          GEOGRAPHY(POINT, 4326) NOT NULL,
            boundary          GEOGRAPHY(POLYGON, 4326) NOT NULL,
            state             TEXT NOT NULL,
            lga               TEXT NOT NULL,
            aez               TEXT NOT NULL,
            cropland_fraction REAL,
            chirps_px         INTEGER NOT NULL,
            era5_px           INTEGER NOT NULL,
            is_border         BOOLEAN NOT NULL,
            is_lga_split      BOOLEAN NOT NULL,
            flood_stack_valid BOOLEAN NOT NULL DEFAULT false
        )""")
    op.execute("CREATE INDEX grid_cells_boundary_idx ON ref.grid_cells USING GIST (boundary)")
    op.execute("""
        CREATE TABLE ref.percentile_tables (
            data_version    TEXT NOT NULL REFERENCES ref.data_versions(version),
            indicator       TEXT NOT NULL,
            crop_type       TEXT NOT NULL DEFAULT '',
            planting_bucket TEXT NOT NULL DEFAULT '',
            hist_window     SMALLINT NOT NULL DEFAULT 0,
            quantiles       REAL[] NOT NULL CHECK (array_length(quantiles, 1) = 101),
            PRIMARY KEY (data_version, indicator, crop_type, planting_bucket, hist_window)
        )""")
    op.execute("""
        CREATE TABLE ref.cell_scores (
            data_version     TEXT NOT NULL,
            cell_id          TEXT NOT NULL REFERENCES ref.grid_cells(cell_id),
            crop_type        TEXT NOT NULL,
            planting_bucket  TEXT NOT NULL,
            hist_window      SMALLINT NOT NULL CHECK (hist_window IN (10, 20, 30)),
            model_version    TEXT NOT NULL,
            drought_score    SMALLINT NOT NULL CHECK (drought_score BETWEEN 0 AND 100),
            heat_score       SMALLINT CHECK (heat_score BETWEEN 0 AND 100),
            flood_cell_score SMALLINT CHECK (flood_cell_score BETWEEN 0 AND 100),
            indicators       JSONB NOT NULL,
            confidence_parts JSONB NOT NULL,
            PRIMARY KEY (data_version, cell_id, crop_type, planting_bucket, hist_window)
        ) PARTITION BY LIST (data_version)""")

    for table in TABLES:
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
            f"GRANT SELECT ON {table} TO tt_app; "
            "END IF; "
            "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_publisher') THEN "
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO tt_publisher; "
            "END IF; END $$;"
        )
    # New cell_scores partitions inherit no grants: give tt_app read on future tables too.
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
        "ALTER DEFAULT PRIVILEGES IN SCHEMA ref GRANT SELECT ON TABLES TO tt_app; "
        "END IF; END $$;"
    )


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tt_app') THEN "
        "ALTER DEFAULT PRIVILEGES IN SCHEMA ref REVOKE SELECT ON TABLES FROM tt_app; "
        "END IF; END $$;"
    )
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
