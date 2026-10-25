from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class RiskReportIn(BaseModel):
    """TRD §20.3. Privacy mode (h3_cell) and the seasonal outlook are not available yet."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    latitude: Latitude
    longitude: Longitude
    crop_type: str = Field(min_length=1, max_length=40)  # checked in the service: unsupported_crop
    season_start: date | None = None
    historical_years: int = Field(default=30, ge=10, le=30)
    include_seasonal_outlook: bool = False
    client_reference: str | None = Field(default=None, max_length=64)

    @field_validator("latitude", "longitude")
    @classmethod
    def _max_6_decimals(cls, value: float) -> float:
        if round(value, 6) != value:
            raise ValueError("use at most 6 decimal places")
        return value
