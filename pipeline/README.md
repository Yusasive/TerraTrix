# TerraTrix pipeline

Offline jobs that turn open climate and terrain data into indicator and score tables
(ARCHITECTURE §8). Each stage runs locally on a laptop and later as an ECS task.

## Stages available

| Command | What it does | Output |
|---|---|---|
| `uv run tt-pipeline ingest-chirps --years 1996-2025` | Downloads CHIRPS v2.0 daily rainfall (Africa, 0.05°) and keeps only Nigeria plus a 0.25° buffer | `data/raw/chirps/chirps_v2.0_<year>.nc`, about 16 MB per year (205 × 253 pixels) |
| `uv run tt-pipeline ingest-era5land --years 1996-2025` | Requests ERA5-Land daily maximum 2 m temperature (UTC+01:00) from the CDS, one year per request, **one request at a time** (the CDS rejects more queued requests for this dataset); about 2 hours per year in the queue; failed years are reported at the end and can be re-run | `data/raw/era5land_tmax/era5land_tmax_<year>.nc` (0.1°, 103 × 127 pixels) |
| `uv run tt-pipeline ingest-era5-precip --years 1996-2025` | Requests ERA5 (single levels, 0.25°) daily total precipitation from the CDS, UTC days, one request at a time, for the CHIRPS source-agreement check in the confidence score (methodology R20). Same `~/.cdsapirc` as Tmax; a separate CDS dataset, so it can run alongside it | `data/raw/era5_precip/era5_precip_<year>.nc` (mm per day) |
| `uv run tt-pipeline compute-agreement --years 1996-2025 --rainfall data/derived/indicators/maize_MAIN_30y_rainfall.nc` | Per CHIRPS pixel, the Pearson correlation (limited to 0 to 1) between CHIRPS and ERA5 seasonal rainfall over the same growing windows, placed by the rainfall run's onsets; about 25 seconds for Nigeria. Publish it with `publish --agreement` | `data/derived/indicators/<crop>_<bucket>_<n>y_agreement.nc` |
| `uv run tt-pipeline build-aez` | Agro-ecological zone of every CHIRPS pixel from the rainfall growing period (methodology §4.1), checked against the QA reference zones | `data/derived/aez/aez_v1.0.nc`, `.png` map, `_reference.txt` agreement report |
| `uv run tt-pipeline compute-rainfall --years 1996-2025` | Rainfall indicators for maize MAIN (or `--crop`, `--bucket`) at every CHIRPS pixel, windows moved by each year's onset; keeps per-year onsets | `data/derived/indicators/<crop>_<bucket>_<n>y_rainfall.nc` + maps, distributions, summary |
| `uv run tt-pipeline compute-heat --years 1996-2025 --rainfall data/derived/indicators/maize_MAIN_30y_rainfall.nc` | Heat indicators at every ERA5-Land pixel over the crop's sensitive stage, using the rainfall run's onsets; plus R14 diagnostics (stage mean Tmax, days > 33 °C) | `data/derived/indicators/<crop>_<bucket>_<n>y_heat.nc` + maps, distributions, summary |
| `uv run tt-pipeline build-cells` | H3 res-7 cell index (≈193k cells, Nigeria + 1 km): state, LGA, AEZ, CHIRPS/ERA5 pixel, border and LGA-split flags. Downloads boundaries first if missing: run `boundaries.download` (see below) | `data/derived/cells/cells_res7.csv.gz` |
| `uv run tt-pipeline ingest-worldcover` | Downloads ESA WorldCover 10 m 2021 land-cover tiles for Nigeria (20 tiles of 3°, about 2 GB; CC-BY 4.0) | `data/raw/worldcover/*_Map.tif` |
| `uv run tt-pipeline compute-cropland` | Cropland fraction (class 40) of every H3 cell, from 343 sample points per cell. Pass the result to `publish --cropland`: only cells with at least 5% cropland set the national percentile scale, and every cell is still scored | `data/derived/cells/cropland_res7.csv.gz` |
| `uv run tt-pipeline ingest-terrain [--bbox W S E N]` | Downloads Copernicus DEM GLO-30 (1° COG tiles, AWS open data) and JRC GSW occurrence tiles for Nigeria or the box; ocean tiles are skipped | `data/raw/terrain/{dem,gsw}/*.tif` (about 300 MB for a 2° × 2° box) |
| `uv run tt-pipeline compute-flood [--bbox W S E N] [--buffer 0.1]` | Fills depressions, D8 flow, accumulation (1 km² channel head), HAND, Strahler ≥ 4 distance, 500 m focal-max GSW, per 1° block with a buffer | `data/derived/flood/flood_<lat>_<lon>.tif`: 6 bands ELEV (+32768), HAND (dm), DIST_RIVER (10 m), GSW_OCC_500M, INUND_FREQ (nodata), S1_COVERAGE, uint16, nodata 65535 |
| `uv run tt-pipeline build-flood-stack` | Mosaics the flood tiles into one multi-band COG (pixel-interleaved, ZSTD, 512 px tiles, overviews). About 35 minutes and 5 GB for Nigeria | `data/derived/cog/flood_stack_30m.tif` |
| `uv run tt-pipeline publish --data-version 2026.10-dev2 --indicators data/derived/indicators --flood-stack data/derived/cog/flood_stack_30m.tif [--heat data/derived/indicators/maize_MAIN_30y_heat.nc] [--agreement data/derived/indicators/maize_MAIN_30y_agreement.nc] [--cropland data/derived/cells/cropland_res7.csv.gz]` | Publishes every crop and bucket in the directory (or one, with `--rainfall`) as one data version, one combination at a time so memory stays flat. Percentile tables, drought scores per pixel fanned out to cells, and with `--flood-stack` a flood score per cell (and with `--heat` a heat score from the ERA5-Land pixel of each cell; flood is 49 samples of the 30 m layers per cell, about 4 minutes for Nigeria; quantile tables for HAND, DIST_RIVER and GSW_OCC_500M from the same samples), load into Postgres as a new immutable data version (own `cell_scores` partition), QA gates, then switch the API to it | `ref.*` tables |

`data/` is git-ignored. Downloads resume at the first missing year; a year is written only when
complete.

A full 30-year CHIRPS run downloads about 30 GB (2.8 MB per day). It is limited by bandwidth:
measured at 3 to 4 minutes per year (about 1 h 40 min for 30 years), but up to 7 hours on a
10 Mbit/s connection. Each year is held in memory until
complete, so stopping mid-year loses that year's progress only. (The IRI Data Library can
subset Nigeria server-side, but was slower: about 3 minutes per month in a test.)

## Data licences

- ERA5-Land post-processed daily statistics (Copernicus Climate Change Service): **CC-BY 4.0**,
  accepted on the CDS on 24 Oct 2026. Attribution required wherever the data or derived scores
  appear: "Contains modified Copernicus Climate Change Service information [year]", citing
  DOI 10.24381/cds.e9c9c792. Downloads need a CDS API key in `~/.cdsapirc` (never commit it).
- Administrative boundaries: geoBoundaries gbOpen NGA from GRID3 (2022), **CC BY 4.0**; credit
  geoBoundaries and GRID3. Pinned release `9469f09` (`terratrix_pipeline.ingest.boundaries`).
- CHIRPS: free to use; confirm the exact terms on the CHC website and record them in the data
  licences doc (W2). Cite Funk et al. (2015) in the methodology and API docs.

## Tests

`uv run pytest pipeline/tests` (no network: synthetic GeoTIFFs).
