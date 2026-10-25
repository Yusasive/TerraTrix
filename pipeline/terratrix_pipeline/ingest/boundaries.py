"""Nigeria administrative boundaries: country, 37 states (incl. FCT), 774 LGAs.

Source: geoBoundaries gbOpen NGA, from GRID3 (2022), CC BY 4.0. The simplified
geometries are used for the cell index; they are pinned to a release commit so
a re-run gets the same shapes.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import httpx
import shapely
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

log = logging.getLogger(__name__)

RELEASE = "9469f09"
SOURCE = "geoBoundaries gbOpen NGA (GRID3 2022), CC BY 4.0"
URLS = {
    level: f"https://github.com/wmgeolab/geoBoundaries/raw/{RELEASE}/releaseData/gbOpen/NGA/{level}/"
    f"geoBoundaries-NGA-{level}_simplified.geojson"
    for level in ("ADM0", "ADM1", "ADM2")
}


@dataclass(frozen=True)
class Area:
    name: str
    state: str | None
    geometry: BaseGeometry


@dataclass(frozen=True)
class Boundaries:
    country: BaseGeometry
    states: list[Area]
    lgas: list[Area]
    checksums: dict[str, str]


def download(out_dir: Path, *, timeout: float = 120.0) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for level, url in URLS.items():
            path = out_dir / f"NGA_{level}.geojson"
            if not path.exists():
                log.info("downloading %s", level)
                resp = client.get(url)
                resp.raise_for_status()
                tmp = path.with_suffix(".part")
                tmp.write_bytes(resp.content)
                tmp.rename(path)
            paths[level] = path
    return paths


def _features(path: Path) -> list[tuple[str, BaseGeometry]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for feature in data["features"]:
        geom = shapely.make_valid(shape(feature["geometry"]))
        out.append((str(feature["properties"]["shapeName"]), geom))
    return out


def load(directory: Path) -> Boundaries:
    paths = {level: directory / f"NGA_{level}.geojson" for level in URLS}
    checksums = {lvl: hashlib.sha256(p.read_bytes()).hexdigest() for lvl, p in paths.items()}
    country = shapely.union_all([g for _, g in _features(paths["ADM0"])])
    states = [Area(name, None, geom) for name, geom in _features(paths["ADM1"])]

    # ADM2 carries no state attribute: take the state containing most of each LGA.
    tree = shapely.STRtree([s.geometry for s in states])
    lgas = []
    for name, geom in _features(paths["ADM2"]):
        point = geom.representative_point()
        hits = tree.query(point, predicate="within")
        if len(hits) == 0:
            hits = [int(tree.query_nearest(point)[0])]
        lgas.append(Area(name, states[int(hits[0])].name, geom))
    log.info("boundaries: %d states, %d LGAs", len(states), len(lgas))
    return Boundaries(country=country, states=states, lgas=lgas, checksums=checksums)
