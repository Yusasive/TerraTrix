"""Point reads of the flood stack COG (ARCHITECTURE §8.6, ADR-005).

One 1 x 1 window read returns all six bands of the pixel at the farm's coordinates. The
COG is pixel-interleaved with 512 px tiles, so that is one tile fetch.

Rasterio datasets are not safe to share between threads, so each worker thread keeps its
own handle. Reads run in the default thread pool to keep the event loop free. A missing,
unreadable or empty point returns None and the caller falls back to the cell average.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any

import rasterio
import structlog
from rasterio.windows import Window

from terratrix_scoring import FloodPoint, decode_pixel
from terratrix_scoring.flood import NODATA

log = structlog.get_logger(__name__)


class FloodStackReader:
    def __init__(self, path: str) -> None:
        self.path = path
        self._local = threading.local()

    def _dataset(self) -> Any:
        ds = getattr(self._local, "ds", None)
        if ds is None:
            ds = rasterio.open(self.path)
            self._local.ds = ds
        return ds

    def _read(self, lat: float, lng: float) -> list[int] | None:
        ds = self._dataset()
        row, col = ds.index(lng, lat)
        if not (0 <= row < ds.height and 0 <= col < ds.width):
            return None
        values = ds.read(window=Window(col, row, 1, 1))[:, 0, 0]
        return [int(v) for v in values]

    def read_sync(self, lat: float, lng: float) -> FloodPoint | None:
        """The stack at a point, or None if the point has no land data or the read fails."""
        try:
            raw = self._read(lat, lng)
        except Exception:
            # Alarm condition (ARCHITECTURE §20): the report still works from the cell average.
            self._local.ds = None
            log.error("flood_stack_unreadable", path=self.path, exc_info=True)
            return None
        if raw is None or (raw[1] == NODATA and raw[2] == NODATA and raw[3] == NODATA):
            return None
        return decode_pixel(raw)

    async def read(self, lat: float, lng: float) -> FloodPoint | None:
        return await asyncio.to_thread(self.read_sync, lat, lng)
