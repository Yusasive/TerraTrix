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
from terratrix_pipeline.compute.flood_cells import CellFlood
from terratrix_pipeline.ingest.boundaries import Area, Boundaries
from terratrix_scoring import Crop, Hazard, PlantingBucket, load_config, subscore
from terratrix_scoring.subscore import IndicatorInput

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
                "era5_px": 0 if i < n_north else 2,
                "is_border": False,
                "is_lga_split": False,
            }
        )
    return pd.DataFrame(rows)


def _heat() -> xr.Dataset:
    """2 x 2 ERA5 pixels: north hot (significant trend), south no heat days (trend not significant)."""
    values = {
        "HEAT_DAYS": (9.0, 0.0),
        "HEAT_FREQ": (0.8, 0.0),
        "HEAT_TREND": (0.3, 0.1),
        "HEAT_TREND_P": (0.01, 0.9),
    }
    data = {
        code: (("lat", "lon"), np.array([[n, n], [s, np.nan]], dtype=np.float32))
        for code, (n, s) in values.items()
    }
    return xr.Dataset(data, coords={"lat": LAT, "lon": LON})


def _flood(cells: pd.DataFrame) -> CellFlood:
    """Low-lying, near-river cells in the south; high and far from rivers in the north."""
    n = len(cells)
    south = (cells["chirps_px"] == 2).to_numpy()
    frame = pd.DataFrame(
        {
            "cell_id": cells["cell_id"],
            "HAND": np.where(south, 1.0, 40.0),
            "DIST_RIVER": np.where(south, 200.0, 9000.0),
            "GSW_OCC_500M": np.where(south, 60.0, 0.0),
            "n_valid": 49,
        }
    )
    rng = np.random.default_rng(0)
    samples = {
        "HAND": np.concatenate([frame["HAND"].to_numpy(), rng.uniform(0, 60, 400)]),
        "DIST_RIVER": np.concatenate([frame["DIST_RIVER"].to_numpy(), rng.uniform(0, 12000, 400)]),
        "GSW_OCC_500M": np.concatenate(
            [frame["GSW_OCC_500M"].to_numpy(), rng.uniform(0, 100, 400)]
        ),
    }
    assert len(frame) == n
    # The first n samples are the cells' own values, in cell order; the random ones belong to cell 0.
    owners = np.concatenate([np.arange(n), np.zeros(400, dtype=np.int64)])
    return CellFlood(cells=frame, samples=samples, sample_cells={k: owners for k in samples})


def _prepare(
    cells: pd.DataFrame,
    data_version: str = "test",
    flood: CellFlood | None = None,
    heat: xr.Dataset | None = None,
    agreement: xr.Dataset | None = None,
    crop: Crop = Crop.MAIZE,
    population: np.ndarray | None = None,  # type: ignore[type-arg]
) -> publish.Prepared:
    return publish.prepare(
        cells,
        _rainfall(),
        CFG,
        data_version=data_version,
        crop=crop,
        bucket=PlantingBucket.MAIN,
        window=30,
        flood=flood,
        heat=heat,
        agreement=agreement,
        population=population,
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
    cells["cropland_fraction"] = [0.8, 0.5, 0.02, 0.0, 0.35]
    boundaries = Boundaries(
        country=shapely.box(7.9, 6.9, 8.2, 12.1),
        states=[Area("S", None, shapely.box(7.9, 6.9, 8.2, 12.1))],
        lgas=[Area("L", "S", shapely.box(7.9, 6.9, 8.2, 12.1))],
        checksums={},
    )
    version = f"test-{uuid.uuid4().hex[:8]}"
    # Two crops in one version: the second crop's rows must not disturb the first's.
    combos = [
        publish.Combo(Crop.MAIZE, PlantingBucket.MAIN, 30, _prepare(cells, version, _flood(cells))),
        publish.Combo(Crop.RICE, PlantingBucket.MAIN, 30, _prepare(cells, version, crop=Crop.RICE)),
    ]

    async def run() -> None:
        kwargs = dict(
            cfg=CFG,
            calendar_version="1.0",
            cells=cells,
            boundaries=boundaries,
            combos=combos,
            lineage={"hazards": ["drought", "flood"]},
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
                == 10  # 5 cells x 2 crops
            )
            per_crop = await conn.fetch(
                "SELECT crop_type, count(*) n FROM ref.cell_scores WHERE data_version=$1 "
                "GROUP BY crop_type ORDER BY crop_type",
                version,
            )
            assert [(r["crop_type"], r["n"]) for r in per_crop] == [("maize", 5), ("rice", 5)]
            tables = await conn.fetch(
                "SELECT crop_type, count(*) n FROM ref.percentile_tables WHERE data_version=$1 "
                "AND indicator='CDD_MAX' GROUP BY crop_type ORDER BY crop_type",
                version,
            )
            assert [(r["crop_type"], r["n"]) for r in tables] == [("maize", 1), ("rice", 1)]
            q = await conn.fetchval(
                "SELECT quantiles FROM ref.percentile_tables WHERE data_version=$1 "
                "AND indicator='CDD_MAX' AND crop_type='maize'",
                version,
            )
            assert len(q) == 101
            stored = await conn.fetch(
                "SELECT cell_id, cropland_fraction FROM ref.grid_cells WHERE cell_id = ANY($1)",
                list(cells["cell_id"]),
            )
            by_cell = {r["cell_id"]: r["cropland_fraction"] for r in stored}
            assert [round(by_cell[c], 2) for c in cells["cell_id"]] == [0.8, 0.5, 0.02, 0.0, 0.35]
            recorded = await conn.fetchrow(
                "SELECT lineage, qa_report FROM ref.data_versions WHERE version=$1", version
            )
            assert json.loads(recorded["lineage"])["combos"] == ["maize/MAIN/30", "rice/MAIN/30"]
            assert set(json.loads(recorded["qa_report"])["combos"]) == {
                "maize/MAIN/30",
                "rice/MAIN/30",
            }
            hand = await conn.fetchval(
                "SELECT quantiles FROM ref.percentile_tables WHERE data_version=$1 AND indicator='HAND'",
                version,
            )
            assert len(hand) == 101
            assert (
                await conn.fetchval(
                    "SELECT count(*) FROM ref.cell_scores WHERE data_version=$1 "
                    "AND flood_cell_score IS NOT NULL",
                    version,
                )
                == 5  # flood was given to the maize combo only
            )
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


def test_prepare_adds_cell_flood_scores() -> None:
    cells = _cells()
    prepared = _prepare(cells, flood=_flood(cells))
    assert {"HAND", "DIST_RIVER", "GSW_OCC_500M"} <= set(prepared.quantiles)
    by_cell = {r[1]: r for r in prepared.rows}
    north, south = by_cell[cells.cell_id[0]], by_cell[cells.cell_id[3]]
    assert south[8] > north[8]  # near the river and low: higher flood score
    flood = json.loads(south[9])["flood"]
    assert flood["missing"] == ["INUND_FREQ"]  # no Sentinel-1 yet
    assert set(flood["percentiles"]) == {"HAND", "DIST_RIVER", "GSW_OCC_500M", "RX5DAY"}
    assert json.loads(south[10])["flood_missing"] == ["INUND_FREQ"]
    assert prepared.qa["flood_score"]["cells"] == 5
    publish.check(prepared, set(cells.cell_id), **_RUN)


def test_prepare_without_flood_leaves_the_score_empty() -> None:
    prepared = _prepare(_cells())
    assert all(r[8] is None for r in prepared.rows)
    assert "flood_score" not in prepared.qa


def test_prepare_adds_heat_scores() -> None:
    cells = _cells()
    prepared = _prepare(cells, heat=_heat())
    assert {"HEAT_DAYS", "HEAT_FREQ", "HEAT_TREND"} <= set(prepared.quantiles)
    by_cell = {r[1]: r for r in prepared.rows}
    north, south = by_cell[cells.cell_id[0]], by_cell[cells.cell_id[3]]
    assert north[7] > south[7]  # hotter pixel scores higher
    heat = json.loads(north[9])["heat"]
    assert heat["values"]["HEAT_DAYS"] == 9.0
    assert heat["trend_p"]["HEAT_TREND"] == 0.01
    assert set(heat["percentiles"]) == {"HEAT_DAYS", "HEAT_FREQ", "HEAT_TREND"}
    assert prepared.qa["heat_score"]["cells"] == 5
    publish.check(prepared, set(cells.cell_id), **_RUN)


def test_heat_trend_counts_only_when_significant() -> None:
    cells = _cells()
    prepared = _prepare(cells, heat=_heat())
    south = {r[1]: r for r in prepared.rows}[cells.cell_id[3]]
    pct = json.loads(south[9])["heat"]["percentiles"]
    result = subscore(
        Hazard.HEAT,
        {
            "HEAT_DAYS": IndicatorInput(pct["HEAT_DAYS"]),
            "HEAT_FREQ": IndicatorInput(pct["HEAT_FREQ"]),
            "HEAT_TREND": IndicatorInput(pct["HEAT_TREND"], trend_p_value=0.9),
        },
        CFG,
    )
    assert result.percentiles["HEAT_TREND"] == 50.0  # neutralized: p = 0.9 is not significant
    assert south[7] == result.score  # the stored score is reproducible from the stored parts


def test_coastal_cell_borrows_the_nearest_land_heat_pixel() -> None:
    cells = _cells()
    cells.loc[4, "era5_px"] = 3  # the sea pixel: no ERA5-Land value
    prepared = _prepare(cells, heat=_heat())
    by_cell = {r[1]: r for r in prepared.rows}
    coastal, inland = by_cell[cells.cell_id[4]], by_cell[cells.cell_id[3]]
    assert coastal[7] == inland[7]  # same scores as the neighbouring land pixel (px 2)
    heat = json.loads(coastal[9])["heat"]
    assert heat["substituted_from_px"] == 3
    assert heat["era5_px"] == 2
    assert "substituted_from_px" not in json.loads(inland[9])["heat"]
    assert prepared.qa["heat_cells_from_neighbouring_pixel"] == 1
    assert prepared.qa["heat_unscored_cells"] == 0


def _agreement(north: float, south: float) -> xr.Dataset:
    """CHIRPS pixels: north (row 0) and south (row 1) correlation with ERA5; sea pixel NaN."""
    raw = np.array([[north, north], [south, np.nan]], dtype=np.float32)
    return xr.Dataset(
        {
            "SOURCE_AGREEMENT": (("lat", "lon"), np.clip(raw, 0, 1)),
            "CORRELATION_RAW": (("lat", "lon"), raw),
        },
        coords={"lat": LAT, "lon": LON},
    )


def test_source_agreement_is_stored_for_confidence() -> None:
    cells = _cells()
    prepared = _prepare(cells, agreement=_agreement(0.9, -0.2))
    by_cell = {r[1]: r for r in prepared.rows}
    north = json.loads(by_cell[cells.cell_id[0]][10])
    south = json.loads(by_cell[cells.cell_id[3]][10])
    assert north["source_agreement"] == pytest.approx(0.9, abs=1e-4)
    assert south["source_agreement"] == 0.0  # limited to 0..1
    assert south["source_correlation"] == pytest.approx(-0.2, abs=1e-4)  # the raw value stays
    assert prepared.qa["source_correlation"]["share_below_0.3"] == pytest.approx(0.4)


def test_poor_agreement_warns_but_does_not_block() -> None:
    cells = _cells()
    prepared = _prepare(cells, agreement=_agreement(0.1, 0.1))  # every cell under 0.3
    results = publish.check(prepared, set(cells.cell_id), **_RUN)  # must not raise
    gate = next(r for r in results if r.name == "source_agreement")
    assert gate.status == "failed"
    assert not gate.blocking
    names = [g["name"] for g in prepared.qa["gates"]]
    assert "source_agreement" in names


def test_no_agreement_data_means_no_gate_and_no_field() -> None:
    cells = _cells()
    prepared = _prepare(cells)
    assert "source_agreement" not in json.loads(prepared.rows[0][10])
    results = publish.check(prepared, set(cells.cell_id), **_RUN)
    assert all(r.name != "source_agreement" for r in results)


def test_discover_inputs_pairs_each_crop_with_its_own_heat_and_agreement(tmp_path: Path) -> None:
    for name in (
        "maize_MAIN_30y_rainfall.nc",
        "maize_MAIN_30y_heat.nc",
        "maize_MAIN_30y_agreement.nc",
        "rice_MAIN_30y_rainfall.nc",
        "rice_MAIN_30y_heat.nc",  # no agreement file for rice
        "cassava_SECOND_30y_rainfall.nc",  # neither
        "maize_MAIN_30y_rainfall_summary.txt",
        "notes_rainfall.nc",  # not a stage output
    ):
        (tmp_path / name).write_bytes(b"x")
    found = {i.rainfall.name: i for i in publish.discover_inputs(tmp_path)}
    assert set(found) == {
        "maize_MAIN_30y_rainfall.nc",
        "rice_MAIN_30y_rainfall.nc",
        "cassava_SECOND_30y_rainfall.nc",
    }
    maize = found["maize_MAIN_30y_rainfall.nc"]
    assert maize.heat is not None
    assert maize.heat.name == "maize_MAIN_30y_heat.nc"
    assert maize.agreement is not None
    rice = found["rice_MAIN_30y_rainfall.nc"]
    assert rice.heat is not None
    assert rice.agreement is None
    cassava = found["cassava_SECOND_30y_rainfall.nc"]
    assert (cassava.heat, cassava.agreement) == (None, None)


def test_previous_quantiles_for_looks_up_every_combination_in_one_call() -> None:
    """Called before `load` starts: the combos it feeds must not need an event loop of their own."""
    if not asyncio.run(_reachable()):
        if os.environ.get("CI"):
            pytest.fail("test database not reachable")
        pytest.skip("test database not reachable (run docker compose up)")
    _migrate()
    keys = [
        (Crop.MAIZE, PlantingBucket.MAIN, 30),
        (Crop.RICE, PlantingBucket.MAIN, 30),
        (Crop.YAM, PlantingBucket.LATE, 30),
    ]
    found = asyncio.run(publish.previous_quantiles_for(DSN, keys))
    assert set(found) == set(keys)
    for tables in found.values():
        assert tables is None or all(len(q) == 101 for q in tables.values())


def test_population_sets_the_scale_but_every_cell_is_still_scored() -> None:
    cells = _cells()  # 3 north cells (dry, hot pixel) and 2 south cells (wet)
    everyone = _prepare(cells, heat=_heat(), flood=_flood(cells))
    # Only the two south cells count towards the national scale: say the north is desert.
    south_only = np.array([False, False, False, True, True])
    scaled = _prepare(cells, heat=_heat(), flood=_flood(cells), population=south_only)

    assert len(scaled.rows) == len(cells)  # nothing is dropped
    assert scaled.qa["population_cells"] == 2
    assert everyone.qa["population_cells"] == 5
    for code in (
        "RAIN_SEASON",
        "HEAT_DAYS",
        "HAND",
    ):  # rainfall, heat and flood all follow the mask
        assert scaled.quantiles[code] != everyone.quantiles[code]
    # Ranked against wet, cool south-only farmland, the dry hot north looks worse than before.
    north_before = {r[1]: r for r in everyone.rows}[cells.cell_id[0]]
    north_after = {r[1]: r for r in scaled.rows}[cells.cell_id[0]]
    assert north_after[6] >= north_before[6]  # drought score


def test_a_population_must_select_something() -> None:
    cells = _cells()
    with pytest.raises(ValueError, match="at least one"):
        _prepare(cells, population=np.zeros(len(cells), dtype=bool))
    with pytest.raises(ValueError, match="at least one"):
        _prepare(cells, population=np.ones(3, dtype=bool))  # wrong length
