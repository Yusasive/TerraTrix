"""Processing regions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BBox:
    """Geographic bounding box in degrees (WGS84)."""

    west: float
    south: float
    east: float
    north: float


# Nigeria (about 2.7E to 14.7E, 4.3N to 13.9N) plus a 0.25 degree buffer so border
# cells and their neighbours are covered (the H3 grid includes a 1 km buffer).
NIGERIA = BBox(west=2.4, south=4.0, east=15.0, north=14.2)
