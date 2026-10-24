# Reference locations for QA (M0-D6)

`reference_locations.csv` lists 50 places in Nigeria where we know roughly what the score should
say: known floodplains, uplands, the humid south, the dry far north and middle-belt controls. It
includes the six points of TRD Appendix D (`REF-01`, `REF-02`, `REF-20`, `REF-26`, `REF-36`,
`REF-41`).

The pipeline's QA stage (M1) scores each point and checks that every non-empty expectation is
met. It is also the plausibility check for the M0 exit criterion "north drier and hotter than
south".

## Columns

| Column | Meaning |
|---|---|
| `id` | Stable identifier, `REF-nn`. Never reuse a retired id. |
| `latitude`, `longitude` | WGS84 decimal degrees |
| `expected_zone` | The AEZ we expect the zone map to assign. Informational: a mismatch is a prompt to check the zone map, not a failure. |
| `crop`, `bucket`, `hist_window` | Score to check. All rows use maize, MAIN, 30 years (the M0-D3 run). |
| `flood`, `drought`, `heat` | Accepted bands, separated by `\|`. Empty means no expectation. |
| `coord_quality` | `town`: town centre. `area`: rough estimate of the named area. |
| `status` | `draft` until checked (below), then `verified`. |
| `rationale` | Why we expect this |

## Before a point gates a pipeline run

All 50 rows are **draft**: coordinates come from town and area names, not from survey.

1. **Flood points** (non-empty `flood`): open the point on recent satellite imagery and the JRC
   surface water layer. Move it onto cropland on the active floodplain, not on a riverbank town,
   a hill or open water. Record the new coordinates.
2. **Check expectations with the agronomist** (M0 review), especially heat. Maize flowering in the
   north falls in August, the coolest part of the rainy season, so maize heat days may be zero
   across much of Nigeria. Heat expectations here are relative (north-east hotter than plateau).
3. Set `status` to `verified`. The QA gate counts only verified rows.

`pipeline/tests/test_reference_locations.py` checks the file's format, but not whether the
expectations are right.
