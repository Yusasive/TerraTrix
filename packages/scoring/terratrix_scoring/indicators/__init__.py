"""Climate indicators (TRD §17.2, ARCHITECTURE §8.5): pure numpy, vectorized.

Time runs along the last axis; any leading axes (pixels, crops, buckets) are
broadcast, so the pipeline computes a whole block of pixels per call.

Not imported by `terratrix_scoring` itself: the API reads precomputed
indicators and never needs these functions at request time.
"""

from terratrix_scoring.indicators.heat import aggregate_heat, heat_indicators, hot_days
from terratrix_scoring.indicators.rainfall import (
    aggregate_rainfall,
    dry_spell_count,
    max_dry_run,
    max_n_day_total,
    onset_day,
    onset_sd,
    rainfall_indicators,
    season_values,
    seasonal_total,
    share_at_or_below,
    spi,
    spi_pooled,
)
from terratrix_scoring.indicators.trend import Trend, mann_kendall_p, sens_slope, trend

__all__ = [
    "Trend",
    "aggregate_heat",
    "aggregate_rainfall",
    "dry_spell_count",
    "heat_indicators",
    "hot_days",
    "mann_kendall_p",
    "max_dry_run",
    "max_n_day_total",
    "onset_day",
    "onset_sd",
    "rainfall_indicators",
    "season_values",
    "seasonal_total",
    "sens_slope",
    "share_at_or_below",
    "spi",
    "spi_pooled",
    "trend",
]
