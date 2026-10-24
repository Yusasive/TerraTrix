# TerraTrix pipeline

Offline jobs that turn open climate and terrain data into indicator and score tables
(ARCHITECTURE §8). Each stage runs locally on a laptop and later as an ECS task.

## Stages available

| Command | What it does | Output |
|---|---|---|
| `uv run tt-pipeline ingest-chirps --years 1996-2025` | Downloads CHIRPS v2.0 daily rainfall (Africa, 0.05°) and keeps only Nigeria plus a 0.25° buffer | `data/raw/chirps/chirps_v2.0_<year>.nc`, about 25 MB per year |

`data/` is git-ignored. Downloads resume at the first missing year; a year is written only when
complete.

A full 30-year CHIRPS run downloads about 30 GB (2.8 MB per day) and takes 1 to 2 hours on a
typical connection with the default 8 parallel downloads.

## Data licences

- CHIRPS: free to use; confirm the exact terms on the CHC website and record them in the data
  licences doc (W2). Cite Funk et al. (2015) in the methodology and API docs.

## Tests

`uv run pytest pipeline/tests` (no network: synthetic GeoTIFFs).
