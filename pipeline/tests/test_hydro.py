"""Hydrology on small hand-built terrains with known answers."""

import numpy as np
import pytest

from terratrix_pipeline import hydro

DY, DX = 30.0, np.full(64, 30.0)


def _valley(n: int = 21) -> np.ndarray:
    """A V-shaped valley along the middle column, sloping down towards the south edge."""
    y, x = np.mgrid[0:n, 0:n]
    return (np.abs(x - n // 2) * 1.0 + (n - y) * 0.1 + 10).astype(np.float64)


def test_fill_removes_pits_and_flats() -> None:
    dem = np.full((7, 7), 10.0)
    dem[3, 3] = 5.0  # a pit
    filled = hydro.fill_depressions(dem)
    assert filled[3, 3] > 10.0  # raised to drain
    fdir = hydro.flow_directions(filled, 30.0, np.full(7, 30.0))
    interior = fdir[1:-1, 1:-1]
    assert (interior >= 0).all()  # no interior cell is stuck
    acc, order = hydro.accumulation(fdir)
    assert order.size == 49  # no cycles: every cell gets an order
    assert acc.max() <= 49


def test_fill_keeps_nodata() -> None:
    dem = _valley(7)
    dem[0, 0] = np.nan
    filled = hydro.fill_depressions(dem)
    assert np.isnan(filled[0, 0])
    assert np.isfinite(filled[1:, 1:]).all()


def test_valley_flow_accumulation_and_hand() -> None:
    dem = _valley()
    filled = hydro.fill_depressions(dem)
    fdir = hydro.flow_directions(filled, DY, DX[:21])
    acc, order = hydro.accumulation(fdir)
    # Everything drains into the valley column, which leaves at the south edge.
    assert acc[20, 10] == pytest.approx(acc.max())
    streams = acc >= 15
    assert streams[:, 10][10:].all()
    h = hydro.hand(filled, fdir, streams, order)
    assert h[15, 10] == pytest.approx(0.0)
    # 4 columns from the valley: about 4 m up the valley side (filled surface).
    assert h[15, 14] == pytest.approx(4.0, abs=0.2)
    assert np.nanmin(h) >= -1e-9


def test_hand_nan_where_no_stream_is_reached() -> None:
    dem = _valley()
    filled = hydro.fill_depressions(dem)
    fdir = hydro.flow_directions(filled, DY, DX[:21])
    _, order = hydro.accumulation(fdir)
    h = hydro.hand(filled, fdir, np.zeros(dem.shape, dtype=bool), order)
    assert np.isnan(h).all()


def test_flow_prefers_true_steepest_slope_on_anisotropic_grid() -> None:
    # Same 1 m drop east and south, but east pixels are only 15 m wide: east is steeper.
    dem = np.array([[5.0, 5.0, 5.0], [5.0, 3.0, 2.0], [5.0, 2.0, 5.0]])
    fdir = hydro.flow_directions(dem, 30.0, np.array([15.0, 15.0, 15.0]))
    assert fdir[1, 1] == 0  # east


def test_strahler_order_of_a_y_junction() -> None:
    # Two tributaries (order 1) join into a trunk (order 2) that leaves at the south edge.
    n = 21
    dem = np.full((n, n), 50.0)
    for r in range(10, n):
        dem[r, 10] = 30.0 - r * 0.5  # trunk, column 10, from the junction at row 10
    for r in range(0, 10):
        dem[r, 10 - (10 - r)] = 40.0 - r * 0.5  # left tributary, diagonal into (10, 10)
        dem[r, 10 + (10 - r)] = 40.0 - r * 0.5  # right tributary
    filled = hydro.fill_depressions(dem)
    fdir = hydro.flow_directions(filled, DY, DX[:n])
    _, order = hydro.accumulation(fdir)
    streams = np.zeros((n, n), dtype=bool)
    streams[10:, 10] = True
    for r in range(0, 10):
        streams[r, 10 - (10 - r)] = streams[r, 10 + (10 - r)] = True
    so = hydro.strahler(fdir, streams, order)
    assert so[5, 5] == 1
    assert so[5, 15] == 1
    assert so[15, 10] == 2
    assert so.max() == 2


def test_pixel_size() -> None:
    dy, dx = hydro.pixel_size_m([0.0, 60.0], 1 / 3600, 1 / 3600)
    assert dy == pytest.approx(30.92, abs=0.01)
    assert dx[0] == pytest.approx(30.92, abs=0.01)
    assert dx[1] == pytest.approx(15.46, abs=0.01)


def test_flood_block_layers_and_packing(monkeypatch: pytest.MonkeyPatch) -> None:
    from terratrix_pipeline.compute import flood
    from terratrix_scoring.flood import ELEV_OFFSET, NODATA

    monkeypatch.setattr("terratrix_pipeline.compute.flood.STREAM_AREA_KM2", 0.01)
    dem = _valley()
    gsw = np.zeros_like(dem)
    gsw[10, 10] = 80.0
    lat = np.full(21, 7.0)
    layers = flood.block_layers(dem, gsw, lat)
    assert np.nanmin(layers["HAND"]) >= 0.0
    assert layers["GSW_OCC_500M"][12, 12] == 80.0  # inside the 17-pixel focal window
    packed = flood._pack(dem, layers)
    assert packed.dtype == np.uint16
    assert packed.shape == (6, 21, 21)
    assert packed[0, 0, 0] == round(dem[0, 0]) + ELEV_OFFSET
    assert (packed[4] == NODATA).all()  # INUND_FREQ waits for Sentinel-1
    nodata_dem = dem.copy()
    nodata_dem[0, 0] = np.nan
    assert flood._pack(nodata_dem, flood.block_layers(nodata_dem, gsw, lat))[1, 0, 0] == NODATA


def test_terrain_tile_names() -> None:
    from terratrix_pipeline.ingest import terrain
    from terratrix_pipeline.regions import BBox

    assert terrain.dem_tile_name(7, 6) == "Copernicus_DSM_COG_10_N07_00_E006_00_DEM"
    assert terrain.gsw_tile_name(7.5, 6.5) == "occurrence_0E_10Nv1_4_2021"
    assert terrain.dem_tiles(BBox(6.0, 7.0, 8.0, 8.0)) == [(7, 6), (7, 7)]


def test_download_retries_dropped_connections(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import httpx

    from terratrix_pipeline.ingest import terrain

    monkeypatch.setattr(terrain.time, "sleep", lambda _s: None)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.RemoteProtocolError("Server disconnected", request=request)
        return httpx.Response(200, content=b"tile")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        path = terrain._download(client, "https://x/t.tif", tmp_path / "t.tif")
    assert path is not None
    assert path.read_bytes() == b"tile"
    assert calls["n"] == 3

    def missing(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(missing)) as client:
        assert terrain._download(client, "https://x/o.tif", tmp_path / "o.tif") is None


def test_block_grid_matches_glo30_tile_bounds() -> None:
    """Bounds of Copernicus_DSM_COG_10_N06_00_E009_00_DEM, read from the tile itself."""
    from terratrix_pipeline.compute import flood

    west, north = flood.block_origin(6, 9)
    assert west == pytest.approx(8.99986111111111, abs=1e-12)
    assert north == pytest.approx(7.00013888888889, abs=1e-12)
    east_neighbour_west, _ = flood.block_origin(6, 10)
    assert east_neighbour_west == pytest.approx(west + 1.0)  # tiles abut with no gap


def _tile(path, west: float, north: float, fill: int, size: int = 64) -> None:  # type: ignore[no-untyped-def]
    import rasterio
    from rasterio.transform import from_origin

    px = 1 / 3600
    data = np.stack([np.full((size, size), fill + b, dtype=np.uint16) for b in range(6)])
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=size,
        height=size,
        count=6,
        dtype="uint16",
        crs="EPSG:4326",
        transform=from_origin(west, north, px, px),
        nodata=65535,
    ) as dst:
        dst.write(data)


def test_flood_stack_mosaics_tiles_into_one_cog(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import rasterio

    from terratrix_pipeline.compute import flood_stack

    px, size = 1 / 3600, 64
    _tile(tmp_path / "a.tif", 9.0, 7.0, 100, size)
    _tile(tmp_path / "b.tif", 9.0 + size * px, 7.0, 200, size)  # east neighbour
    _tile(tmp_path / "c.tif", 9.0, 7.0 - size * px, 300, size)  # south neighbour
    out = flood_stack.assemble(sorted(tmp_path.glob("?.tif")), tmp_path / "stack.tif")
    with rasterio.open(out) as src:
        assert (src.width, src.height, src.count) == (2 * size, 2 * size, 6)
        assert src.dtypes[0] == "uint16"
        assert src.nodata == 65535
        assert src.descriptions[1] == "HAND"
        assert src.profile["interleave"] == "pixel"
        a = src.read(window=((0, size), (0, size)))
        b = src.read(window=((0, size), (size, 2 * size)))
        c = src.read(window=((size, 2 * size), (0, size)))
        gap = src.read(window=((size, 2 * size), (size, 2 * size)))
    assert (a[2] == 102).all()
    assert (b[0] == 200).all()
    assert (c[5] == 305).all()
    assert (gap == 65535).all()  # no tile there: nodata


def test_flood_stack_rejects_misaligned_tiles(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from terratrix_pipeline.compute import flood_stack

    px = 1 / 3600
    _tile(tmp_path / "a.tif", 9.0, 7.0, 1)
    _tile(tmp_path / "b.tif", 9.0 + 64.5 * px, 7.0, 2)  # half a pixel off
    with pytest.raises(ValueError, match="same grid"):
        flood_stack.build_vrt(sorted(tmp_path.glob("?.tif")), tmp_path / "x.vrt")
