from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from terratrix_scoring import Crop


class HealthOut(BaseModel):
    status: Literal["ok"]
    service: str
    release: str
    model_version: str


class CropOut(BaseModel):
    type: Crop
    composite_weights: dict[str, float]


class CropsOut(BaseModel):
    model_version: str
    crops: list[CropOut]


class CoverageOut(BaseModel):
    countries: list[str]
    model_version: str
    data_version: str | None
    historical_years_allowed: list[int]
