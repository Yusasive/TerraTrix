# TerraTrix Risk Scoring Methodology

| Field | Value |
|---|---|
| Status | **v1.0 release candidate**: external review approved and open items decided (24 Oct 2026, §13). Frozen at M0 (Fri 13 Nov 2026) |
| Model version | `1.0` ([`configs/v1.0.yaml`](../packages/scoring/configs/v1.0.yaml)) |
| Calendar version | `1.0` ([`configs/calendars/v1.0.yaml`](../packages/scoring/configs/calendars/v1.0.yaml)) |
| Code | [`packages/scoring/terratrix_scoring`](../packages/scoring/terratrix_scoring) |
| Sources | PRD/TRD v2.0 §17 to §18 and Appendices B to D; Architecture §7 to §8 |
| Last updated | 24 Oct 2026 |

This document explains how TerraTrix turns 30 years of climate and terrain data into a
location-level climate risk score for a crop in Nigeria. It is written for the external
reviewer (agronomist or climate scientist) and for the TerraTrix data science team.

Every number below is read from the configuration files or the code linked above. Where this
document and the code disagree, the code is what runs and the disagreement is a bug.

Review items raised during M0 are marked **[R*n*]** in the text. Each one's decision is recorded in
[§13 Review items and decisions](#13-review-items-and-decisions).

---

## Contents

1. [What the score is](#1-what-the-score-is)
2. [Data sources](#2-data-sources)
3. [Spatial and temporal grain](#3-spatial-and-temporal-grain)
4. [Crop calendars and planting buckets](#4-crop-calendars-and-planting-buckets)
5. [Climate indicators](#5-climate-indicators)
6. [Flood indicators](#6-flood-indicators)
7. [Normalization](#7-normalization)
8. [Hazard sub-scores](#8-hazard-sub-scores)
9. [Composite score and risk bands](#9-composite-score-and-risk-bands)
10. [Confidence](#10-confidence)
11. [Reason codes](#11-reason-codes)
12. [Versioning, reproducibility and limitations](#12-versioning-reproducibility-and-limitations)
13. [Review items and decisions](#13-review-items-and-decisions)
14. [References](#14-references)

---

## 1. What the score is

For a location (latitude and longitude), a crop and a planting season, TerraTrix returns:

- three **hazard sub-scores** (flood, drought, heat), each 0 to 100;
- a **composite score**, 0 to 100, and its **risk band** (Low, Moderate, High, Extreme);
- a **confidence** level (High, Medium, Low);
- up to three **reasons** per hazard, in plain language.

A score is a **relative ranking**, not a probability of loss. A drought score of 85 means the
location's drought indicators are worse than those of about 85% of Nigerian farmland for the
same crop and season. Scores describe the climate of a location, not the farm's soil,
practices or management.

```mermaid
flowchart LR
    D[Daily rainfall and Tmax<br/>30 years] --> I[Indicators per season<br/>§5]
    T[Terrain and water layers<br/>30 m] --> F[Flood indicators<br/>§6]
    I --> N[National percentile<br/>§7]
    F --> N
    N --> S[Sub-scores<br/>§8]
    S --> C[Composite with floor<br/>§9]
    C --> B[Risk band]
    S --> R[Reasons §11]
    Q[Data quality] --> K[Confidence §10]
```

## 2. Data sources

| Hazard | Dataset | Resolution | Period used | Role |
|---|---|---|---|---|
| Drought | CHIRPS v2.0 daily rainfall | 0.05° (~5.5 km) | 30 seasons | Primary rainfall |
| Drought (check) | ERA5 on single levels, post-processed daily statistics: total precipitation, daily sum, UTC days **[R20]** | 0.25° (~28 km) | 30 seasons | Source agreement for confidence only (CC-BY 4.0) |
| Heat | ERA5-Land post-processed daily statistics: 2 m temperature, daily maximum of hourly values, days in UTC+01:00 | 0.1° (~9 km) | 30 seasons | Primary temperature (CC-BY 4.0, DOI 10.24381/cds.e9c9c792) |
| Flood | Copernicus DEM GLO-30 | 30 m | Static | Elevation, HAND, river network |
| Flood | JRC Global Surface Water occurrence | 30 m | 1984 onward | Seasonal water nearby |
| Flood | Sentinel-1 GRD (radar) | 10 m, processed to 30 m | Peak seasons 2016 onward | Historical inundation |
| Flood | CHIRPS (Rx5day) | 0.05° | 30 seasons | Pluvial (rain-driven) flood signal |
| All | ESA WorldCover | 10 m | Latest release | Cropland fraction (defines the comparison population) |

Agro-ecological zones (AEZ) are derived from CHIRPS rainfall (§4.1) and attached to every grid cell.

## 3. Spatial and temporal grain

- **Where indicators are computed.** Drought and heat indicators are computed at each dataset's
  own pixel (about 30,000 CHIRPS pixels and 11,000 ERA5-Land pixels over Nigeria), then copied
  to the H3 resolution-7 cells (~5 km², about 180,000 cells) that fall in each pixel. Computing
  per H3 cell would only repeat the same values and suggest false precision.
- **Flood** is assessed at the requested point at 30 m (§6). A cell-level flood score exists as
  a fallback.
- **Combinations precomputed:** 6 crops × 3 to 4 planting buckets × 1 historical window of
  30 years (10 and 20-year windows can be added by M2 if pilots ask; decision C3). The API looks scores up; nothing is computed from raw data at request time.
- **Season grain:** one value per crop growing season per year. A 30-year window means 30 seasons.

## 4. Crop calendars and planting buckets

Calendars follow PRD Appendix B (general Nigerian agronomic calendars, FAO GIEWS). **All values
must be validated by the reviewer and the pilot MFIs' field teams.** Values not given in
Appendix B are marked `REVIEW` in the calendar file.

### 4.1 Zones and zone groups

**How each location gets its zone.** Nigerian AEZs follow the length of the growing period
(LGP): Sahel ≤ 90 days, Sudan savanna 91 to 150, Northern Guinea savanna 151 to 180, Southern
Guinea savanna 181 to 210, Derived savanna 211 to 270, Humid forest > 270. TerraTrix computes LGP
for every 0.05° pixel from the CHIRPS record ([`aez.py`](../packages/scoring/terratrix_scoring/aez.py),
rule in the calendar file):

1. Mean rainfall for each day of the year over the CHIRPS years (29 Feb dropped).
2. 31-day running mean, wrapping round the year end.
3. A day is a growing day when that mean is at least **2.5 mm**, i.e. half of a reference
   evapotranspiration of 5 mm/day (FAO: rainfall ≥ 0.5 PET).
4. LGP = number of growing days **+ 20 days** of stored soil water after the rains
   (about 100 mm at 5 mm/day), at most 365.

This is a **provisional, rainfall-only** method **[R15]**. Using one evapotranspiration value
everywhere overstates LGP in the middle belt (where evaporation is higher) and understates it in
the humid south (lower evaporation, short August break). On a first 6-year run it put 31 of the 50
reference locations in their expected zone, 49 within one zone, and 42 in the expected calendar
group. Derived savanna reaches further north (to about 10°N near the FCT) than on published maps.
The plan is to replace step 3 with daily PET from ERA5-Land (Hargreaves) once that data is in.

Appendix B gives one calendar column per region, so the six AEZs are grouped:

| Zone group | AEZs | Onset search starts |
|---|---|---|
| South | Humid forest, Derived savanna | 1 Mar |
| Middle belt | Southern Guinea savanna | 1 Apr **[R1]** |
| North | Northern Guinea savanna, Sudan savanna, Sahel | 1 May |

### 4.2 Crop thresholds and sensitive stages

| Crop | Heat limit (Tmax) | Sensitive stage (days after planting, inclusive) |
|---|---|---|
| Maize | > 35°C | Flowering, 55 to 75 |
| Rice (rainfed) | > 35°C | Flowering, 85 to 105 **[R2]** |
| Sorghum | > 38°C | Flowering, 65 to 85 **[R2]** |
| Cassava | > 40°C | Establishment, 0 to 90 |
| Yam | > 38°C | Tuber initiation, 90 to 150 |
| Cowpea | > 35°C | Flowering and pod fill, 35 to 65 **[R2]** |

### 4.3 Planting buckets and growing windows

Scores are precomputed per **planting bucket**, not for every possible date (Architecture ADR-004).
A requested `season_start` is matched to the nearest bucket's nominal date. A date more than
30 days from every bucket is rejected with the list of allowed dates. Ties go to the earlier bucket.

The **growing window** (used for drought and Rx5day) starts on the planting date and lasts the
number of days shown.

| Crop | Zone group | EARLY | MAIN | LATE | SECOND | Window (days) | Typical in zone |
|---|---|---|---|---|---|---|---|
| Maize | South | 15 Feb | 15 Mar | 15 Apr | 15 Aug (100 d) **[R4]** | 120 | Yes |
| Maize | Middle | 1 Apr | 1 May | 1 Jun | – | 120 | Yes |
| Maize | North | 15 May | 15 Jun | 15 Jul | – | 120 | Yes |
| Rice | South | 15 Mar | 15 Apr | 15 May | – | 130 | Yes |
| Rice | Middle | 15 May | 15 Jun | 15 Jul | – | 130 | Yes |
| Rice | North | 1 Jun | 1 Jul | 1 Aug | – | 130 | Yes |
| Sorghum | South | 1 May | 1 Jun | 1 Jul | – | 130 | **No** |
| Sorghum | Middle | 1 May | 1 Jun | 1 Jul | – | 130 | Yes |
| Sorghum | North | 15 May | 15 Jun | 15 Jul | – | 130 | Yes |
| Cassava | South | 1 Mar | 1 Apr | 1 May | – | 180 **[R3]** | Yes |
| Cassava | Middle | 1 Apr | 1 May | 1 Jun | – | 180 **[R3]** | Yes |
| Cassava | North | 1 May | 1 Jun | 1 Jul | – | 180 **[R3]** | **No** |
| Yam | South | 15 Feb | 15 Mar | 15 Apr | – | 210 | Yes |
| Yam | Middle | 15 Mar | 15 Apr | 15 May | – | 180 | Yes |
| Yam | North | 15 Apr | 15 May | 15 Jun | – | 160 | **No** |
| Cowpea | South | 15 Jul | 15 Aug **[R5]** | 15 Sep | – | 75 | Yes |
| Cowpea | Middle | 15 Jun | 15 Jul | 15 Aug | – | 75 | Yes |
| Cowpea | North | 25 Jun | 25 Jul | 25 Aug | – | 75 | Yes |

Combinations marked **No** (Appendix B: sorghum "not primary" in the south, cassava and yam
"limited" in the north) are still scored. They carry the reason `CROP_ATYPICAL_ZONE` and
confidence is capped at Medium (applied by the API, M1; not yet in the scoring code).

### 4.4 Rainy-season onset and window anchoring

**Onset rule (Appendix B).** Starting from the zone group's search date, onset is the first day
*d* such that:

1. rainfall on days *d*, *d*+1 and *d*+2 totals **at least 20 mm**, and
2. the **30 days after** that 3-day period contain **no dry spell of 10 or more days**
   (a dry day has less than 1 mm).

The search covers 92 days (to about the end of May in the south and the end of July in the north)
**[R1]**. If no day qualifies, the season has no onset.

The "30 days after" are counted from the end of the 3-day period (days *d*+3 to *d*+32). This
reading is ours **[R6]**.

**Anchoring.** In years where the onset is known, every first-season bucket (EARLY, MAIN, LATE)
moves by *(onset − nominal MAIN date)*, so the buckets keep their spacing. The move is limited
to ±30 days **[R7]**. The SECOND season is not moved by the first season's onset. In years with
no onset the nominal dates are used.

## 5. Climate indicators

Implemented in [`indicators/rainfall.py`](../packages/scoring/terratrix_scoring/indicators/rainfall.py),
[`indicators/heat.py`](../packages/scoring/terratrix_scoring/indicators/heat.py) and
[`indicators/trend.py`](../packages/scoring/terratrix_scoring/indicators/trend.py), with tests
against hand-worked examples in [`tests/test_indicators.py`](../packages/scoring/tests/test_indicators.py).

Each indicator is first computed **per season** over that season's window, then summarized over
the 30 seasons of the historical window.

### 5.1 Drought (CHIRPS daily rainfall, growing window)

| Code | Name | Per season | Over the historical window | Direction |
|---|---|---|---|---|
| `RAIN_SEASON` | Seasonal rainfall | Total rainfall in the window (mm) | Mean | Higher = safer (inverted) |
| `DRT_FREQ` | Drought season frequency | SPI of the season's total against the **national** baseline (§5.4) | Share of seasons with SPI ≤ −1.0 | Higher = riskier |
| `CDD_MAX` | Longest dry run | Longest run of consecutive days < 1 mm | Mean | Higher = riskier |
| `DRY_SPELLS` | Dry spells | Number of runs of ≥ 7 consecutive days < 1 mm | Mean | Higher = riskier |
| `ONSET_SD` | Onset variability | Onset day (§4.4) | Sample standard deviation (days) | Higher = riskier |
| `RAIN_TREND` | Rainfall trend | `RAIN_SEASON` | Sen's slope, mm per season, with Mann-Kendall p-value (§5.5) | Higher = safer (inverted) |

Details:

- A **dry day** has less than 1.0 mm. 0.9 mm is dry; 1.0 mm is not.
- Dry runs that touch the start or end of the window are counted at the length visible inside
  the window. A 7-day run cut off by the end of the window counts as a dry spell.
- `ONSET_SD` leaves out seasons where the rains never started, and needs at least 2 onsets
  **[R8]**.

### 5.2 Flood-related rainfall

| Code | Name | Per season | Over the historical window | Direction |
|---|---|---|---|---|
| `RX5DAY` | Extreme 5-day rainfall | Largest 5-day rainfall total in the window (mm) | 90th percentile | Higher = riskier |

`RX5DAY` feeds the **flood** sub-score.

### 5.3 Heat (ERA5-Land daily Tmax, sensitive stage only)

| Code | Name | Per season | Over the historical window | Direction |
|---|---|---|---|---|
| `HEAT_DAYS` | Sensitive-stage heat days | Days with Tmax **strictly above** the crop's limit during the sensitive stage **[R9]** | Mean | Higher = riskier |
| `HEAT_FREQ` | Hot season frequency | Same count | Share of seasons with ≥ 5 heat days | Higher = riskier |
| `HEAT_TREND` | Heat trend | Same count | Sen's slope, days per season, with Mann-Kendall p-value | Higher = riskier |

### 5.4 Standardized Precipitation Index (SPI)

SPI follows McKee et al. (1993), applied to each season's rainfall total:

1. Fit a **gamma distribution** to the season totals with rain, using Thom's
   (1958) maximum-likelihood approximation:
   A = ln(mean) − mean(ln *x*); shape α = (1 + √(1 + 4A/3)) / 4A; scale β = mean / α.
2. Seasons with zero rain are handled with the mixed distribution
   H(*x*) = *q* + (1 − *q*) G(*x*), where *q* is the share of seasons with no rain.
3. SPI = Φ⁻¹(H(*x*)), the standard normal value with the same probability, limited to ±3.09.

**Baseline (decision R16).** For `DRT_FREQ` the gamma distribution is fitted **once on all
pixels and seasons together** (per crop, planting bucket and historical window), so a drought
season is one that is dry by national standards. A per-pixel fit measures each place against its
own normal and made about 16% of seasons "drought" everywhere: on the 30-season maize run it gave
`DRT_FREQ` of 0.10 to 0.23 with no north–south pattern. SPI is not computed (the season counts as
missing) when fewer than **10 seasons** have rain or all totals are equal **[R10]**.

The code's SPI values match an independent gamma-then-normal calculation with `scipy.stats` to
within 10⁻⁹, and SPI is approximately standard normal on simulated gamma rainfall.

### 5.5 Trends

- **Sen's slope:** median of the slopes between every pair of seasons, in units per season.
- **Mann-Kendall test:** S = Σ sign(*y*ⱼ − *y*ᵢ) over pairs *i* < *j*. Its variance includes the
  standard correction for ties (frequent in heat-day counts, many of which are 0):
  Var(S) = [*n*(*n*−1)(2*n*+5) − Σ *t*(*t*−1)(2*t*+5)] / 18, summed over groups of tied values.
  Z = (S − sign(S)) / √Var(S) (continuity correction); two-sided p-value from the normal distribution.
- At least 4 seasons are required. Missing seasons are left out of every pair they belong to.
- A trend only counts towards the score when **p < 0.10**. Otherwise it is set to the neutral
  percentile 50 (§8).

Checked against `scipy.stats.theilslopes` and a brute-force Mann-Kendall on hundreds of random
series with ties.

### 5.6 Missing data

- A season with **any** missing day gives no value for that season.
- Summaries over the historical window use the seasons that have values. The share of seasons
  with valid data feeds confidence (§10) **[R11]**.

## 6. Flood indicators

Flood layers are static 30 m rasters built once from terrain and satellite data. Their pipeline
(stage 5) is built in M1; the methodology is summarized here for review.

| Code | Name | Computation | Direction |
|---|---|---|---|
| `INUND_FREQ` | Historical inundation | Share of analysed peak flood seasons (Sentinel-1, 2016 onward) where the pixel was flooded and is not permanent water | Higher = riskier |
| `HAND` | Height above nearest drainage | Elevation minus the elevation of the nearest drainage cell along the flow path (hydrologically conditioned DEM, Rennó et al. 2008) | Higher = safer (inverted) |
| `DIST_RIVER` | Distance to a major river | Distance to rivers of Strahler order ≥ 4 | Higher = safer (inverted) |
| `GSW_OCC_500M` | Seasonal water nearby | Highest JRC water occurrence within 500 m (Pekel et al. 2016) | Higher = riskier |
| `RX5DAY` | Extreme 5-day rainfall | §5.2 | Higher = riskier |

Sentinel-1 flood detection: change detection of VV backscatter against a dry-season reference,
Otsu thresholding per tile, then removal of permanent water (JRC), slopes over 5° and HAND over
20 m to reduce false positives.

**Until Sentinel-1 processing is published**, `INUND_FREQ` is unavailable. Its weight is shared
proportionally among the other flood indicators, confidence is reduced (§10), and the reason
`DATA_INDICATOR_UNAVAILABLE` is added.

## 7. Normalization

Each indicator is converted to a **national percentile rank** from 0 to 100
([`normalize.py`](../packages/scoring/terratrix_scoring/normalize.py)).

- **Comparison population:** all Nigerian cells with cropland fraction ≥ 5% (ESA WorldCover),
  separately for each crop and planting bucket (30-year window). Cells with less cropland are
  scored but not used as the reference.
- The pipeline stores, per indicator, the **101 percentiles** (0th to 100th) of that population.
  A value's rank is found by linear interpolation between them, so a value halfway between the
  40th and 41st percentile values ranks 40.5.
- **Inverted** indicators (`RAIN_SEASON`, `RAIN_TREND`, `HAND`, `DIST_RIVER`) use 100 − rank,
  so a higher number always means higher risk.
- **Ties:** when many locations share one value, that value ranks in the **middle** of the tied
  range, except at the ends of the distribution: a value shared at the **minimum** ranks **0** and
  one shared at the **maximum** ranks **100** (decision R18). Zero-inflated hazards (never flooded,
  no heat days at flowering) are the least exposed farmland and must not rank as moderate: with the
  middle rule, the 83% of pixels with zero maize heat days would all have ranked about 41.
- Values below the 0th or above the 100th percentile rank 0 or 100.

## 8. Hazard sub-scores

Each sub-score is the weighted mean of its indicators' percentile ranks, rounded to a whole number
([`subscore.py`](../packages/scoring/terratrix_scoring/subscore.py)). The weights are
**expert priors** for v1.0 and are refit on pilot outcomes for v1.1 **[R12]**.

| Flood | Weight | Drought | Weight | Heat | Weight |
|---|---|---|---|---|---|
| `INUND_FREQ` | 0.35 | `DRT_FREQ` | 0.30 | `HEAT_DAYS` | 0.50 |
| `HAND` (inv.) | 0.30 | `DRY_SPELLS` | 0.25 | `HEAT_FREQ` | 0.35 |
| `DIST_RIVER` (inv.) | 0.15 | `CDD_MAX` | 0.15 | `HEAT_TREND` | 0.15 |
| `GSW_OCC_500M` | 0.10 | `ONSET_SD` | 0.15 | | |
| `RX5DAY` | 0.10 | `RAIN_SEASON` (inv.) | 0.10 | | |
| | | `RAIN_TREND` (inv.) | 0.05 | | |

Rules:

- **Non-significant trends** (p ≥ 0.10) enter as the neutral value 50.
- **Missing indicators:** their weight is shared proportionally among the available ones of
  the same hazard.
- **Rounding:** halves round up (72.5 → 73), so scores never depend on how a programming
  language rounds.

**Worked example (drought, maize).** Percentile ranks: `DRT_FREQ` 80, `DRY_SPELLS` 70,
`CDD_MAX` 65, `ONSET_SD` 55, `RAIN_SEASON` 60, and `RAIN_TREND` 75 but with p = 0.30, so it
enters as 50.

0.30×80 + 0.25×70 + 0.15×65 + 0.15×55 + 0.10×60 + 0.05×50 = 24 + 17.5 + 9.75 + 8.25 + 6 + 2.5 = **68 (High)**

## 9. Composite score and risk bands

### 9.1 Crop weights

Crops differ in their vulnerability to each hazard ([`composite.py`](../packages/scoring/terratrix_scoring/composite.py)) **[R12]**:

| Crop | Flood | Drought | Heat |
|---|---|---|---|
| Maize | 0.35 | 0.40 | 0.25 |
| Rice (rainfed lowland) | 0.25 | 0.45 | 0.30 |
| Sorghum | 0.30 | 0.40 | 0.30 |
| Cassava | 0.40 | 0.30 | 0.30 |
| Yam | 0.45 | 0.35 | 0.20 |
| Cowpea | 0.35 | 0.35 | 0.30 |

### 9.2 Max-hazard floor

A plain weighted average can hide one extreme hazard (flood 95 and drought 10 would average to
"Moderate"). The composite therefore cannot fall below 85% of the worst sub-score:

```
weighted  = w_flood × flood + w_drought × drought + w_heat × heat
floor     = 0.85 × max(flood, drought, heat)
composite = round(max(weighted, floor))
```

**Worked example (maize, continuing §8).** Flood 77, computed without `INUND_FREQ`: `HAND` 90,
`DIST_RIVER` 80, `GSW_OCC_500M` 70, `RX5DAY` 40, with the remaining weights rescaled to
0.46 / 0.23 / 0.15 / 0.15. Drought 68 (§8). Heat 34.

weighted = 0.35×77 + 0.40×68 + 0.25×34 = 62.65; floor = 0.85×77 = 65.45; **composite = 65 (High)**,
dominant hazard flood. These numbers come from running the scoring code, not only from hand
calculation.

### 9.3 Bands

Bands apply to the composite and to each sub-score.

| Score | Band |
|---|---|
| 0 to 24 | Low |
| 25 to 49 | Moderate |
| 50 to 74 | High |
| 75 to 100 | Extreme |

The **dominant hazard** is the highest sub-score; ties go to flood, then drought, then heat.

## 10. Confidence

Confidence measures how much the data supports the score, not how risky the location is
([`confidence.py`](../packages/scoring/terratrix_scoring/confidence.py)).

```
confidence = 0.30 × resolution + 0.30 × source agreement + 0.20 × completeness + 0.20 × flood coverage
             − 0.15 × (number of missing indicators)
```

| Component | Meaning |
|---|---|
| Resolution | 1.0 when flood is read from the 30 m stack; **0.7 when it falls back to the cell average [R21]** (privacy mode, or the stack is unreadable) |
| Source agreement | Correlation of seasonal rainfall between CHIRPS and ERA5 (0.25°) for the location, limited to 0 to 1 **[R20]** |
| Completeness | Share of the historical record with valid data |
| Flood coverage | Usable Sentinel-1 peak-season observations ÷ 6, at most 1 |

Each component is limited to 0 to 1, and the result is limited to 0 to 1 and rounded to 2 decimals.

| Confidence | Label |
|---|---|
| ≥ 0.75 | High |
| 0.50 to 0.74 | Medium |
| < 0.50 | Low (adds `DATA_LOW_CONFIDENCE`) |

Crops grown outside their usual zones (§4.3) are capped at Medium. This cap is applied by the
API (M1) and is not yet in `confidence.py`.

## 11. Reason codes

For each hazard, up to **3** reasons are shown, chosen from the indicators with a percentile rank
of **60 or more**, largest contribution (weight × rank) first
([`reasons.py`](../packages/scoring/terratrix_scoring/reasons.py)). In the §8 example the
reasons are, in order: frequent drought, dry spells, long dry runs.

| Code | Indicator | Text (English) |
|---|---|---|
| `FLD_HISTORICAL_INUNDATION` | `INUND_FREQ` | Flooded in {n} of {m} recent peak flood seasons observed by satellite radar. |
| `FLD_LOW_HAND` | `HAND` | Only {x} m above the nearest drainage channel. |
| `FLD_NEAR_MAJOR_RIVER` | `DIST_RIVER` | About {d} km from a major river. |
| `FLD_SEASONAL_WATER_NEARBY` | `GSW_OCC_500M` | Seasonal surface water is common within 500 m. |
| `FLD_EXTREME_RAINFALL` | `RX5DAY` | Heavy multi-day rainfall events are frequent here. |
| `DRT_FREQUENT_DROUGHT` | `DRT_FREQ` | {p}% of the last {years} seasons were drought seasons for this crop. |
| `DRT_DRY_SPELLS` | `DRY_SPELLS` | Averages {n} dry spells of 7+ days during the {crop} season. |
| `DRT_LONG_DRY_RUNS` | `CDD_MAX` | The longest dry run averages {n} days in the season. |
| `DRT_ONSET_VARIABLE` | `ONSET_SD` | Start of rains varies by about {n} days from year to year. |
| `DRT_LOW_SEASONAL_RAIN` | `RAIN_SEASON` | Season rainfall averages {mm} mm, lower than most farmland. |
| `DRT_DECLINING_TREND` | `RAIN_TREND` | Season rainfall has declined significantly over {years} years. |
| `HT_SENSITIVE_STAGE_HEAT` | `HEAT_DAYS` | About {n} days above {t}°C during {stage} in an average season. |
| `HT_FREQUENT_HOT_SEASONS` | `HEAT_FREQ` | {p}% of seasons had damaging heat during {stage}. |
| `HT_RISING_TREND` | `HEAT_TREND` | Hot days during {stage} have increased significantly over {years} years. |

Data reasons, added regardless of score: `DATA_LOW_CONFIDENCE`, `DATA_PRIVACY_MODE`,
`DATA_BORDER_CELL`, `DATA_INDICATOR_UNAVAILABLE`, `CROP_ATYPICAL_ZONE`.

A trend reason appears only when the trend is significant **and** its rank is 60 or more. A
significant but mild decline in rainfall can therefore rank below 60 and produce no reason
**[R13]**.

## 12. Versioning, reproducibility and limitations

### 12.1 Versions

| Version | Covers | Changes when |
|---|---|---|
| `model_version` (`1.0`) | Indicators, weights, thresholds, bands, confidence, calendars (`calendar_version`) | Method or configuration changes |
| `data_version` (e.g. `2026.10`) | Indicator values and percentile tables | The pipeline is re-run on new data |

Every report stores both, so it can be regenerated exactly. After M0, any change to `1.0` needs a
written change note approved by the tech lead and the data science lead.

### 12.2 Seasonal outlook (separate from the score)

A seasonal outlook (C3S tercile probabilities) can flag an elevated drought, flood or heat season
and give an indicative adjusted score within ±10 points. It is clearly labelled and **never changes
the baseline score** described in this document.

### 12.3 Limitations (shown in the API docs, dashboard and every PDF)

1. **Resolution.** Drought and heat are assessed at about 5 to 9 km; flood at about 30 m. The score
   describes the climate of a location, not a farm's soil, practices or management.
2. **Historical basis.** Scores reflect up to 30 years of observed climate. The past may not fully
   represent the future.
3. **Seasonal outlook.** Outlooks are probabilistic and have limited skill in some regions and seasons.
4. **Not a credit decision.** Scores are one input to a lender's assessment.
5. **Data gaps.** Where data is thin, confidence is lowered and a reason explains why.
6. **Relative, not absolute.** A score ranks a location against Nigerian farmland. It is not a
   probability of crop failure or loan default; that link is tested in the backtest (M4).

## 13. Review items and decisions

On 24 Oct 2026 the product owner reported that the external reviewer approved this methodology,
and asked for every open item to be settled with the recommended option. Those decisions are
below; "Code" says whether the configuration or code changed. Decisions marked *revisit* are
re-examined with pilot outcomes for v1.1 (TRD §24.5).

### 13.1 Methodology (external review)

| # | Topic | Decision | Reason | Code |
|---|---|---|---|---|
| R1 | Onset search window | South from 1 Mar, middle belt from 1 Apr, north from 1 May; 92 days each | Middle belt sits between the two Appendix B dates. In the 30-season maize run an onset was found in 98% of seasons; 95% of onsets came within 75 days and 1.8% in the last 10 days of the search | No change |
| R2 | Sensitive stages | Rice 85 to 105, sorghum 65 to 85, cowpea 35 to 65 days after planting | Typical flowering of common improved varieties | No change |
| R3 | Cassava drought window | First 180 days | Establishment and early bulking are the drought-sensitive period; the full cycle would count the dry season as drought | No change |
| R6 | Onset look-ahead | Days *d*+3 to *d*+32 | Checks the 30 days after the qualifying rain, as the rule intends | No change |
| R7 | Onset shift | ±30 days; EARLY, MAIN and LATE move together | Keeps bucket spacing; limits the effect of false or very late onsets | No change |
| R8 | Years with no onset | Left out of `ONSET_SD`; the share of seasons with an onset is published alongside | Counting them as late onsets would need an arbitrary date | No change |
| R9 | Heat day threshold | Strictly above the limit | Matches "above 35 °C" in Appendix B | No change |
| R10 | SPI fit | Superseded by R16: one national fit on 30 seasons; at least 10 wet seasons | See R16 | Changed (R16) |
| R11 | Missing days | A season with any missing day is dropped | CHIRPS and ERA5-Land are complete over Nigerian land; this only removes edge cases | No change |
| R12 | Weights | Expert priors as in §8 and §9.1 | No outcome data yet; refit for v1.1 (*revisit*) | No change |
| R13 | Trend reasons | Significant and ranked ≥ 60 | Avoids flagging trivially small trends | No change |
| R14 | Maize heat limit | Keep the agronomic limit of 35 °C; farmland with no heat days ranks lowest (R18) | 35 °C is the established pollen-damage limit for maize; lowering it to fit the data would describe a different hazard. With R18, the 83% of land with no flowering heat days scores Low heat instead of about 41. Confirm on the 30-season run (*revisit*) | Changed (R18) |
| R15 | Zone map | Rainfall-only LGP accepted as provisional; replace with ERA5-Land PET (Hargreaves) in M1 | 42/50 reference points in the expected calendar group; temperature data now available | No change yet |
| R16 | `DRT_FREQ` signal | SPI fitted once on all pixels and seasons (national baseline) | Measures drought by national standards. The per-pixel fit gave about 16% everywhere. **Result on the 30-season maize run:** 0 in the south and middle belt (Calabar, Benin City, Minna, Kano), 0.17 Sokoto, 0.73 Monguno, 0.97 Gashua; over half of pixels are 0. It now tracks mean dryness, overlapping with `RAIN_SEASON` (together 40% of drought); check that weighting in the v1.1 refit (*revisit*) | **Changed** |
| R17 | Steps at zone-group edges | Accepted | They reflect real calendar differences; blending windows would invent calendars (*revisit*) | No change |
| R18 | Ties at the ends of the distribution | A value shared at the minimum ranks 0, at the maximum 100; interior ties keep the middle rank | Found while checking R14: zero-inflated hazards must rank as least exposed, not moderate. Also applies to `INUND_FREQ` (never flooded ranks 0, previously about 20) | **Changed** |
| R19 | Drought ranks across different planting windows | Open (*revisit* for v1.1) | First publish (2026.10-dev1): Ile-Ife scored 63 (High) against an expected Low/Moderate. South-west maize is planted mid-March in the early rains, so its window collects less rain than middle-belt windows over the May–August peak, and `DRT_FREQ` is 0 for over half of cells, so a single national-scale drought season in 30 ranks about 70th. Options: rank within zone group, or rank `DRT_FREQ` among non-zero cells only | No change yet |
| R20 | Second rainfall source for source agreement | ERA5 single levels (0.25°, daily sum) instead of ERA5-Land (0.1°) | The ERA5-Land daily-statistics product omits accumulated variables, including precipitation (CDS dataset description), and the hourly route needs about 360 requests. Decided 15 Nov 2026 (product owner). ERA5 is coarser, so agreement reads lower where rain is patchy: *revisit* the 0.3 and 15% thresholds on the first full run | Source agreement values, confidence |
| R21 | Resolution term for the cell-average flood fallback | 0.7 (`confidence.cell_flood_resolution_factor`), 1.0 when flood is read at 30 m | A cell average describes about 5 km², not the plot, so confidence must say so. With 30 m flood, good agreement and no Sentinel-1 yet, confidence tops out at 0.65 (Medium): High needs Sentinel-1 coverage too. Decided 16 Nov 2026 (product owner); border and coast adjustments are not implemented | Confidence, default policy rule for low confidence |
| R22 | Which cells set the national percentile scale (cropland mask) | **Open.** Built and measured, not applied: `publish --cropland` restricts every quantile table to cells with at least 5% ESA WorldCover cropland (64% of cells); all cells are still scored. Published scores still use all land cells | WorldCover finds almost no cropland in the humid forest zone (2% of its cells pass 5%, 16% pass 0.05%) because smallholder mixed farms are classed as tree cover. Cassava and yam are southern crops, so a cropland-only scale would rank them against mostly northern farmland. Decide between: all land cells (current); WorldCover as is; or another cropland source for the south (for example GFSAD) | Every percentile and score |

### 13.2 Product (M0-D5)

| # | Topic | Decision | Reason | Code |
|---|---|---|---|---|
| R4 | Second season | Keep the southern maize SECOND season (15 Aug, 100 days) | Second-season maize is common in the bimodal south and lenders finance it; it adds one bucket for one zone group. The architecture's "cowpea only" suggestion (Q-T4) would reject these requests | No change |
| R5 | Cowpea in the south | The Aug to Oct crop is the MAIN bucket | It is cowpea's main season there; the API shows the bucket actually used | No change |
| C2 | Planting buckets | EARLY, MAIN, LATE a month apart, plus SECOND; requests within 30 days of a bucket | As designed (ADR-004) | No change |
| C3 / Q-T3 | Historical windows | **30 years only** in MVP; 10 and 20 by M2 if pilots ask | One set of percentile tables instead of three | **Changed** (`historical_years_allowed: [30]`) |
| C8 | Season key for billing | (crop, agricultural year, planting bucket); year = calendar year of `season_start` | As designed | No change |

### 13.3 Crop list (M0-D7)

The six crops (maize, rice, sorghum, cassava, yam, cowpea) are kept **provisionally**. Confirmation
from at least two pilot MFIs is still outstanding.

## 14. References

- Funk, C. et al. (2015). The climate hazards infrared precipitation with stations (CHIRPS). *Scientific Data*, 2, 150066.
- Kendall, M. G. (1975). *Rank Correlation Methods*. Griffin, London.
- Mann, H. B. (1945). Nonparametric tests against trend. *Econometrica*, 13, 245–259.
- McKee, T. B., Doesken, N. J. and Kleist, J. (1993). The relationship of drought frequency and duration to time scales. *8th Conference on Applied Climatology*, AMS.
- Muñoz-Sabater, J. et al. (2021). ERA5-Land: a state-of-the-art global reanalysis dataset for land applications. *Earth System Science Data*, 13, 4349–4383.
- Pekel, J.-F. et al. (2016). High-resolution mapping of global surface water and its long-term changes. *Nature*, 540, 418–422.
- Rennó, C. D. et al. (2008). HAND, a new terrain descriptor using SRTM-DEM. *Remote Sensing of Environment*, 112, 3469–3481.
- Sen, P. K. (1968). Estimates of the regression coefficient based on Kendall's tau. *Journal of the American Statistical Association*, 63, 1379–1389.
- Thom, H. C. S. (1958). A note on the gamma distribution. *Monthly Weather Review*, 86, 117–122.
