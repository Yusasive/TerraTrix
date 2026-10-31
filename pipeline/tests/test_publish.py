"""Publish stage: percentile tables, drought fan-out, QA gates, and a real Postgres load."""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from pathlib import Path

import asyncpg
import h3
import numpy as np
import pandas as pd
import pytest
import shapely
import xarray as xr

from terratrix_pipeline import publish
from terratrix_pipeline.ingest.boundaries import Area, Boundaries
from terratrix_scoring import Crop, PlantingBucket, load_config

CFG = load_config("1.0")
LAT, LON = np.array([12.0, 7.0]), np.array([8.0, 8.05])


def _rainfall() -> xr.Dataset:
    """2 x 2 pixels: north dry, south wet; the south-east pixel has no data (sea)."""
    dry = {
        "DRT_FREQ": 0.6,
        "DRY_SPELLS": 2.0,
        "CDD_MAX": 25.0,
        "ONSET_SD": 18.0,
        "RAIN_SEASON": 350.0,
        "RAIN_TREND": -3.0,
        "RX5DAY": 80.0,
        "RAIN_TREND_P": 0.05,
        "ONSET_FOUND_SHARE": 0.8,
    }
    wet = {
        "DRT_FREQ": 0.0,
        "DRY_SPELLS": 0.1,
        "CDD_MAX": 4.0,
        "ONSET_SD": 8.0,
        "RAIN_SEASON": 1100.0,
        "RAIN_TREND": 2.0,
        "RX5DAY": 150.0,
        "RAIN_TREND_P": 0.5,
        "ONSET_FOUND_SHARE": 1.0,
    }
    data = {}
    for code in dry:
        grid = np.array([[dry[code], dry[code]], [wet[code], np.nan]], dtype=np.float32)
        data[code] = (("lat", "lon"), grid)
    return xr.Dataset(
        data, coords={"lat": LAT, "lon": LON}, attrs={"crop": "maize", "bucket": "MAIN"}
    )


def _cells(n_north: int = 3, n_south: int = 2) -> pd.DataFrame:
    north = [h3.latlng_to_cell(12.0, 8.0 + 0.02 * i, 7) for i in range(n_north)]
    south = [h3.latlng_to_cell(7.0, 8.0 + 0.02 * i, 7) for i in range(n_south)]
    ids = north + south
    rows = []
    for i, cell_id in enumerate(ids):
        lat, lon = h3.cell_to_latlng(cell_id)
        ring = [(x, y) for y, x in h3.cell_to_boundary(cell_id)]
        rows.append(
            {
                "cell_id": cell_id,
                "lat": lat,
                "lon": lon,
                "boundary_wkt": shapely.Polygon(ring).wkt,
                "state": "S",
                "lga": "L",
                "aez": "SUDAN_SAVANNA" if i < n_north else "HUMID_FOREST",
                "chirps_px": 0 if i < n_north else 2,
                "era5_px": 0,
                "is_border": False,
                "is_lga_split": False,
            }
        )
    return pd.DataFrame(rows)


def _prepare(cells: pd.DataFrame, data_version: str = "test") -> publish.Prepared:
    return publish.prepare(
        cells,
        _rainfall(),
        CFG,
        data_version=data_version,
        crop=Crop.MAIZE,
        bucket=PlantingBucket.MAIN,
        window=30,
    )


_RUN = {"crop": Crop.MAIZE, "bucket": PlantingBucket.MAIN, "window": 30}


def test_prepare_scores_dry_above_wet() -> None:
    cells = _cells()
    prepared = _prepare(cells)
    assert set(prepared.quantiles) == set(publish.RAINFALL_INDICATORS)
    assert all(len(q) == 101 for q in prepared.quantiles.values())
    scores = {r[1]: r[6] for r in prepared.rows}
    north, south = scores[cells.cell_id[0]], scores[cells.cell_id[3]]
    assert north > south
    assert prepared.qa["scored_cells"] == 5
    assert prepared.qa["unscored_cells"] == 0
    row = prepared.rows[0]
    assert row[2:6] == ("maize", "MAIN", 30, "1.0")
    assert row[7] is None
    assert row[8] is None
    ind = json.loads(row[9])
    assert ind["values"]["RAIN_SEASON"] == 350.0
    assert ind["trend_p"]["RAIN_TREND"] == 0.05
    publish.check(prepared, set(cells.cell_id), **_RUN)


def test_check_blocks_cells_without_scores() -> None:
    cells = _cells()
    cells.loc[0, "chirps_px"] = 3  # the sea pixel: no data
    prepared = _prepare(cells)
    with pytest.raises(publish.QAError, match="coverage"):
        publish.check(prepared, set(cells.cell_id), **_RUN)


def test_reference_check(tmp_path: Path) -> None:
    cells = _cells()
    lat, lon = cells.lat[0], cells.lon[0]
    csv_path = tmp_path / "ref.csv"
    csv_path.write_text(
        "id,name,latitude,longitude,drought\n"
        f"REF-01,North,{lat},{lon},HIGH|EXTREME\n"
        f"REF-02,North again,{lat},{lon},LOW\n"
        "REF-03,No expectation,0,0,\n",
        encoding="utf-8",
    )
    result = publish.reference_check(_prepare(cells), cells, csv_path, CFG)
    assert result["drought_expectations"] == 2
    assert result["passed"] == 1
    assert result["failed"][0]["id"] == "REF-02"


# --- real Postgres (test database, as migrated by the API tests' alembic) ------------

PG = os.environ.get("TT_TEST_PG", "localhost:5433")
DSN = f"postgresql://terratrix:terratrix@{PG}/terratrix_test"


def _migrate() -> None:
    from alembic import command
    from alembic.config import Config

    api = Path(__file__).resolve().parents[2] / "apps" / "api"
    cfg = Config(str(api / "alembic.ini"))
    cfg.set_main_option("script_location", str(api / "migrations"))
    cfg.set_main_option("sqlalchemy.url", DSN.replace("postgresql://", "postgresql+asyncpg://"))
    command.upgrade(cfg, "head")


async def _reachable() -> bool:
    try:
        conn = await asyncpg.connect(DSN, timeout=3)
    except (OSError, asyncpg.PostgresError):
        return False
    await conn.close()
    return True


def test_load_publishes_and_activates() -> None:
    if not asyncio.run(_reachable()):
        if os.environ.get("CI"):
            pytest.fail("test database not reachable")
        pytest.skip("test database not reachable (run docker compose up)")
    _migrate()

    cells = _cells()
    boundaries = Boundaries(
        country=shapely.box(7.9, 6.9, 8.2, 12.1),
        states=[Area("S", None, shapely.box(7.9, 6.9, 8.2, 12.1))],
        lgas=[Area("L", "S", shapely.box(7.9, 6.9, 8.2, 12.1))],
        checksums={},
    )
    version = f"test-{uuid.uuid4().hex[:8]}"
    prepared = _prepare(cells, version)

    async def run() -> None:
        kwargs = dict(
            cfg=CFG,
            calendar_version="1.0",
            cells=cells,
            boundaries=boundaries,
            prepared=prepared,
            lineage={"hazards": ["drought"]},
            crop=Crop.MAIZE,
            bucket=PlantingBucket.MAIN,
            window=30,
        )
        await publish.load(DSN, data_version=version, **kwargs)  # type: ignore[arg-type]
        conn = await asyncpg.connect(DSN)
        try:
            active = await conn.fetchval("SELECT active_data_version FROM ref.system_config")
            assert active == version
            assert await conn.fetchval(
                "SELECT published_at IS NOT NULL FROM ref.data_versions WHERE version=$1", version
            )
            assert (
                await conn.fetchval(
                    "SELECT count(*) FROM ref.cell_scores WHERE data_version=$1", version
                )
                == 5
            )
            q = await conn.fetchval(
                "SELECT quantiles FROM ref.percentile_tables WHERE data_version=$1 AND indicator='CDD_MAX'",
                version,
            )
            assert len(q) == 101
            partition = await conn.fetchval(
                "SELECT count(*) FROM pg_inherits WHERE inhparent = 'ref.cell_scores'::regclass "
                "AND inhrelid::regclass::text = $1",
                f"ref.cell_scores_{version.replace('-', '_')}",
            )
            assert partition == 1
        finally:
            await conn.close()
        # Versions are immutable.
        with pytest.raises(publish.QAError, match="already exists"):
            await publish.load(DSN, data_version=version, **kwargs)  # type: ignore[arg-type]

    asyncio.run(run())
