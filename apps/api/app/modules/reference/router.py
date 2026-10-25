"""Public reference endpoints: health, crops, coverage (TRD §20.2)."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.modules.access.router import Caller
from app.modules.reference.schemas import CoverageOut, CropOut, CropsOut, HealthOut
from terratrix_scoring import load_config

router = APIRouter(prefix="/api/v1", tags=["reference"])


@router.get("/health", response_model=HealthOut)
async def health() -> HealthOut:
    """Liveness and version. Does not touch dependencies, so it stays cheap for the ALB."""
    settings = get_settings()
    return HealthOut(
        status="ok",
        service=settings.service_name,
        release=settings.release,
        model_version=settings.default_model_version,
    )


@router.get("/crops", response_model=CropsOut)
async def crops(_: Caller) -> CropsOut:
    """Requires an API key or a signed-in user (TRD §20.2)."""
    # Crop calendars by zone are added once calendars/v1.0.yaml lands (M0-D1).
    cfg = load_config(get_settings().default_model_version)
    return CropsOut(
        model_version=cfg.model_version,
        crops=[
            CropOut(type=crop, composite_weights={h.value: w for h, w in weights.items()})
            for crop, weights in cfg.composite.crop_weights.items()
        ],
    )


@router.get("/coverage", response_model=CoverageOut)
async def coverage() -> CoverageOut:
    # data_version comes from ref.system_config after the first pipeline publish (M1-A5).
    cfg = load_config(get_settings().default_model_version)
    return CoverageOut(
        countries=["NG"],
        model_version=cfg.model_version,
        data_version=None,
        historical_years_allowed=list(cfg.historical_years_allowed),
    )
