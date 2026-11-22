"""Normalize, fan out and publish a data version (ARCHITECTURE §8.7 to §8.9, stages 6, 7, 9).

1. Percentile tables: 101 quantiles per indicator over the normalization population
   (every cell counts once). Until ESA WorldCover is ingested the population is all
   land cells, not cropland only; the data version's lineage says so.
2. Drought sub-score per CHIRPS pixel with terratrix_scoring.subscore (the same code
   the API uses), then fanned out to H3 cells through chirps_px.
3. Load into Postgres: grid cells and boundaries (upsert), the data version, a new
   cell_scores partition (attached), percentile tables; QA checks; then switch
   system_config to the new version in one transaction. Data versions are immutable.

Heat and flood are added as their pipelines land; their columns stay NULL until then.
The task connects as the owner of the ref tables (creating and attaching a
partition needs ownership): the local superuser here, tt_publisher in AWS.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import asyncpg
import numpy as np
import numpy.typing as npt
import pandas as pd
import shapely
import xarray as xr
import yaml

from terratrix_pipeline import qa
from terratrix_pipeline.compute.flood_cells import FLOOD_INDICATORS, CellFlood
from terratrix_pipeline.ingest.boundaries import SOURCE as BOUNDARY_SOURCE
from terratrix_pipeline.ingest.boundaries import Boundaries
from terratrix_pipeline.qa import LOW_AGREEMENT_R, QAError
from terratrix_scoring import (
    Crop,
    FloodPoint,
    Hazard,
    ModelConfig,
    PlantingBucket,
    band_for,
    score_flood,
    subscore,
)
from terratrix_scoring.config import packaged_text
from terratrix_scoring.flood import indicator_values
from terratrix_scoring.normalize import percentiles_from_quantiles, quantiles_of
from terratrix_scoring.subscore import IndicatorInput

log = logging.getLogger(__name__)

# Rainfall-stage indicators published per cell: the drought set plus RX5DAY (flood input).
RAINFALL_INDICATORS = (
    "DRT_FREQ",
    "DRY_SPELLS",
    "CDD_MAX",
    "ONSET_SD",
    "RAIN_SEASON",
    "RAIN_TREND",
    "RX5DAY",
)
TREND_P = {"RAIN_TREND": "RAIN_TREND_P"}
HEAT_INDICATORS = ("HEAT_DAYS", "HEAT_FREQ", "HEAT_TREND")
HEAT_TREND_P = "HEAT_TREND_P"
MAX_HEAT_SUBSTITUTE_DEG = 0.25  # about 28 km: coastal cells borrow the nearest land pixel


@dataclass
class Prepared:
    quantiles: dict[str, list[float]]
    rows: list[tuple[Any, ...]]
    qa: dict[str, Any] = field(default_factory=dict)
    correlations: Any = None  # CHIRPS-ERA5 seasonal correlation per cell, when computed


@dataclass
class Combo:
    """One crop, planting bucket and history window of a data version."""

    crop: Crop
    bucket: PlantingBucket
    window: int
    prepared: Prepared

    @property
    def key(self) -> str:
        return f"{self.crop.value}/{self.bucket.value}/{self.window}"


@dataclass(frozen=True)
class Inputs:
    """The stage outputs that belong to one crop and planting bucket."""

    rainfall: Path
    heat: Path | None = None
    agreement: Path | None = None


_RAINFALL_FILE = re.compile(r"^(?P<stem>.+_\d+y)_rainfall\.nc$")


def discover_inputs(directory: Path) -> list[Inputs]:
    """Every `<crop>_<bucket>_<n>y_rainfall.nc` with its `_heat.nc` and `_agreement.nc` siblings."""
    found = []
    for rainfall in sorted(directory.glob("*_rainfall.nc")):
        match = _RAINFALL_FILE.match(rainfall.name)
        if match is None:
            continue
        stem = match["stem"]
        heat, agreement = directory / f"{stem}_heat.nc", directory / f"{stem}_agreement.nc"
        found.append(
            Inputs(
                rainfall, heat if heat.exists() else None, agreement if agreement.exists() else None
            )
        )
    return found


def _clean(x: float | None) -> float | None:
    """JSON-safe number: NaN and missing become null."""
    return None if x is None or not math.isfinite(x) else round(float(x), 4)


def _nearest_heat_pixels(
    heat: xr.Dataset, cells: pd.DataFrame, valid: dict[int, Any]
) -> dict[int, int]:
    """For each ERA5 pixel used by a cell but without a heat value, the nearest pixel with one."""
    lat, lon = heat["lat"].values, heat["lon"].values
    n_lon = lon.size
    wanted = sorted(set(int(p) for p in cells["era5_px"]) - set(valid))
    if not wanted:
        return {}
    ok = np.array(sorted(valid))
    ok_lat, ok_lon = lat[ok // n_lon], lon[ok % n_lon]
    out: dict[int, int] = {}
    for px in wanted:
        d_lat = ok_lat - lat[px // n_lon]
        d_lon = (ok_lon - lon[px % n_lon]) * np.cos(np.radians(lat[px // n_lon]))
        dist = np.hypot(d_lat, d_lon)
        nearest = int(np.argmin(dist))
        if dist[nearest] <= MAX_HEAT_SUBSTITUTE_DEG:
            out[px] = int(ok[nearest])
    return out


def prepare(
    cells: pd.DataFrame,
    rainfall: xr.Dataset,
    cfg: ModelConfig,
    *,
    data_version: str,
    crop: Crop,
    bucket: PlantingBucket,
    window: int,
    flood: CellFlood | None = None,
    heat: xr.Dataset | None = None,
    agreement: xr.Dataset | None = None,
    population: npt.NDArray[np.bool_] | None = None,
) -> Prepared:
    pixels = cells["chirps_px"].to_numpy()
    # Cells that set the national scale (cropland). Everything is still scored against it.
    keep = np.ones(len(cells), dtype=bool) if population is None else population
    if keep.shape != (len(cells),) or not keep.any():
        raise ValueError("the population must mark at least one of the cells")
    flat = {
        code: rainfall[code].values.ravel()
        for code in (*RAINFALL_INDICATORS, *TREND_P.values(), "ONSET_FOUND_SHARE")
    }

    # 1. Quantiles over the population: each cell counts once.
    quantiles = {code: quantiles_of(flat[code][pixels[keep]]) for code in RAINFALL_INDICATORS}
    flood_by_cell: dict[str, dict[str, float | None]] = {}
    if flood is not None:
        # 30 m samples, every cell equally weighted: the same distribution point scores use.
        for code in FLOOD_INDICATORS:
            quantiles[code] = quantiles_of(flood.samples[code][keep[flood.sample_cells[code]]])
        flood_by_cell = {
            str(r["cell_id"]): {code: _clean(r[code]) for code in FLOOD_INDICATORS}
            for _, r in flood.cells.iterrows()
        }

    # 2. Per used pixel: percentiles and the drought sub-score.
    used = np.unique(pixels)
    pct = {
        code: percentiles_from_quantiles(
            flat[code][used], quantiles[code], inverted=code in cfg.inverted
        )
        for code in RAINFALL_INDICATORS
    }
    drought_codes = list(cfg.subscores[Hazard.DROUGHT])
    pixel_score: dict[int, int] = {}
    pixel_json: dict[int, tuple[str, str]] = {}
    for i, px in enumerate(used):
        inputs: dict[str, IndicatorInput | None] = {}
        for code in drought_codes:
            p = float(pct[code][i])
            if math.isfinite(p):
                p_trend = float(flat[TREND_P[code]][px]) if code in TREND_P else None
                inputs[code] = IndicatorInput(percentile=p, trend_p_value=_clean(p_trend))
        if inputs:
            pixel_score[int(px)] = subscore(Hazard.DROUGHT, inputs, cfg).score
        indicators = {
            "values": {code: _clean(flat[code][px]) for code in RAINFALL_INDICATORS},
            "percentiles": {code: _clean(pct[code][i]) for code in RAINFALL_INDICATORS},
            "trend_p": {code: _clean(flat[src][px]) for code, src in TREND_P.items()},
            "chirps_px": int(px),
        }
        confidence = {"onset_found_share": _clean(flat["ONSET_FOUND_SHARE"][px])}
        pixel_json[int(px)] = (json.dumps(indicators), json.dumps(confidence))

    # 2b. Heat at ERA5-Land pixels, the same way: quantiles over the cells' pixels.
    heat_pixel: dict[int, tuple[int, dict[str, Any]]] = {}
    if heat is not None:
        era5 = cells["era5_px"].to_numpy()
        hflat = {code: heat[code].values.ravel() for code in (*HEAT_INDICATORS, HEAT_TREND_P)}
        for code in HEAT_INDICATORS:
            quantiles[code] = quantiles_of(hflat[code][era5[keep]])
        heat_used = np.unique(era5)
        hpct = {
            code: percentiles_from_quantiles(
                hflat[code][heat_used], quantiles[code], inverted=code in cfg.inverted
            )
            for code in HEAT_INDICATORS
        }
        for i, px in enumerate(heat_used):
            inputs = {
                code: IndicatorInput(
                    percentile=float(hpct[code][i]),
                    trend_p_value=_clean(float(hflat[HEAT_TREND_P][px]))
                    if code == "HEAT_TREND"
                    else None,
                )
                for code in HEAT_INDICATORS
                if math.isfinite(float(hpct[code][i]))
            }
            if not inputs:
                continue
            result = subscore(Hazard.HEAT, inputs, cfg)
            heat_pixel[int(px)] = (
                result.score,
                {
                    "values": {c: _clean(float(hflat[c][px])) for c in HEAT_INDICATORS},
                    "percentiles": {c: _clean(float(hpct[c][i])) for c in HEAT_INDICATORS},
                    "trend_p": {"HEAT_TREND": _clean(float(hflat[HEAT_TREND_P][px]))},
                    "era5_px": int(px),
                },
            )

    agreement_flat = (
        {
            "SOURCE_AGREEMENT": agreement["SOURCE_AGREEMENT"].values.ravel(),
            "CORRELATION_RAW": agreement["CORRELATION_RAW"].values.ravel(),
        }
        if agreement is not None
        else None
    )
    heat_substitute: dict[int, int] = {}
    if heat is not None and heat_pixel:
        heat_substitute = _nearest_heat_pixels(heat, cells, heat_pixel)

    # 3. Fan out to cells.
    rows = []
    missing = 0
    cells_era5 = cells["era5_px"].to_numpy()
    for cell_index, (cell_id, px) in enumerate(zip(cells["cell_id"], pixels, strict=True)):
        score = pixel_score.get(int(px))
        if score is None:
            missing += 1
            continue
        ind, conf = pixel_json[int(px)]
        flood_score = None
        if cell_id in flood_by_cell:
            vals = flood_by_cell[cell_id]
            point = FloodPoint(
                hand_m=vals["HAND"],
                dist_river_m=vals["DIST_RIVER"],
                gsw_occ_500m=vals["GSW_OCC_500M"],
                rx5day_mm=_clean(flat["RX5DAY"][px]),
            )
            if any(v is not None for v in indicator_values(point).values()):
                result = score_flood(point, quantiles, cfg)
                flood_score = result.score
                ind = json.dumps(
                    {
                        **json.loads(ind),
                        "flood": {
                            "values": {k: v for k, v in indicator_values(point).items()},
                            "percentiles": {k: _clean(v) for k, v in result.percentiles.items()},
                            "missing": sorted(result.missing),
                        },
                    }
                )
                conf = json.dumps(
                    {
                        **json.loads(conf),
                        "flood_s1_seasons": 0,
                        "flood_missing": sorted(result.missing),
                    }
                )
        if agreement_flat is not None:
            conf = json.dumps(
                {
                    **json.loads(conf),
                    "source_agreement": _clean(agreement_flat["SOURCE_AGREEMENT"][px]),
                    "source_correlation": _clean(agreement_flat["CORRELATION_RAW"][px]),
                }
            )
        heat_score = None
        era5_px = int(cells_era5[cell_index]) if heat is not None else None
        if era5_px is not None and era5_px not in heat_pixel and era5_px in heat_substitute:
            # ERA5-Land has no sea pixels: a coastal cell borrows the nearest land pixel.
            heat_score, heat_json = heat_pixel[heat_substitute[era5_px]]
            heat_json = {**heat_json, "substituted_from_px": era5_px}
        elif era5_px is not None and era5_px in heat_pixel:
            heat_score, heat_json = heat_pixel[era5_px]
        if heat_score is not None:
            ind = json.dumps({**json.loads(ind), "heat": heat_json})
        rows.append(
            (
                data_version,
                cell_id,
                crop.value,
                bucket.value,
                window,
                cfg.model_version,
                score,
                heat_score,
                flood_score,
                ind,
                conf,
            )
        )

    scores = np.array([r[6] for r in rows])
    qa = {
        "cells": len(cells),
        "population_cells": int(keep.sum()),
        "scored_cells": len(rows),
        "unscored_cells": missing,
        "drought_score": {
            "min": int(scores.min()),
            "median": float(np.median(scores)),
            "max": int(scores.max()),
        },
        "drought_band_share": {
            level.value: round(
                float(np.mean([band_for(int(s), cfg.bands) == level for s in scores])), 4
            )
            for level in cfg.bands
        },
    }
    flood_scores = np.array([r[8] for r in rows if r[8] is not None])
    if flood_scores.size:
        qa["flood_score"] = {
            "cells": int(flood_scores.size),
            "min": int(flood_scores.min()),
            "median": float(np.median(flood_scores)),
            "max": int(flood_scores.max()),
        }
        qa["flood_unscored_cells"] = len(rows) - int(flood_scores.size)
    correlations = None
    if agreement_flat is not None:
        correlations = agreement_flat["CORRELATION_RAW"][pixels]
        finite = correlations[np.isfinite(correlations)]
        qa["source_correlation"] = {
            "cells_with_value": int(finite.size),
            "share_below_0.3": float((finite < LOW_AGREEMENT_R).mean()) if finite.size else None,
        }
    heat_scores = np.array([r[7] for r in rows if r[7] is not None])
    if heat_scores.size:
        qa["heat_score"] = {
            "cells": int(heat_scores.size),
            "min": int(heat_scores.min()),
            "median": float(np.median(heat_scores)),
            "max": int(heat_scores.max()),
        }
        qa["heat_unscored_cells"] = len(rows) - int(heat_scores.size)
        qa["heat_cells_from_neighbouring_pixel"] = sum(
            1 for r in rows if r[7] is not None and '"substituted_from_px"' in r[9]
        )
    return Prepared(quantiles=quantiles, rows=rows, qa=qa, correlations=correlations)


def check(
    prepared: Prepared,
    cell_ids: set[str],
    *,
    previous_quantiles: dict[str, list[float]] | None = None,
    method_change: bool = False,
    crop: Crop,
    bucket: PlantingBucket,
    window: int,
) -> list[qa.GateResult]:
    """Run the QA gates (§8.8) that apply to what this version contains; raise if one blocks."""
    scored = {(crop.value, bucket.value, window): {r[1] for r in prepared.rows}}
    results = [
        qa.coverage(cell_ids, scored),
        qa.score_range([r[6] for r in prepared.rows]),
        qa.score_range([r[8] for r in prepared.rows if r[8] is not None]),
        qa.score_range([r[7] for r in prepared.rows if r[7] is not None]),
        qa.quantile_tables(prepared.quantiles),
        qa.drift(prepared.quantiles, previous_quantiles, method_change=method_change),
        qa.golden_reports(),
    ]
    if prepared.correlations is not None:
        results.append(qa.source_agreement(prepared.correlations))
    prepared.qa["gates"] = qa.report(results)
    qa.raise_for_blocking(results)
    return results


def reference_check(
    prepared: Prepared, cells: pd.DataFrame, reference_csv: Path, cfg: ModelConfig
) -> dict[str, Any]:
    """Drought expectations at the QA reference locations (informational while rows are draft)."""
    import csv

    import h3

    by_cell = {r[1]: r[6] for r in prepared.rows}
    results: list[dict[str, Any]] = []
    with reference_csv.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if not row["drought"]:
                continue
            cell = h3.latlng_to_cell(float(row["latitude"]), float(row["longitude"]), 7)
            score = by_cell.get(cell)
            band = band_for(score, cfg.bands).value if score is not None else None
            results.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "score": score,
                    "band": band,
                    "expected": row["drought"],
                    "ok": band in row["drought"].split("|"),
                }
            )
    passed = sum(r["ok"] for r in results)
    return {
        "drought_expectations": len(results),
        "passed": passed,
        "failed": [r for r in results if not r["ok"]],
    }


def _partition(data_version: str) -> str:
    return "cell_scores_" + re.sub(r"[^0-9a-zA-Z]", "_", data_version).lower()


async def load(
    dsn: str,
    *,
    data_version: str,
    cfg: ModelConfig,
    calendar_version: str,
    cells: pd.DataFrame,
    boundaries: Boundaries,
    combos: Iterable[Combo],
    lineage: dict[str, Any],
    activate: bool = True,
) -> None:
    """Publish a data version. `combos` is consumed lazily: each is prepared, checked and copied
    one at a time, so memory holds one crop and bucket, not all of them."""
    conn = await asyncpg.connect(dsn)
    try:
        if "cropland_fraction" not in cells:
            cells = cells.assign(cropland_fraction=np.nan)
        if await conn.fetchval("SELECT 1 FROM ref.data_versions WHERE version = $1", data_version):
            raise QAError(f"data version {data_version} already exists; versions are immutable")

        async with conn.transaction():
            config = yaml.safe_load(packaged_text(f"v{cfg.model_version}.yaml"))
            calendars = yaml.safe_load(packaged_text(f"calendars/v{calendar_version}.yaml"))
            await conn.execute(
                "INSERT INTO ref.model_versions (version, config, calendars) VALUES ($1, $2, $3) "
                "ON CONFLICT (version) DO NOTHING",
                cfg.model_version,
                json.dumps(config),
                json.dumps(calendars),
            )

            # Boundaries and cells are replaced/upserted: they are not versioned.
            await conn.execute("DELETE FROM ref.admin_boundaries")
            areas: list[tuple[str, str, str | None, Any]] = [
                ("country", "Nigeria", None, boundaries.country)
            ]
            areas += [("state", a.name, None, a.geometry) for a in boundaries.states]
            areas += [("lga", a.name, a.state, a.geometry) for a in boundaries.lgas]
            await conn.executemany(
                "INSERT INTO ref.admin_boundaries (level, name, state, geom, source) "
                "VALUES ($1, $2, $3, ST_Multi(ST_GeomFromText($4, 4326))::geography, $5)",
                [
                    (lvl, name, state, shapely.to_wkt(geom, rounding_precision=6), BOUNDARY_SOURCE)
                    for lvl, name, state, geom in areas
                ],
            )
            await conn.execute(
                "CREATE TEMP TABLE cells_in (cell_id text, lat float8, lon float8, wkt text, state text, "
                "lga text, aez text, chirps_px int, era5_px int, is_border bool, is_lga_split bool, "
                "cropland_fraction float8) ON COMMIT DROP"
            )
            await conn.copy_records_to_table(
                "cells_in",
                records=cells[
                    [
                        "cell_id",
                        "lat",
                        "lon",
                        "boundary_wkt",
                        "state",
                        "lga",
                        "aez",
                        "chirps_px",
                        "era5_px",
                        "is_border",
                        "is_lga_split",
                        "cropland_fraction",
                    ]
                ]
                .astype({"cropland_fraction": "object"})
                .where(lambda frame: frame.notna(), None)  # NaN would be stored as a number
                .itertuples(index=False, name=None),
            )
            await conn.execute("""
                INSERT INTO ref.grid_cells (cell_id, centroid, boundary, state, lga, aez,
                                            chirps_px, era5_px, is_border, is_lga_split,
                                            cropland_fraction)
                SELECT cell_id, ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography,
                       ST_GeogFromText('SRID=4326;' || wkt), state, lga, aez,
                       chirps_px, era5_px, is_border, is_lga_split, cropland_fraction
                FROM cells_in
                ON CONFLICT (cell_id) DO UPDATE SET
                    centroid = EXCLUDED.centroid, boundary = EXCLUDED.boundary, state = EXCLUDED.state,
                    lga = EXCLUDED.lga, aez = EXCLUDED.aez, chirps_px = EXCLUDED.chirps_px,
                    era5_px = EXCLUDED.era5_px, is_border = EXCLUDED.is_border,
                    is_lga_split = EXCLUDED.is_lga_split,
                    cropland_fraction = EXCLUDED.cropland_fraction""")

            await conn.execute(
                "INSERT INTO ref.data_versions (version, model_version, lineage, qa_report) VALUES ($1, $2, $3, $4)",
                data_version,
                cfg.model_version,
                json.dumps(lineage),
                json.dumps({}),
            )

            partition = _partition(data_version)
            await conn.execute(
                f"CREATE TABLE ref.{partition} (LIKE ref.cell_scores INCLUDING DEFAULTS INCLUDING CONSTRAINTS)"
            )
            qa_by_combo: dict[str, Any] = {}
            for combo in combos:
                await conn.executemany(
                    "INSERT INTO ref.percentile_tables "
                    "(data_version, indicator, crop_type, planting_bucket, hist_window, quantiles) "
                    "VALUES ($1, $2, $3, $4, $5, $6)",
                    [
                        (data_version, code, combo.crop.value, combo.bucket.value, combo.window, q)
                        for code, q in combo.prepared.quantiles.items()
                    ],
                )
                await conn.copy_records_to_table(
                    partition,
                    schema_name="ref",
                    columns=[
                        "data_version",
                        "cell_id",
                        "crop_type",
                        "planting_bucket",
                        "hist_window",
                        "model_version",
                        "drought_score",
                        "heat_score",
                        "flood_cell_score",
                        "indicators",
                        "confidence_parts",
                    ],
                    records=combo.prepared.rows,
                )
                qa_by_combo[combo.key] = combo.prepared.qa
                combo.prepared.rows.clear()  # free the memory before the next combo
            if not qa_by_combo:
                raise QAError("nothing to publish: no crop and bucket combinations")
            await conn.execute(
                "UPDATE ref.data_versions SET qa_report = $2, lineage = $3 WHERE version = $1",
                data_version,
                json.dumps({"combos": qa_by_combo}),
                json.dumps({**lineage, "combos": sorted(qa_by_combo)}),
            )
            await conn.execute(
                f"ALTER TABLE ref.cell_scores ATTACH PARTITION ref.{partition} FOR VALUES IN ('{data_version}')"
            )

            # Smoke check before switching: every cell is served.
            served = await conn.fetchval(
                "SELECT count(DISTINCT s.cell_id) FROM ref.grid_cells g "
                "JOIN ref.cell_scores s ON s.cell_id = g.cell_id WHERE s.data_version = $1",
                data_version,
            )
            if served != len(cells):
                raise QAError(f"smoke check: {served} cells served, expected {len(cells)}")

            if activate:
                await conn.execute(
                    "INSERT INTO ref.system_config (id, active_model_version, active_data_version) "
                    "VALUES (true, $1, $2) ON CONFLICT (id) DO UPDATE SET "
                    "active_model_version = EXCLUDED.active_model_version, "
                    "active_data_version = EXCLUDED.active_data_version, updated_at = now()",
                    cfg.model_version,
                    data_version,
                )
                await conn.execute(
                    "UPDATE ref.data_versions SET published_at = now() WHERE version = $1",
                    data_version,
                )
        await conn.execute(f"ANALYZE ref.{_partition(data_version)}")
    finally:
        await conn.close()


def dsn_default() -> str:
    return "postgresql://terratrix:terratrix@localhost:5433/terratrix"


__all__ = [
    "Combo",
    "Inputs",
    "Prepared",
    "QAError",
    "check",
    "discover_inputs",
    "load",
    "prepare",
    "previous_quantiles",
    "previous_quantiles_for",
    "reference_check",
]


Key = tuple[Crop, PlantingBucket, int]


async def previous_quantiles_for(
    dsn: str, keys: Iterable[Key]
) -> dict[Key, dict[str, list[float]] | None]:
    """Previous-version quantile tables for several crop, bucket and window combinations.

    Fetched before publishing starts: `load` consumes its combos inside a running event loop,
    so the combos themselves must not start another one.
    """
    return {key: await previous_quantiles(dsn, *key) for key in keys}


async def previous_quantiles(
    dsn: str, crop: Crop, bucket: PlantingBucket, window: int
) -> dict[str, list[float]] | None:
    """Quantile tables of the active data version for the same crop, bucket and window."""
    conn = await asyncpg.connect(dsn)
    try:
        rows = await conn.fetch(
            "SELECT p.indicator, p.quantiles FROM ref.percentile_tables p "
            "JOIN ref.system_config c ON c.active_data_version = p.data_version "
            "WHERE p.crop_type = $1 AND p.planting_bucket = $2 AND p.hist_window = $3",
            crop.value,
            bucket.value,
            window,
        )
    except asyncpg.UndefinedTableError:
        return None
    finally:
        await conn.close()
    return {r["indicator"]: [float(x) for x in r["quantiles"]] for r in rows} or None
