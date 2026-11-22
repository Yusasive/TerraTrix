"""Risk reports: create, retrieve, list (TRD §20.2 to §20.3, ARCHITECTURE §9.2).

The scores come from the active data version (ref.system_config). A hazard missing
from that version is reported as not available. The composite score and dominant
hazard are only produced once all three hazards are present, so no partial composite
is ever shown. Confidence and the recommendation also wait for the CHIRPS to ERA5-Land
rainfall source-agreement data (methodology §10), which is not published yet.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import h3
import structlog
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import tenant_transaction
from app.core.errors import ErrorCode, ProblemError
from app.core.ids import IdPrefix, new_id
from app.modules.access.limits import QuotaCounter, plan_limits
from app.modules.access.service import Principal
from app.modules.privacy.crypto import CoordinateCipher
from app.modules.privacy.pii import find_pii
from app.modules.reports.flood_stack import FloodStackReader
from app.modules.reports.schemas import RiskReportIn
from terratrix_scoring import (
    Calendars,
    ConfidenceLevel,
    ConfidenceParts,
    Crop,
    FloodPoint,
    Hazard,
    ModelConfig,
    PlantingBucket,
    RiskFacts,
    SeasonOutOfRangeError,
    Zone,
    band_for,
    composite,
    confidence,
    evaluate,
    resolve_bucket,
    score_flood,
    season_window,
    select_reasons,
    subscore,
)
from terratrix_scoring.policy import DEFAULT_POLICY_VERSION, DEFAULT_RULES
from terratrix_scoring.reasons import render
from terratrix_scoring.subscore import HazardResult, IndicatorInput

log = structlog.get_logger(__name__)

H3_RESOLUTION = 7
IDEMPOTENCY_LOCK_S = 60
UNIT_PRICE_KOBO = 0  # pilot pricing; set per plan with billing (M3)
DATA_SOURCES = ["CHIRPS_V2", "GRID3_BOUNDARIES"]
FLOOD_SOURCES = ["COPERNICUS_DEM_GLO30", "JRC_GSW_V1_4"]
NOT_AVAILABLE = "Not yet available in this data version."


def request_hash(body: RiskReportIn) -> bytes:
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).digest()


def next_main_start(cal: Calendars, crop: Crop, zone: Zone, today: date) -> date:
    """Default season_start: the next nominal MAIN planting date for the zone and crop."""
    this_year = season_window(cal, crop, zone, PlantingBucket.MAIN, today.year).start
    if this_year >= today:
        return this_year
    return season_window(cal, crop, zone, PlantingBucket.MAIN, today.year + 1).start


def _drought_block(
    row: Any, crop: Crop, window: int, cfg: ModelConfig
) -> tuple[dict[str, Any], HazardResult]:
    ind = json.loads(row.indicators) if isinstance(row.indicators, str) else row.indicators
    values, pct, trend_p = ind["values"], ind["percentiles"], ind.get("trend_p", {})
    inputs = {
        code: IndicatorInput(percentile=pct[code], trend_p_value=trend_p.get(code))
        for code in cfg.subscores[Hazard.DROUGHT]
        if pct.get(code) is not None
    }
    result = subscore(Hazard.DROUGHT, inputs, cfg)
    if result.score != row.drought_score:  # the stored score must be reproducible
        log.error("drought_score_mismatch", stored=row.drought_score, recomputed=result.score)

    def v(code: str) -> float | None:
        x = values.get(code)
        return None if x is None else float(x)

    variables: dict[str, dict[str, object]] = {
        "DRT_FREQ": {"p": round((v("DRT_FREQ") or 0) * 100), "years": window},
        "DRY_SPELLS": {"n": round(v("DRY_SPELLS") or 0, 1), "crop": crop.value},
        "CDD_MAX": {"n": round(v("CDD_MAX") or 0)},
        "ONSET_SD": {"n": round(v("ONSET_SD") or 0)},
        "RAIN_SEASON": {"mm": round(v("RAIN_SEASON") or 0)},
        "RAIN_TREND": {"years": window},
    }
    trend = v("RAIN_TREND")
    p = trend_p.get("RAIN_TREND")
    block = {
        "score": row.drought_score,
        "level": band_for(row.drought_score, cfg.bands).value,
        "resolution_km": 5.5,
        "evidence": {
            "seasonal_rainfall_mean_mm": None
            if v("RAIN_SEASON") is None
            else round(v("RAIN_SEASON") or 0),
            "drought_season_frequency": v("DRT_FREQ"),
            "dry_spells_per_season": None
            if v("DRY_SPELLS") is None
            else round(v("DRY_SPELLS") or 0, 1),
            "max_consecutive_dry_days_mean": None
            if v("CDD_MAX") is None
            else round(v("CDD_MAX") or 0, 1),
            "onset_variability_days": None
            if v("ONSET_SD") is None
            else round(v("ONSET_SD") or 0, 1),
            "rainfall_trend_mm_per_decade": None if trend is None else round(trend * 10, 1),
            "rainfall_trend_significant": p is not None and p < cfg.trend_significance_p,
        },
        "reasons": [
            {"code": r.code, "text": r.text} for r in select_reasons(result, variables, cfg)
        ],
    }
    return block, result


CELL_RESOLUTION_M = 2400  # an H3 res-7 hexagon is about 2.4 km across


def _flood_block(row: Any, cfg: ModelConfig) -> tuple[dict[str, Any], HazardResult]:
    """Flood from the cell's average 30 m layers (the fallback of ARCHITECTURE §8.6).

    Stated as such in the response: it describes the surrounding area, not the plot, and
    leaves out Sentinel-1 flood history until that data exists.
    """
    ind = json.loads(row.indicators) if isinstance(row.indicators, str) else row.indicators
    flood = ind["flood"]
    values, pct = flood["values"], flood["percentiles"]
    inputs = {code: IndicatorInput(percentile=p) for code, p in pct.items() if p is not None}
    result = subscore(Hazard.FLOOD, inputs, cfg)
    if result.score != row.flood_cell_score:  # the stored score must be reproducible
        log.error("flood_score_mismatch", stored=row.flood_cell_score, recomputed=result.score)

    def v(code: str) -> float | None:
        x = values.get(code)
        return None if x is None else float(x)

    hand, dist, gsw = v("HAND"), v("DIST_RIVER"), v("GSW_OCC_500M")
    variables: dict[str, dict[str, object]] = {
        "HAND": {"x": round(hand or 0, 1)},
        "DIST_RIVER": {"d": round((dist or 0) / 1000, 1)},
        "GSW_OCC_500M": {},
        "RX5DAY": {},
    }
    block = {
        "score": row.flood_cell_score,
        "level": band_for(row.flood_cell_score, cfg.bands).value,
        "resolution_m": CELL_RESOLUTION_M,
        "basis": "cell_average",
        "evidence": {
            "height_above_nearest_drainage_m": None if hand is None else round(hand, 1),
            "distance_to_major_river_km": None if dist is None else round(dist / 1000, 1),
            "surface_water_occurrence_pct": None if gsw is None else round(gsw),
            "max_5day_rainfall_mm": v("RX5DAY"),
            "satellite_flood_history_included": False,
        },
        "reasons": [
            {"code": r.code, "text": r.text} for r in select_reasons(result, variables, cfg)
        ],
    }
    return block, result


POINT_RESOLUTION_M = 30
FLOOD_QUANTILE_CODES = ("HAND", "DIST_RIVER", "GSW_OCC_500M", "RX5DAY")


def _flood_point_block(point: FloodPoint, result: HazardResult, cfg: ModelConfig) -> dict[str, Any]:
    """Flood at the exact location, from the 30 m stack."""
    variables: dict[str, dict[str, object]] = {
        "HAND": {"x": round(point.hand_m or 0, 1)},
        "DIST_RIVER": {"d": round((point.dist_river_m or 0) / 1000, 1)},
        "GSW_OCC_500M": {},
        "RX5DAY": {},
    }
    return {
        "score": result.score,
        "level": band_for(result.score, cfg.bands).value,
        "resolution_m": POINT_RESOLUTION_M,
        "basis": "point_30m",
        "evidence": {
            "elevation_m": None if point.elev_m is None else round(point.elev_m),
            "height_above_nearest_drainage_m": None
            if point.hand_m is None
            else round(point.hand_m, 1),
            "distance_to_major_river_km": None
            if point.dist_river_m is None
            else round(point.dist_river_m / 1000, 1),
            "surface_water_occurrence_pct": None
            if point.gsw_occ_500m is None
            else round(point.gsw_occ_500m),
            "max_5day_rainfall_mm": point.rx5day_mm,
            "satellite_flood_history_included": False,
        },
        "reasons": [
            {"code": r.code, "text": r.text} for r in select_reasons(result, variables, cfg)
        ],
    }


HEAT_RESOLUTION_KM = 9


def _heat_block(
    row: Any, crop: Crop, window: int, cfg: ModelConfig, calendars: Calendars
) -> tuple[dict[str, Any], HazardResult]:
    """Heat during the crop's sensitive stage, from the ERA5-Land pixel (0.1 degrees)."""
    ind = json.loads(row.indicators) if isinstance(row.indicators, str) else row.indicators
    heat = ind["heat"]
    values, pct, trend_p = heat["values"], heat["percentiles"], heat.get("trend_p", {})
    inputs = {
        code: IndicatorInput(percentile=pct[code], trend_p_value=trend_p.get(code))
        for code in cfg.subscores[Hazard.HEAT]
        if pct.get(code) is not None
    }
    result = subscore(Hazard.HEAT, inputs, cfg)
    if result.score != row.heat_score:  # the stored score must be reproducible
        log.error("heat_score_mismatch", stored=row.heat_score, recomputed=result.score)

    def v(code: str) -> float | None:
        x = values.get(code)
        return None if x is None else float(x)

    cal = calendars.crops[crop]
    stage, limit = cal.sensitive_stage.name, cal.heat_threshold_c
    variables: dict[str, dict[str, object]] = {
        "HEAT_DAYS": {"n": round(v("HEAT_DAYS") or 0, 1), "t": f"{limit:g}", "stage": stage},
        "HEAT_FREQ": {"p": round((v("HEAT_FREQ") or 0) * 100), "stage": stage},
        "HEAT_TREND": {"years": window, "stage": stage},
    }
    p = trend_p.get("HEAT_TREND")
    trend = v("HEAT_TREND")
    block = {
        "score": row.heat_score,
        "level": band_for(row.heat_score, cfg.bands).value,
        "resolution_km": HEAT_RESOLUTION_KM,
        "evidence": {
            "heat_limit_c": limit,
            "sensitive_stage": stage,
            "heat_days_per_season_mean": None
            if v("HEAT_DAYS") is None
            else round(v("HEAT_DAYS") or 0, 1),
            "hot_season_frequency": v("HEAT_FREQ"),
            "heat_days_trend_per_decade": None if trend is None else round(trend * 10, 1),
            "heat_days_trend_significant": p is not None and p < cfg.trend_significance_p,
            # ERA5-Land has no sea pixels: a coastal cell uses the nearest land pixel.
            "from_neighbouring_pixel": "substituted_from_px" in heat,
        },
        "reasons": [
            {"code": r.code, "text": r.text} for r in select_reasons(result, variables, cfg)
        ],
    }
    return block, result


def _unavailable(resolution: dict[str, float]) -> dict[str, Any]:
    return {"score": None, "level": None, "available": False, **resolution, "note": NOT_AVAILABLE}


@dataclass
class Assessment:
    """Everything a report says about risk: the three blocks, the summary and what follows."""

    blocks: dict[str, dict[str, Any]]
    summary: dict[str, Any]
    recommendation: dict[str, Any] | None
    notices: list[dict[str, str]]
    has_flood: bool


@dataclass
class ReportService:
    sessions: async_sessionmaker[AsyncSession]
    redis: Redis
    quota: QuotaCounter
    cipher: CoordinateCipher
    cfg: ModelConfig
    calendars: Calendars
    flood_stack: FloodStackReader | None = None
    _quantiles: dict[tuple[str, str, str, int], dict[str, list[float]]] = field(
        default_factory=dict
    )

    # --- create -----------------------------------------------------------------------

    async def create(
        self, principal: Principal, body: RiskReportIn, idempotency_key: str | None
    ) -> tuple[dict[str, Any], bool]:
        """Returns (response data, replayed)."""
        started = time.perf_counter()
        try:
            crop = Crop(body.crop_type.lower())
        except ValueError as exc:
            raise ProblemError(
                ErrorCode.UNSUPPORTED_CROP,
                f"Supported crops: {', '.join(c.value for c in Crop)}.",
                errors=[{"field": "crop_type", "message": "unsupported crop"}],
            ) from exc
        if body.historical_years not in self.cfg.historical_years_allowed:
            allowed = ", ".join(str(y) for y in self.cfg.historical_years_allowed)
            raise ProblemError(
                ErrorCode.VALIDATION_ERROR,
                f"historical_years must be one of: {allowed}.",
                errors=[{"field": "historical_years", "message": f"allowed: {allowed}"}],
            )
        if body.client_reference and (kind := find_pii(body.client_reference)):
            raise ProblemError(
                ErrorCode.PII_DETECTED,
                f"client_reference looks like it contains {kind}. Use your loan or application "
                "number, never a farmer's personal details.",
                errors=[{"field": "client_reference", "message": f"contains {kind}"}],
            )

        digest = request_hash(body)
        if idempotency_key:
            replay = await self._replay(principal, idempotency_key, digest)
            if replay is not None:
                return replay, True
            if not await self.redis.set(
                f"idem:{principal.org_id}:{idempotency_key}",
                "pending",
                ex=IDEMPOTENCY_LOCK_S,
                nx=True,
            ):
                raise ProblemError(
                    ErrorCode.IDEMPOTENCY_CONFLICT,
                    "A request with this Idempotency-Key is still being processed. Retry shortly.",
                )

        try:
            return await self._create(
                principal, body, crop, idempotency_key, digest, started
            ), False
        finally:
            if idempotency_key:
                await self.redis.delete(f"idem:{principal.org_id}:{idempotency_key}")

    async def _replay(self, principal: Principal, key: str, digest: bytes) -> dict[str, Any] | None:
        async with tenant_transaction(self.sessions, principal.org_id) as session:
            row = (
                await session.execute(
                    text(
                        "SELECT request_hash, payload FROM reports.risk_reports "
                        "WHERE idempotency_key = :k"
                    ),
                    {"k": key},
                )
            ).first()
        if row is None:
            return None
        if bytes(row.request_hash) != digest:
            raise ProblemError(
                ErrorCode.IDEMPOTENCY_CONFLICT,
                "This Idempotency-Key was already used with a different request body.",
            )
        payload: dict[str, Any] = row.payload
        return payload

    # --- assessment -------------------------------------------------------------------

    async def _flood_quantiles(
        self,
        session: AsyncSession,
        data_version: str,
        crop: Crop,
        bucket: PlantingBucket,
        window: int,
    ) -> dict[str, list[float]]:
        """National quantile tables for the flood indicators. A published version never
        changes, so they are cached for the life of the process."""
        key = (data_version, crop.value, bucket.value, window)
        if key not in self._quantiles:
            rows = await session.execute(
                text(
                    "SELECT indicator, quantiles FROM ref.percentile_tables WHERE data_version = :dv "
                    "AND crop_type = :crop AND planting_bucket = :b AND hist_window = :w "
                    "AND indicator = ANY(:codes)"
                ),
                {
                    "dv": data_version,
                    "crop": crop.value,
                    "b": bucket.value,
                    "w": window,
                    "codes": list(FLOOD_QUANTILE_CODES),
                },
            )
            self._quantiles[key] = {r.indicator: [float(x) for x in r.quantiles] for r in rows}
        return self._quantiles[key]

    async def _assess(
        self,
        session: AsyncSession,
        scores: Any,
        body: RiskReportIn,
        crop: Crop,
        bucket: PlantingBucket,
        gcal: Any,
        state: str,
        data_version: str,
    ) -> Assessment:
        cfg = self.cfg
        ind = (
            json.loads(scores.indicators)
            if isinstance(scores.indicators, str)
            else scores.indicators
        )
        drought_block, drought_result = _drought_block(scores, crop, body.historical_years, cfg)

        # Flood: the 30 m stack at the exact point, else the cell average.
        flood_block: dict[str, Any] | None = None
        flood_result: HazardResult | None = None
        point_level = False
        point = (
            await self.flood_stack.read(body.latitude, body.longitude) if self.flood_stack else None
        )
        if point is not None:
            quantiles = await self._flood_quantiles(
                session, data_version, crop, bucket, body.historical_years
            )
            if {"HAND", "DIST_RIVER", "GSW_OCC_500M"} <= set(quantiles):
                point = replace(point, rx5day_mm=ind["values"].get("RX5DAY"))
                flood_result = score_flood(point, quantiles, cfg)
                flood_block = _flood_point_block(point, flood_result, cfg)
                point_level = True
        if flood_block is None and scores.flood_cell_score is not None:
            flood_block, flood_result = _flood_block(scores, cfg)
        has_flood = flood_result is not None

        heat_block, heat_result = (
            _heat_block(scores, crop, body.historical_years, cfg, self.calendars)
            if scores.heat_score is not None
            else (None, None)
        )

        summary: dict[str, Any] = {
            "composite_score": None,
            "risk_level": None,
            "dominant_hazard": None,
            "confidence": None,
        }
        notices: list[dict[str, str]] = []
        recommendation: dict[str, Any] | None = None

        if flood_result is not None and heat_result is not None:
            comp = composite(flood_result, drought_result, heat_result, crop, cfg)
            summary.update(
                composite_score=comp.score,
                risk_level=comp.level.value,
                dominant_hazard=comp.dominant_hazard.value,
            )
            agreement = (
                json.loads(scores.confidence_parts)
                if isinstance(scores.confidence_parts, str)
                else scores.confidence_parts
            ).get("source_agreement")
            if agreement is None:
                notices.append(
                    {
                        "code": "CONFIDENCE_PENDING",
                        "text": "Confidence and the recommendation are not yet available: "
                        "they need the rainfall source-agreement check, which has not been published.",
                    }
                )
            else:
                missing = (
                    len(flood_result.missing)
                    + len(drought_result.missing)
                    + len(heat_result.missing)
                )
                conf = confidence(
                    ConfidenceParts(
                        resolution_factor=1.0
                        if point_level
                        else cfg.confidence.cell_flood_resolution_factor,
                        source_agreement=float(agreement),
                        record_completeness=1.0,  # CHIRPS and ERA5 are complete over Nigerian land
                        s1_seasons_observed=0,
                        missing_indicators=missing,
                    ),
                    cfg,
                )
                level = conf.level
                if not gcal.typical and level is ConfidenceLevel.HIGH:
                    level = ConfidenceLevel.MEDIUM  # methodology §10: atypical crops cap at Medium
                summary["confidence"] = {"score": conf.score, "level": level.value}
                rec = evaluate(
                    DEFAULT_RULES,
                    RiskFacts(
                        composite_score=comp.score,
                        flood_score=flood_result.score,
                        drought_score=drought_result.score,
                        heat_score=heat_result.score,
                        risk_level=comp.level,
                        confidence_level=level,
                        crop_type=crop,
                        state=state,
                        dominant_hazard=comp.dominant_hazard,
                    ),
                    DEFAULT_POLICY_VERSION,
                )
                recommendation = rec.model_dump()
                if level is ConfidenceLevel.LOW:
                    notices.append(
                        {"code": "DATA_LOW_CONFIDENCE", "text": render("DATA_LOW_CONFIDENCE", {})}
                    )
        else:
            absent = [
                name
                for name, present in (("flood", has_flood), ("heat", heat_result is not None))
                if not present
            ]
            notices.append(
                {
                    "code": "DATA_HAZARDS_PENDING",
                    "text": " and ".join(absent).capitalize()
                    + (" scores are" if len(absent) > 1 else " score is")
                    + " not yet available, so no composite score or recommendation is given.",
                }
            )

        if has_flood and not point_level:
            notices.append(
                {
                    "code": "FLOOD_CELL_AVERAGE",
                    "text": "The flood score describes the surrounding area "
                    "(about 5 km²), not the exact plot, and does not yet include "
                    "satellite flood history.",
                }
            )
        if flood_result is not None and "INUND_FREQ" in flood_result.missing and point_level:
            notices.append(
                {
                    "code": "DATA_INDICATOR_UNAVAILABLE",
                    "text": render("DATA_INDICATOR_UNAVAILABLE", {}),
                }
            )
        if not gcal.typical:
            notices.append({"code": "CROP_ATYPICAL_ZONE", "text": render("CROP_ATYPICAL_ZONE", {})})
        return Assessment(
            blocks={
                "flood_risk": flood_block or _unavailable({"resolution_m": POINT_RESOLUTION_M}),
                "drought_risk": drought_block,
                "heat_stress": heat_block or _unavailable({"resolution_km": HEAT_RESOLUTION_KM}),
            },
            summary=summary,
            recommendation=recommendation,
            notices=notices,
            has_flood=has_flood,
        )

    async def _locate(self, session: AsyncSession, lat: float, lng: float) -> Any:
        cell_id = h3.latlng_to_cell(lat, lng, H3_RESOLUTION)
        cell = (
            await session.execute(
                text(
                    "SELECT cell_id, state, lga, aez, is_border, is_lga_split FROM ref.grid_cells "
                    "WHERE cell_id = :c"
                ),
                {"c": cell_id},
            )
        ).first()
        outside = ProblemError(
            ErrorCode.LOCATION_OUT_OF_COVERAGE,
            "The location is outside the current coverage area (Nigeria).",
        )
        if cell is None:
            raise outside
        point = {"lat": lat, "lng": lng}
        if cell.is_border:
            inside = (
                await session.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM ref.admin_boundaries WHERE level = 'country' "
                        "AND ST_DWithin(geom, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, 1000))"
                    ),
                    point,
                )
            ).scalar_one()
            if not inside:
                raise outside
        state, lga = cell.state, cell.lga
        if cell.is_lga_split:
            hit = (
                await session.execute(
                    text(
                        "SELECT name, state FROM ref.admin_boundaries WHERE level = 'lga' "
                        "AND ST_Covers(geom, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography) LIMIT 1"
                    ),
                    point,
                )
            ).first()
            if hit is not None:
                lga, state = hit.name, hit.state or state
        return cell, state, lga

    async def _create(
        self,
        principal: Principal,
        body: RiskReportIn,
        crop: Crop,
        idempotency_key: str | None,
        digest: bytes,
        started: float,
    ) -> dict[str, Any]:
        report_id = new_id(IdPrefix.REPORT)
        async with tenant_transaction(self.sessions, principal.org_id) as session:
            versions = (
                await session.execute(
                    text("SELECT active_model_version, active_data_version FROM ref.system_config")
                )
            ).first()
            if versions is None:
                raise ProblemError(
                    ErrorCode.SERVICE_UNAVAILABLE, "No data version is published yet."
                )
            cell, state, lga = await self._locate(session, body.latitude, body.longitude)
            zone = Zone(cell.aez)

            season_start = body.season_start or next_main_start(
                self.calendars, crop, zone, datetime.now(UTC).date()
            )
            try:
                match = resolve_bucket(self.calendars, crop, zone, season_start)
            except SeasonOutOfRangeError as exc:
                raise ProblemError(
                    ErrorCode.VALIDATION_ERROR,
                    str(exc),
                    errors=[
                        {"field": "season_start", "message": "no planting window near this date"}
                    ],
                ) from exc
            window = season_window(
                self.calendars, crop, zone, match.bucket, match.nominal_start.year
            )

            scores = (
                await session.execute(
                    text(
                        "SELECT drought_score, heat_score, flood_cell_score, indicators, confidence_parts "
                        "FROM ref.cell_scores WHERE data_version = :dv AND cell_id = :c "
                        "AND crop_type = :crop AND planting_bucket = :b AND hist_window = :w"
                    ),
                    {
                        "dv": versions.active_data_version,
                        "c": cell.cell_id,
                        "crop": crop.value,
                        "b": match.bucket.value,
                        "w": body.historical_years,
                    },
                )
            ).first()
            if scores is None:
                raise ProblemError(
                    ErrorCode.SEASON_NOT_AVAILABLE,
                    f"Scores for {crop.value} ({match.bucket.value} planting, "
                    f"{body.historical_years} years) are not published yet.",
                )

            repeat = (
                await session.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM reports.risk_reports WHERE cell_id = :c "
                        "AND crop_type = :crop AND agri_year = :y AND planting_bucket = :b "
                        "AND livemode AND deleted_at IS NULL)"
                    ),
                    {
                        "c": cell.cell_id,
                        "crop": crop.value,
                        "y": season_start.year,
                        "b": match.bucket.value,
                    },
                )
            ).scalar_one() and principal.livemode

            gcal = self.calendars.calendar_for(crop, zone)
            assessment = await self._assess(
                session,
                scores,
                body,
                crop,
                match.bucket,
                gcal,
                state,
                versions.active_data_version,
            )
            summary, notices = assessment.summary, assessment.notices
            has_flood = assessment.has_flood

            created_at = datetime.now(UTC)
            data: dict[str, Any] = {
                "report_id": report_id,
                "client_reference": body.client_reference,
                "created_at": created_at.isoformat().replace("+00:00", "Z"),
                "livemode": principal.livemode,
                "location": {
                    "latitude": round(body.latitude, 3),
                    "longitude": round(body.longitude, 3),
                    "h3_cell": cell.cell_id,
                    "state": state,
                    "lga": lga,
                    "agro_ecological_zone": zone.value,
                    "country": "NG",
                },
                "crop": {
                    "type": crop.value,
                    "planting_bucket": match.bucket.value,
                    "season_window": {
                        "start": window.start.isoformat(),
                        "end": window.end.isoformat(),
                    },
                    "sensitive_stage": {
                        "name": self.calendars.crops[crop].sensitive_stage.name,
                        "start": window.stage_start.isoformat(),
                        "end": window.stage_end.isoformat(),
                    },
                },
                "risk_summary": summary,
                "breakdown": {
                    **assessment.blocks,
                },
                "seasonal_outlook": None,
                "recommendation": assessment.recommendation,
                "notices": notices,
                "metadata": {
                    "model_version": versions.active_model_version,
                    "data_version": versions.active_data_version,
                    "historical_years": body.historical_years,
                    "data_sources": DATA_SOURCES + (FLOOD_SOURCES if has_flood else []),
                },
            }

            if principal.livemode:
                # Read the plan here: users' sessions carry no plan, and keys' may be cached.
                org = (
                    await session.execute(
                        text("SELECT plan, monthly_quota FROM tenant.organizations WHERE id = :o"),
                        {"o": principal.org_id},
                    )
                ).one()
                quota = plan_limits(org.plan, org.monthly_quota)[1]
                if not await self.quota.consume(principal.org_id, quota):
                    raise ProblemError(
                        ErrorCode.QUOTA_EXCEEDED,
                        "Your organization has used this month's report quota.",
                    )
            try:
                await self._persist(
                    session,
                    principal,
                    body,
                    crop,
                    report_id,
                    cell,
                    state,
                    lga,
                    season_start,
                    match.bucket,
                    versions,
                    data,
                    idempotency_key,
                    digest,
                    repeat,
                )
            except BaseException:
                if principal.livemode:
                    await self.quota.release(principal.org_id)
                raise

        # The caller gets full precision; the stored payload keeps 3 decimals only.
        response: dict[str, Any] = json.loads(json.dumps(data))
        response["location"]["latitude"] = body.latitude
        response["location"]["longitude"] = body.longitude
        response["metadata"]["processing_ms"] = round((time.perf_counter() - started) * 1000)
        log.info(
            "report.created",
            report_id=report_id,
            org_id=principal.org_id,
            livemode=principal.livemode,
        )
        return response

    async def _persist(
        self,
        session: AsyncSession,
        principal: Principal,
        body: RiskReportIn,
        crop: Crop,
        report_id: str,
        cell: Any,
        state: str,
        lga: str,
        season_start: date,
        bucket: PlantingBucket,
        versions: Any,
        data: dict[str, Any],
        idempotency_key: str | None,
        digest: bytes,
        repeat: bool,
    ) -> None:
        # Off the event loop: with KMS this is a network call.
        sealed = await asyncio.to_thread(
            self.cipher.seal, principal.org_id, report_id, body.latitude, body.longitude
        )
        retention = (
            await session.execute(
                text("SELECT coord_retention_days FROM tenant.organizations WHERE id = :o"),
                {"o": principal.org_id},
            )
        ).scalar_one()
        try:
            await session.execute(
                text(
                    "INSERT INTO reports.risk_reports (id, org_id, livemode, created_by_key, created_by_user, "
                    "client_reference, cell_id, state, lga, crop_type, season_start, planting_bucket, "
                    "agri_year, hist_window, model_version, data_version, is_repeat_cell, "
                    "composite_score, risk_level, confidence, policy_version, idempotency_key, request_hash, "
                    "payload) VALUES (:id, :o, :live, :key, :user, :ref, "
                    ":cell, :state, :lga, :crop, :season, :bucket, :year, :window, :mv, :dv, :repeat, "
                    ":comp, :level, :conf, :policy, :idem, :hash, CAST(:payload AS jsonb))"
                ),
                {
                    "id": report_id,
                    "o": principal.org_id,
                    "live": principal.livemode,
                    "key": principal.key_id,
                    "user": principal.user_id,
                    "ref": body.client_reference,
                    "cell": cell.cell_id,
                    "state": state,
                    "lga": lga,
                    "crop": crop.value,
                    "season": season_start,
                    "bucket": bucket.value,
                    "year": season_start.year,
                    "window": body.historical_years,
                    "mv": versions.active_model_version,
                    "dv": versions.active_data_version,
                    "repeat": repeat,
                    "comp": data["risk_summary"]["composite_score"],
                    "level": data["risk_summary"]["risk_level"],
                    "conf": (data["risk_summary"]["confidence"] or {}).get("score"),
                    "policy": (data["recommendation"] or {}).get("policy_version"),
                    "idem": idempotency_key,
                    "hash": digest,
                    "payload": json.dumps(data),
                },
            )
        except IntegrityError as exc:
            if "risk_reports_idempotency_idx" in str(exc.orig):
                raise ProblemError(
                    ErrorCode.IDEMPOTENCY_CONFLICT,
                    "This Idempotency-Key was used by a concurrent request.",
                ) from exc
            raise
        await session.execute(
            text(
                "INSERT INTO reports.report_requests (report_id, org_id, coords_enc, dek_enc, key_ref, purge_after) "
                "VALUES (:id, :o, :c, :d, :k, :purge)"
            ),
            {
                "id": report_id,
                "o": principal.org_id,
                "c": sealed.coords_enc,
                "d": sealed.dek_enc,
                "k": sealed.key_ref,
                "purge": datetime.now(UTC) + timedelta(days=int(retention)),
            },
        )
        event = (
            "report_sandbox"
            if not principal.livemode
            else "report_repeat_cell"
            if repeat
            else "report_standard"
        )
        await session.execute(
            text(
                "INSERT INTO billing.usage_events (org_id, report_id, api_key_id, event_type, unit_price_kobo, "
                "idempotency_ref) VALUES (:o, :id, :key, :e, :price, :id)"
            ),
            {
                "o": principal.org_id,
                "id": report_id,
                "key": principal.key_id,
                "e": event,
                "price": UNIT_PRICE_KOBO,
            },
        )

    # --- read -------------------------------------------------------------------------

    async def get(self, principal: Principal, report_id: str) -> dict[str, Any]:
        async with tenant_transaction(self.sessions, principal.org_id) as session:
            row = (
                await session.execute(
                    text(
                        "SELECT payload, livemode, deleted_at FROM reports.risk_reports WHERE id = :id"
                    ),
                    {"id": report_id},
                )
            ).first()
        # A test key sees test reports only, and a live key live ones (ADR-007).
        if row is None or (principal.key_id is not None and row.livemode != principal.livemode):
            raise ProblemError(ErrorCode.NOT_FOUND, "No such report in this organization.")
        if row.deleted_at is not None:
            raise ProblemError(
                ErrorCode.GONE, "This report was deleted at the data controller's request."
            )
        payload: dict[str, Any] = row.payload
        return payload

    async def list(
        self,
        principal: Principal,
        *,
        limit: int,
        cursor: str | None,
        crop_type: str | None,
        client_reference: str | None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        params: dict[str, Any] = {
            "live": principal.livemode,
            "limit": limit + 1,
            "crop": crop_type,
            "ref": client_reference,
            "c_at": None,
            "c_id": None,
        }
        if cursor:
            try:
                created, _, last_id = (
                    base64.urlsafe_b64decode(cursor.encode()).decode().partition("|")
                )
                params["c_at"] = datetime.fromisoformat(created)
                params["c_id"] = last_id
            except ValueError as exc:
                raise ProblemError(ErrorCode.VALIDATION_ERROR, "Invalid cursor.") from exc
        async with tenant_transaction(self.sessions, principal.org_id) as session:
            rows = (
                await session.execute(
                    text(
                        "SELECT id, client_reference, created_at, crop_type, planting_bucket, cell_id, "
                        "state, lga, composite_score, risk_level, "
                        "payload->'breakdown'->'drought_risk'->>'score' AS drought_score, "
                        "payload->'breakdown'->'flood_risk'->>'score' AS flood_score, "
                        "payload->'breakdown'->'heat_stress'->>'score' AS heat_score, "
                        "payload->'risk_summary'->>'dominant_hazard' AS dominant_hazard, "
                        "payload->'risk_summary'->'confidence'->>'level' AS confidence_level "
                        "FROM reports.risk_reports "
                        "WHERE deleted_at IS NULL AND livemode = :live "
                        "AND (CAST(:crop AS text) IS NULL OR crop_type = :crop) "
                        "AND (CAST(:ref AS text) IS NULL OR client_reference = :ref) "
                        "AND (CAST(:c_at AS timestamptz) IS NULL OR (created_at, id) < (:c_at, :c_id)) "
                        "ORDER BY created_at DESC, id DESC LIMIT :limit"
                    ),
                    params,
                )
            ).all()
        items = [
            {
                "report_id": r.id,
                "client_reference": r.client_reference,
                "created_at": r.created_at.isoformat().replace("+00:00", "Z"),
                "crop_type": r.crop_type,
                "planting_bucket": r.planting_bucket,
                "h3_cell": r.cell_id,
                "state": r.state,
                "lga": r.lga,
                "composite_score": r.composite_score,
                "risk_level": r.risk_level,
                "drought_score": None if r.drought_score is None else int(r.drought_score),
                "flood_score": None if r.flood_score is None else int(r.flood_score),
                "heat_score": None if r.heat_score is None else int(r.heat_score),
                "dominant_hazard": r.dominant_hazard,
                "confidence_level": r.confidence_level,
            }
            for r in rows[:limit]
        ]
        next_cursor = None
        if len(rows) > limit:
            last = rows[limit - 1]
            # Opaque and URL-safe: the timestamp's "+00:00" would otherwise break in a query string.
            next_cursor = base64.urlsafe_b64encode(
                f"{last.created_at.isoformat()}|{last.id}".encode()
            ).decode()
        return items, next_cursor
