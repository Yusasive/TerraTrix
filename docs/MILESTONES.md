# TerraTrix: Delivery Plan and Milestones

| Field | Value |
|---|---|
| Document | Delivery Plan and Milestones |
| Version | 0.1 (draft) |
| Derived from | `TerraTrix_PRD_TRD_v2.0.md` (PRD §11, TRD §32) |
| Companion | [`ARCHITECTURE.md`](./ARCHITECTURE.md) |
| Status | Draft for engineering and co-founder review |
| Last updated | 23 October 2026 |

> This plan keeps the PRD's milestone sequence (M0 to M7) and relative timing, turns it into calendar dates, and breaks each milestone into workstream deliverables with testable exit criteria. Where it changes the TRD's week-by-week plan, it says why (mostly: holiday period, Sentinel-1 off the critical path, auth moved earlier).

---

## Table of Contents

1. [Planning Assumptions](#1-planning-assumptions)
2. [Milestone Summary](#2-milestone-summary)
3. [Timeline (Gantt)](#3-timeline-gantt)
4. [Critical Path and Dependencies](#4-critical-path-and-dependencies)
5. [Workstreams and Ownership](#5-workstreams-and-ownership)
6. [Week 0: Mobilization](#6-week-0-mobilization)
7. [M0: Methodology Freeze v0](#7-m0-methodology-freeze-v0)
8. [M1: Internal Alpha](#8-m1-internal-alpha)
9. [M2: Sandbox Launch](#9-m2-sandbox-launch)
10. [Holiday Window](#10-holiday-window)
11. [M3: Pilot Launch](#11-m3-pilot-launch)
12. [M4: Backtest Report v1](#12-m4-backtest-report-v1)
13. [M5: All Five Pilots Live](#13-m5-all-five-pilots-live)
14. [M6: Recalibration v1.1](#14-m6-recalibration-v11)
15. [M7: Paid Conversion](#15-m7-paid-conversion)
16. [Week-by-Week Plan](#16-week-by-week-plan)
17. [Requirements Traceability](#17-requirements-traceability)
18. [Go / No-Go Gate Checklists](#18-go--no-go-gate-checklists)
19. [Delivery Risk Register](#19-delivery-risk-register)
20. [Definition of Done](#20-definition-of-done)
21. [Cadence and Governance](#21-cadence-and-governance)
22. [Phase 2 and Phase 3 Roadmap](#22-phase-2-and-phase-3-roadmap)

---

## 1. Planning Assumptions

| # | Assumption | If it is wrong |
|---|---|---|
| A1 | **Week 1 starts Monday 2 November 2026.** Week 0 (26 to 30 Oct) is mobilization. | Shift every date by the same amount |
| A2 | Team of about 5.5 engineering FTE (see §5) plus a founder covering partnerships and compliance | With 3 engineers, add about 40% to M1 to M3 and move FR P1 items after M5 |
| A3 | **21 Dec 2026 to 1 Jan 2027 is a low-capacity holiday window**: no production launches, long-running compute jobs only | TRD's "M3 at Week 9" would land on New Year's Day, which is not a realistic pilot launch date |
| A4 | An external agronomist or climate scientist is booked for a review session in Week 2 | M0 slips, and everything downstream with it |
| A5 | A Nigerian data protection lawyer is engaged by Week 1 | DPAs and DPIA block M3 |
| A6 | At least 2 pilot MFIs sign letters of intent by Week 4 and share historical loan files by Week 10 | M4 slips; backtest starts with whoever delivers first |
| A7 | AWS `af-south-1` is the serving region (ADR-014). Region opt-in done in Week 0. | Infra plan changes if a pilot requires in-country hosting |
| A8 | The business deadline is **pilots live before the 2027 main-season loan origination peak** (roughly April to June in the middle belt, June to July in the north) | This is why M5 is mid-February: credit officers need 6 to 10 weeks of use before peak |

### 1.1 Week-to-date mapping

| Week | Dates | Week | Dates |
|---|---|---|---|
| W0 | 26 to 30 Oct 2026 | W13 | 8 to 12 Feb 2027 |
| W1 | 2 to 6 Nov | W14 | 15 to 19 Feb |
| W2 | 9 to 13 Nov | W15 | 22 to 26 Feb |
| W3 | 16 to 20 Nov | W16 | 1 to 5 Mar |
| W4 | 23 to 27 Nov | W17 | 8 to 12 Mar |
| W5 | 30 Nov to 4 Dec | W18 | 15 to 19 Mar |
| W6 | 7 to 11 Dec | W19 | 22 to 26 Mar |
| W7 | 14 to 18 Dec | W20 | 29 Mar to 2 Apr |
| Holiday | 21 Dec to 1 Jan 2027 | W21 to W23 | 5 to 23 Apr |
| W8 | 4 to 8 Jan 2027 | W24 | 26 to 30 Apr |
| W9 | 11 to 15 Jan | W25 | 3 to 7 May |
| W10 | 18 to 22 Jan | W26 | 10 to 14 May |
| W11 | 25 to 29 Jan | | |
| W12 | 1 to 5 Feb | | |

Week numbers skip the holiday window, so "Week 9" in this plan equals "Week 9 of working time" in the PRD.

---

## 2. Milestone Summary

| Milestone | PRD target | Calendar date | Theme | Headline exit criterion |
|---|---|---|---|---|
| **M0** Methodology freeze v0 | Week 2 | **Fri 13 Nov 2026** | Agree what we compute | External reviewer signs off indicators, weights, crop calendars, planting buckets |
| **M1** Internal alpha | Week 5 | **Fri 4 Dec 2026** | It works end to end | `POST /risk-report` in staging returns all three hazards for any Nigerian point, p95 < 500 ms |
| **M2** Sandbox launch | Week 7 | **Fri 18 Dec 2026** | Developers can build | Pilot developers have test keys, docs, dashboard map and PDF |
| **M3** Pilot launch | Week 9 | **Fri 15 Jan 2027** | First real users | 2 MFIs on live keys, DPAs signed, DPIA complete |
| **M4** Backtest report v1 | Week 12 | **Fri 5 Feb 2027** | Does it predict? | Backtest on ≥ 2 MFIs' data, results against pre-registered metrics shared |
| **M5** All 5 pilots live | Week 14 | **Fri 19 Feb 2027** | Pilot at full scale | 5 MFIs in live use, ≥ 1 using API or batch |
| **M6** Recalibration v1.1 | Week 20 | **Fri 2 Apr 2027** | Learn from outcomes | `model_version 1.1` released, out-of-sample AUC better than 1.0 |
| **M7** Paid conversion | Month 6 | **Fri 14 May 2027** | It's a business | ≥ 3 of 5 MFIs signed on paid plans (effective at pilot expiry) |

---

## 3. Timeline (Gantt)

```mermaid
gantt
    title TerraTrix MVP delivery (W0 = 26 Oct 2026)
    dateFormat  YYYY-MM-DD
    axisFormat  %d %b

    section Milestones
    M0 Methodology freeze          :milestone, m0, 2026-11-13, 0d
    M1 Internal alpha              :milestone, m1, 2026-12-04, 0d
    M2 Sandbox launch              :milestone, m2, 2026-12-18, 0d
    M3 Pilot launch (2 MFIs)       :milestone, m3, 2027-01-15, 0d
    M4 Backtest v1                 :milestone, m4, 2027-02-05, 0d
    M5 All 5 pilots live           :milestone, m5, 2027-02-19, 0d
    M6 Recalibration v1.1          :milestone, m6, 2027-04-02, 0d
    M7 Paid conversion             :milestone, m7, 2027-05-14, 0d

    section A. Data pipeline
    Mobilize, ERA5 request queued  :a0, 2026-10-26, 5d
    CHIRPS, ERA5, cell index       :a1, 2026-11-02, 10d
    DEM, HAND, distance, GSW       :a2, 2026-11-16, 10d
    Flood stack v1 (no S1)         :a3, 2026-11-23, 5d
    Full pipeline on Step Functions:a4, 2026-11-30, 5d
    Sentinel-1 flood history       :a5, 2026-11-23, 2027-01-08
    Hazard tiles, C3S ingest       :a6, 2026-12-07, 10d
    As-of runs for backtest        :a7, 2027-01-18, 15d

    section B. Methodology and validation
    Indicators in scoring lib      :b1, 2026-11-02, 10d
    Reviewer session (M0)          :crit, b2, 2026-11-12, 2d
    Normalize, score, QA gates     :b3, 2026-11-16, 15d
    Outlook logic, preregistration :b4, 2026-12-07, 10d
    Backtest runner + report       :crit, b5, 2027-01-18, 15d
    Recalibration v1.1             :b6, 2027-03-08, 2027-04-02

    section C. Platform API
    Core, schemas, migrations      :c1, 2026-11-02, 5d
    Identity, tenancy, RLS         :c2, 2026-11-09, 10d
    API keys, rate limit, quotas   :c3, 2026-11-16, 10d
    Risk report end to end         :crit, c4, 2026-11-23, 10d
    Sandbox, policy, usage, audit  :c5, 2026-12-07, 10d
    PDF + workers + purge          :c6, 2026-12-07, 10d
    Batch + webhooks + outlook     :crit, c7, 2027-01-04, 5d
    SDKs, portfolio API            :c8, 2027-01-18, 10d
    MFA, repeat-cell, compliance   :c9, 2027-01-25, 10d
    Invoices, DSR, audit export    :c10, 2027-02-08, 5d

    section D. Dashboard and DX
    Mockup revision, shell, tokens :d1, 2026-11-02, 10d
    Auth flows via BFF             :d2, 2026-11-09, 10d
    Map explorer, report detail    :d3, 2026-11-16, 15d
    Keys, usage, PDF, policy UI    :d4, 2026-12-07, 10d
    Docs site, Postman, guide      :d5, 2026-12-07, 10d
    Batch UI, audit log UI         :d6, 2027-01-04, 5d
    Portfolio view                 :d7, 2027-01-18, 10d

    section E. Infra, security, ops
    Accounts, Terraform base, CI   :e1, 2026-10-26, 10d
    Staging stack                  :e2, 2026-11-09, 10d
    Pipeline account, Step Fns     :e3, 2026-11-16, 10d
    Observability baseline         :e4, 2026-11-23, 10d
    Production stack, DR           :e5, 2026-12-14, 5d
    Load test, security review     :crit, e6, 2027-01-04, 5d
    External pen test              :e7, 2027-03-15, 10d
    DR drill                       :e8, 2027-04-12, 5d

    section F. Compliance and partnerships
    Lawyer, DPA template, DPIA     :f1, 2026-10-26, 2026-12-11
    Pilot LOIs                     :f2, 2026-11-02, 2026-11-27
    DPAs signed (pilots 1-2)       :crit, f3, 2026-12-14, 2027-01-08
    NDPC registration              :f4, 2026-12-01, 2027-01-08
    Loan data requests             :f5, 2026-12-07, 2027-01-22
    Pilots 3-5 DPAs, onboarding    :f6, 2027-01-18, 2027-02-19
    Pricing validation, contracts  :f7, 2027-03-01, 2027-05-14
```

---

## 4. Critical Path and Dependencies

```mermaid
flowchart LR
    W0[W0: ERA5 request,<br/>lawyer, accounts] --> IND[Indicators<br/>W1-2]
    W0 --> M0R[Reviewer booked]
    IND --> M0((M0))
    M0R --> M0
    M0 --> NRM[Normalize + score<br/>W3-4]
    DEM[DEM + HAND<br/>W3-4] --> FS[Flood stack v1<br/>W4]
    NRM --> RPT[Risk report E2E<br/>W4-5]
    FS --> RPT
    AUTH[Identity, RLS, keys<br/>W2-4] --> RPT
    RPT --> M1((M1))
    M1 --> SBX[Sandbox, PDF, docs<br/>W6-7]
    SBX --> M2((M2))
    M2 --> BATCH[Batch, webhooks<br/>W8]
    M2 --> SEC[Load + security<br/>W8]
    DPA[DPAs + DPIA<br/>W6-W8] --> M3((M3))
    BATCH --> M3
    SEC --> M3
    S1[Sentinel-1<br/>W4-W8] -.optional for M3.-> M3
    LOAN[MFI loan files<br/>by W10] --> BT[Backtest W10-12]
    M3 --> BT
    BT --> M4((M4))
    M3 --> ON[Onboard pilots 3-5] --> M5((M5))
    M4 --> OUT[Outcome data<br/>accumulates] --> M6((M6))
    M5 --> M7((M7))
    M6 --> M7

    classDef crit fill:#C94444,color:#fff,stroke:#C94444
    class M0,RPT,M1,DPA,M3,LOAN,BT,M4 crit
```

**Critical path (red):** reviewer → M0 → scoring → risk report E2E → M1 → (sandbox) → DPAs + security → M3 → loan files → backtest → M4.

Two items are deliberately **off** the critical path:

1. **Sentinel-1 flood history.** In the TRD it gates M1 (Week 5). Here the flood score runs without `INUND_FREQ` (weight redistributed, confidence lowered, ARCHITECTURE §8.6), and Sentinel-1 lands as data_version `2027.01` before M3 if ready. Launching without it is acceptable but weaker.
2. **Seasonal outlook.** It is P1 (FR-1.6) and labelled beta. It ships at W8 if C3S ingest is stable, otherwise after M3.

The longest external lead times are **legal (DPA, DPIA, NDPC registration)** and **historical loan data from MFIs**. Both start in Week 0/1, not when engineering needs them.

---

## 5. Workstreams and Ownership

| Code | Workstream | Lead role | FTE | Scope |
|---|---|---|---|---|
| **A** | Data pipeline | Geospatial data engineer (GEO) | 1.0 | Ingestion, Zarr/COG, cell index, flood terrain, Sentinel-1, fan-out, publish, tiles |
| **B** | Methodology and validation | Climate data scientist (DS) | 1.0 | `terratrix-scoring` maths, configs, QA gates, outlook, backtest, recalibration, methodology doc |
| **C** | Platform API | Tech lead (TL) + backend engineer (BE) | 2.0 | FastAPI modules, auth, tenancy, metering, batch, PDF, webhooks, privacy |
| **D** | Dashboard and developer experience | Frontend engineer (FE) | 1.0 | Next.js app, BFF, maps, charts, docs site, SDK packaging support |
| **E** | Infra, security, operations | DevOps / SRE (OPS) | 0.5 | AWS accounts, Terraform, CI/CD, observability, load and security tests, runbooks |
| **F** | Compliance and partnerships | Founder / Product owner (PO) | n/a | Lawyer, DPA, DPIA, NDPC, pilot MFIs, loan data, pricing, contracts |
| | External | Agronomist / climate scientist, data protection lawyer, pen-test vendor | part-time | Review and sign-off |

### 5.1 RACI for milestones

| Milestone | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| M0 | DS | TL | External reviewer, GEO, PO | All |
| M1 | TL | TL | GEO, DS, OPS | PO |
| M2 | FE + BE | TL | PO, pilot developers | Pilots |
| M3 | TL + PO | PO | Lawyer, OPS | Pilots, investors |
| M4 | DS | PO | MFIs, external reviewer | Pilots |
| M5 | PO | PO | TL | All |
| M6 | DS | TL | External reviewer | Pilots |
| M7 | PO | PO | TL | Investors |

---

## 6. Week 0: Mobilization

**Dates:** 26 to 30 Oct 2026. **Goal:** remove every long-lead blocker before Week 1.

| # | Task | Owner | Why now |
|---|---|---|---|
| 0.1 | Create Copernicus CDS account and **submit ERA5-Land hourly 2 m temperature and total precipitation requests for 1981 to present, Nigeria + 50 km buffer** | GEO | CDS queues can take days; this is the slowest download |
| 0.2 | AWS Organization, accounts (management, security, pipeline, staging, production), IAM Identity Center, `af-south-1` opt-in, budget alarms | OPS | Region opt-in and account setup can take a day or more |
| 0.3 | GitHub org, monorepo scaffold, branch protection, CODEOWNERS, issue templates, ADR template | TL | |
| 0.4 | Engage data protection lawyer, share PRD §9 and ARCHITECTURE §18 | PO | DPA/DPIA lead time |
| 0.5 | Book external methodology reviewer for 12 or 13 Nov | DS | M0 depends on it |
| 0.6 | Shortlist 8 to 10 MFIs for 5 pilot slots; send pilot one-pager; ask PRD open questions Q1 (crops), Q2 (loan-level data), Q4 (LMS) | PO | LOIs needed by W4 |
| 0.7 | Register domains `terratrix.io` subdomains, SES domain verification (sandbox exit request takes time) | OPS | SES production access approval |
| 0.8 | Start `docs/data-licences.md` with every source in TRD §16, licence text, attribution string | GEO | Blocks nothing yet, but must exist before M3 |
| 0.9 | Write ADRs 001 to 016 as files from ARCHITECTURE §22 and get TL + PO approval on the corrections table (ARCHITECTURE §3) | TL | Decisions needed before code |

**Exit:** ERA5 request in queue, accounts live, repo up, lawyer and reviewer booked, pilot outreach started.

---

## 7. M0: Methodology Freeze v0

**Date:** Fri 13 Nov 2026 (W2). **Owner:** DS.

### 7.1 Objective

Freeze `model_version 1.0` inputs so the pipeline and API can be built against a stable target. "Freeze" means changes after M0 need a written change note and TL + DS approval.

### 7.2 Deliverables

| ID | Deliverable | Workstream | Status |
|---|---|---|---|
| M0-D1 | `packages/scoring/configs/v1.0.yaml` and `calendars/v1.0.yaml`, schema-validated | B | ✅ Done (24 Oct 2026): both files schema-validated; calendar values are a draft awaiting agronomist review (exit criteria) |
| M0-D2 | Indicator functions (SPI, CDD, dry spells, onset, Sen's slope + Mann-Kendall, heat days, Rx5day) with unit tests against hand-computed fixtures | B | ✅ Done (24 Oct 2026): `terratrix_scoring.indicators`, 27 tests |
| M0-D3 | Indicators computed nationwide for drought and heat for maize (one crop end to end), with distribution plots | A + B | 🟡 In progress: drought half done (24 Oct): CHIRPS 1996–2025, provisional AEZ map, 30-season maize drought indicator maps and distributions; north drier than south confirmed. To do: ERA5-Land Tmax download, heat indicator maps |
| M0-D4 | `docs/methodology.md` v0: indicators, normalization, weights, composite floor, bands, confidence, reason codes, planting buckets, limitations | B | ✅ Done (24 Oct 2026): `docs/methodology.md`; external review approved, decisions in §13 |
| M0-D5 | Decisions on ARCHITECTURE §3 items C2 (planting buckets), C3 (historical windows), C8 (season key), Q-T3, Q-T4 | PO + DS | ✅ Done (24 Oct 2026): decisions recorded in `docs/methodology.md` §13 (30-year window only; maize SECOND kept; national SPI baseline; tie rule) |
| M0-D6 | Reference location list: 50 points with expected bands (`pipeline/qa/reference_locations.csv`) | B | 🟡 Draft (24 Oct 2026): 50 points in `pipeline/qa/reference_locations.csv`; flood coordinates and expectations to verify (see `pipeline/qa/README.md`) |
| M0-D7 | Crop list confirmed with at least 2 MFIs (PRD Q1) | PO | 🟡 Provisional (24 Oct 2026): six crops kept; confirmation from 2 MFIs outstanding |
| Parallel | Repo, CI (lint, unit tests), Docker Compose, API skeleton with RFC 9457 errors and health endpoint, Alembic baseline, Next.js shell with brand tokens, identity module started | C, D, E | ✅ Done (25 Oct 2026): repo, CI, Docker Compose, API skeleton, Alembic baseline, Next.js shell with brand tokens, identity module (M1-C1, M1-D2) |

### 7.3 Exit criteria

- [x] External reviewer has reviewed M0-D1 to D4 and either approved or listed changes, all resolved or logged as v1.1 candidates. (Approval reported 24 Oct 2026; decisions in methodology §13.)
- [x] Crop calendars validated for the 6 crops × 6 AEZs (or exceptions logged with reason code `CROP_ATYPICAL_ZONE`). (Approved at review 24 Oct 2026; sorghum south, cassava and yam north flagged atypical.)
- [ ] Maize drought and heat indicator maps look plausible: north drier and hotter than south, known reference points in expected ranges. (Drought: met on 30 seasons, 24 Oct. Heat: waiting for the ERA5-Land download.)
- [x] Planting bucket windows published and agreed. (Methodology §4.3; decisions §13.2, 24 Oct 2026.)
- [x] `v1.0.yaml` tagged `scoring-config-v1.0-rc1` (commit `087167e`, 24 Oct 2026).

### 7.4 Risks and fallback

| Risk | Fallback |
|---|---|
| Reviewer unavailable | Freeze internally, schedule review before M3; treat result as v1.0 patch |
| ERA5 download not complete | Freeze heat methodology on NASA POWER sample; ERA5 in W3 |

---

## 8. M1: Internal Alpha

**Date:** Fri 4 Dec 2026 (W5). **Owner:** TL.

### 8.1 Objective

A single-location risk report works end to end in **staging**, for any point in Nigeria, all 6 crops, all three hazards, from precomputed data, with auth.

### 8.2 Deliverables by workstream

**A. Data pipeline**

| ID | Deliverable | Status |
|---|---|---|
| M1-A1 | CHIRPS and ERA5-Land daily Tmax stored as Zarr (time-contiguous chunks) | 🟡 Partial (15 Nov 2026): CHIRPS 1996–2025 done; ERA5-Land Tmax 6 of 30 years downloaded (1996–2000, 2020), the rest requested from the CDS one year at a time (about 2 hours each in the queue); ERA5 daily precipitation (for source agreement) requested in parallel; yearly NetCDF, Zarr conversion to do. Heat scores publish with `publish --heat` once `compute-heat` has run on all 30 years |
| M1-A2 | H3 res-7 cell index with state, LGA, AEZ, cropland fraction, pixel mappings, `is_border`, `is_lga_split` | 🟡 Mostly done (22 Nov 2026): 192,813 H3 res-7 cells with state, LGA (GRID3 2022), AEZ, CHIRPS/ERA5 pixels, `is_border`, `is_lga_split`; cropland fraction now built (`ingest-worldcover`, `compute-cropland`: ESA WorldCover 10 m class 40, 343 sample points per cell, stored in `ref.grid_cells.cropland_fraction`, `publish --cropland` restricts the percentile scale to cells with at least 5%). 64% of cells qualify; the humid forest zone is almost entirely excluded because WorldCover under-detects small mixed farms there, so it is **not applied to published scores** until methodology R22 is decided |
| M1-A3 | Copernicus DEM GLO-30 mosaic, hydro-conditioned; HAND, distance to river (Strahler ≥ 4), GSW 500 m occurrence | ✅ Done (31 Oct 2026): all of Nigeria, 138 land blocks (5 open-sea blocks skipped), 1 km² channel head, 0.25° block buffer; major rivers checked (HAND 0 and an order-4+ channel within 0–210 m on the Niger and Benue; Kaduna, Sokoto and Hadejia within 0.7 to 1.7 km, coordinates approximate); blocks aligned to the pixel-centred GLO-30 grid (a half-pixel offset in the first run was found and fixed). Known limitation: DIST_RIVER is computed per block, so seams can disagree where a block sees fewer order-4 rivers; across seams the flood sub-score moves 0.15 points on average, 4.7 at the 99th percentile and 14.9 at most, concentrated in the south-west coastal blocks (N05 E004). Fix before v1.1: HydroBASINS tiles or a wider buffer |
| M1-A4 | **Flood stack COG v1** (bands 1 to 4, band 5 nodata until Sentinel-1) | ✅ Done (31 Oct 2026): `tt-pipeline build-flood-stack` → `flood_stack_30m.tif`, 46,800 × 39,600, 6 bands, pixel-interleaved ZSTD, 512 px tiles, 7 overviews, 4.9 GB; bands 5 and 6 empty until Sentinel-1; all bands uint16 (ADR-005 note); decodes with `terratrix_scoring.decode_pixel`; the API reads it at the exact point (M1-C4). To do: upload to S3 with the AWS stack (M1-E1) |
| M1-A5 | Fan-out to `cell_scores`, percentile tables, publish to staging Postgres via the publish protocol (ARCHITECTURE §8.9) as data_version `2026.12` | 🟡 Partial (31 Oct 2026): publish protocol built and run locally (`2026.10-dev2`: drought and flood for maize MAIN, all 192,813 cells, QA gates passed); flood cell scores from 49 samples per cell of the flood stack, flood percentile tables published; median flood score 40, highest in the Niger Delta states, Jigawa, Borno and Anambra, lowest in the uplands. To do: heat (M1-A1), cropland mask for the normalization population, other crops and buckets, the staging run Update 22 Nov: `publish` now takes a directory (`--indicators`) and publishes every crop and bucket in one data version, streaming one combination at a time; MAIN for all six crops built and published locally in 2.5 minutes (1.6 GB, about 270 MB per combination); the other buckets (EARLY, LATE, SECOND, 13 more combinations) are not computed yet. |
| M1-A6 | Pipeline runs as a Step Functions state machine in the pipeline account | ➖ Superseded (22 Nov 2026, ADR 018): AWS-only. The pipeline runs from the command line (`tt-pipeline`, `scripts/climate_stages.sh`) and publishes to the Render database. Revisit scheduling only if runs become frequent |
| M1-A7 | Sentinel-1 change detection validated on a pilot tile (Lokoja confluence, 2022 season) | ⬜ Not started |

**B. Methodology**

| ID | Deliverable | Status |
|---|---|---|
| M1-B1 | Normalization, sub-scores, composite with max-hazard floor, bands, confidence, reasons in `terratrix-scoring`, with property tests | ✅ Done: scoring core with property tests; M0 decisions R16/R18 applied (24 Oct 2026) |
| M1-B2 | Point flood scoring with quantile interpolation and missing-`INUND_FREQ` policy | ✅ Done (31 Oct 2026): `terratrix_scoring.flood` (`decode_pixel`, `score_flood`): decodes the uint16 stack pixel, interpolates against the national quantile tables, redistributes the weight of missing indicators; 6 tests. The API reads the stack at a point once the flood COG and its percentile tables are published (M1-A4, M1-A5) |
| M1-B3 | QA gates (ARCHITECTURE §8.8) implemented and blocking | 🟡 Mostly done (31 Oct 2026): `terratrix_pipeline.qa`: coverage, range, quantile tables, drift vs the active version (with `--method-change`), reference locations, 2022 flood validation (Mann-Whitney), source agreement (warning); coverage, range, tables and drift run and block in `publish`; 7 tests. Reference gate stays non-blocking until the reference rows are verified; flood validation needs flood scores and the list of 2022-affected LGAs; source agreement needs the CHIRPS–ERA5 correlation; golden reports are covered in CI by M1-B4 (scoring level). Update 15 Nov 2026: the source-agreement warning now runs in `publish --agreement` (`compute-agreement` built and checked on synthetic ERA5 data; real ERA5 precipitation downloading), and a pixel-level check against the rainfall stage's own season totals agrees exactly |
| M1-B4 | 20 golden report fixtures | ✅ Done (31 Oct 2026): `packages/scoring/tests/golden/cases.json`, 20 cases (all six crops, every band edge, max-hazard floor for each hazard, dominance ties, missing `INUND_FREQ`, trend significance, low-confidence override) with expected sub-scores, composite, confidence, recommendation and reason codes; `test_golden.py` re-scores them in CI and fails on any change; `regenerate.py` records new outputs for a deliberate model change. Scoring-level for now: full API request fixtures follow once heat and flood are published |

**C. Platform API**

| ID | Deliverable | Status |
|---|---|---|
| M1-C1 | Identity: signup, email verification, login, refresh rotation with reuse detection, password reset | ✅ Done (25 Oct 2026): `/api/v1/auth/*`, `/me`; Argon2id, RS256 JWT, refresh rotation with reuse detection, rate limits, breach check SMTP sender for deployed environments (any provider), tested with a fake server; you still verify your sending domain with the provider. |
| M1-C2 | Tenancy: organizations, memberships, roles; RLS on all tenant tables; tenant isolation test suite running in CI | ✅ Done for the tables that exist (31 Oct 2026): organizations, memberships, API keys, reports, report requests and usage events all have forced RLS, with isolation tests in CI (no context sees nothing, another org sees nothing, owner sees its own). The role matrix of ARCHITECTURE §12.2 lives in `app.modules.tenancy.roles` (15 capabilities × 6 roles), is checked row by row against an independently written copy of the table, and is enforced through scopes and key rules on every route that exists; developers create reports with test keys, not their live session. Open: Q-T5 (credit officer "own + team" view) and the capabilities for features not built yet (batch, portfolio, policy rules, webhooks, members, audit export, compliance); each new tenant table gets its own RLS and isolation test in the migration that adds it |
| M1-C3 | API keys: create, hash, cache, revoke; scopes; rate limit (token bucket); monthly quota counter | ✅ Done (25 Oct 2026): `/api/v1/api-keys`, SHA-256 + RLS lookup, Redis cache with instant revocation, scopes, live-key DPA trigger, sandbox/live host rule, token bucket with RateLimit headers, quota counter (used by reports in M1-C4); dashboard Developers page |
| M1-C4 | `POST /risk-report`, `GET /risk-report/{id}`, `GET /risk-reports`, `GET /crops`, `GET /coverage`, `GET /health` | ✅ Done (16 Nov 2026): all endpoints; drought, flood and heat in the breakdown; flood is read from the 30 m stack at the exact point when `TT_FLOOD_STACK_PATH` is set (5 to 24 ms cold, 0.1 ms warm on the 4.9 GB stack) and falls back to the cell average (`basis: cell_average`) when the stack is unset, unreadable or has no data at the point; composite, dominant hazard, confidence and recommendation once all three hazards are published; tested with seeded data. Real heat data arrives with the ERA5-Land download |
| M1-C5 | Envelope encryption of coordinates, `report_requests` with `purge_after` | ✅ Done (22 Nov 2026): AES-256-GCM per-report data key, context-bound; `report_requests` with `purge_after` from org retention; purge job (`python -m app.maintenance purge`, batches of 10k, audit-logged counts, run daily by the `tt-purge` cron); data keys wrapped by a versioned key ring from `TT_COORDS_KEYS` (rotatable, the wrapped value names its key; the API refuses to start deployed without it, and rejects all-zero keys). Weaker than KMS: the ring is readable from the service environment (ADR 018) |
| M1-C6 | Usage event in the same transaction as the report | ✅ Done (25 Oct 2026): usage event (sandbox / standard / repeat-cell) in the same transaction as the report; quota checked first and released on failure |
| M1-C7 | Default policy rules applied; `policy_version` stored | ✅ Done (16 Nov 2026): reports with all three hazards and published rainfall agreement get confidence (0.30 resolution, 0.30 source agreement, 0.20 completeness, 0.20 Sentinel-1 coverage, minus 0.15 per missing indicator; atypical crops capped at Medium) and the default policy recommendation; composite, confidence and `policy_version` are stored in the report row; `cell_flood_resolution_factor` 0.7 added to the model config (methodology R21); 6 tests. Lands in real reports once heat and agreement are in a published data version (downloads running). Org-specific rule editing is M2 |
| M1-C8 | PII detection on `client_reference`; log redaction middleware; Sentry scrubber | ✅ Done (31 Oct 2026): log redaction; PII detection on `client_reference` (BVN/NIN, phone, email; value never echoed); Sentry scrubber (`app.core.sentry`): off unless `TT_SENTRY_DSN` is set; request bodies, cookies, query strings and stack-frame variables are never collected; every event and breadcrumb is scrubbed of coordinates, client references, credentials, tokens, emails, phones and BVN/NIN-shaped numbers, user reduced to an opaque id; 7 tests |
| M1-C9 | `Idempotency-Key` support (FR-1.8, pulled forward because SDK retries depend on it) | ✅ Done (25 Oct 2026): `Idempotency-Key`: replay returns the same report, different body 409, concurrent duplicate 409 |

**D. Dashboard**

| ID | Deliverable | Status |
|---|---|---|
| M1-D1 | Revised mockups aligned with PRD (ARCHITECTURE §14.6) approved by PO | ⬜ Not started |
| M1-D2 | Login, signup, verify, reset via BFF | ✅ Done (25 Oct 2026): sign-in, sign-up, confirm email, reset via Server Actions; httpOnly cookies; silent refresh in `proxy.ts` |
| M1-D3 | Map explorer: Protomaps basemap, click or type coordinates, crop picker, report panel against staging | ✅ Done (22 Nov 2026): `/explorer`: MapLibre map of Nigeria, click or type coordinates, crop picker, "Score this location" creates a report through a Server Action (the browser never calls the API) and shows composite, band, confidence, the three hazards with how precisely each was measured, recommendation and notices, with a link to the full report; out-of-coverage and quota errors are explained. The basemap is OpenFreeMap (no key), set by `TT_MAP_STYLE_URL`; Protomaps on CloudFront was dropped with AWS. Driven in a real headless browser against the API and real data: map renders, click fills the coordinates and drops a marker, score in 140 to 240 ms warm (first report after a restart about 650 ms), phone width has no horizontal scroll (`scripts/e2e/dashboard.mjs`). MapLibre's worker is served as a static file (a bundler does not emit it) |
| M1-D4 | Report detail page with evidence charts (rainfall history, heat days) | 🟡 Mostly done (22 Nov 2026): `/reports/{id}` with the summary, a card per hazard (score, why, evidence with meters for the share-type values), location and crop, provenance; `/reports` lists reports with cursor pagination. Not done: per-year charts (rainfall history, heat days by season): a report carries averages, not per-year series, so those need the API to return them |

**E. Infra**

| ID | Deliverable | Status |
|---|---|---|
| M1-E1 | Staging stack on Render: Postgres + PostGIS, Redis, API and dashboard services, purge cron, flood-stack disk | 🟡 Partial (22 Nov 2026): `render.yaml` (validated against Render's published schema), generated shared secrets, database bootstrap (roles and extensions, idempotent) and migrations as the pre-deploy command, `scripts/render_secrets.py`, `docs/DEPLOY_RENDER.md`, ADR 018 (replaces the AWS plan, which is in git history at ea8ede2). Simulated end to end locally: fresh single-user database, bootstrap, migrate, API as `tt_app` on `PORT=10000`, smoke test. To do: create the blueprint on Render, upload the flood stack to the disk, publish the data version |
| M1-E2 | CI/CD: PR checks, merge → staging deploy, smoke tests, golden reports, reference locations | 🟡 Partial (22 Nov 2026): PR checks (lint, types, import boundaries, tests including the 20 golden reports, audits, migrations); a CI job that builds both images and boots the API as a deployed environment (staging guards on, `PORT=10000`) against Postgres and Redis, then runs `scripts/smoke.py` and checks the dashboard; Render redeploys each service once checks pass (`autoDeployTrigger: checksPass`), migrations run first. Not done: reference-location checks (need verified rows and a published version), k6 load script Update 22 Nov: identical-bytes re-request and "no coordinate or client reference in any log line" are automated API tests (the log test was checked by deliberately leaking a latitude); `scripts/loadtest.py` (plain Python, many test keys, open loop): 1,200 reports at 20 per second for 60 seconds on one local container, all succeeded, p95 28 ms (run the full 10 minutes against staging). |
| M1-E3 | OpenTelemetry → X-Ray, structured logs, Sentry, API health dashboard | 🟡 Partial: structured JSON logs done; tracing, Sentry, dashboard to do |

### 8.3 Exit criteria

- [ ] For each of the 50 reference locations and all 6 crops, staging returns a valid report that matches the OpenAPI schema. (Open: needs a deployed staging, the verified reference rows, and all six crops published.)
- [ ] Reference locations land in expected bands (QA gate passes) and 2022 flood-affected LGAs score materially higher on flood. (Open: the 50 rows are still draft, and the list of 2022 flood-affected LGAs is not in the repo.)
- [ ] k6 smoke at 20 req/s for 10 minutes: p95 < 500 ms, error rate < 0.1%. (Open: `scripts/loadtest.py` did 1,200 reports at 20 req/s for 60 s on one local container, p95 28 ms, no errors; the 10-minute run against staging is pending.)
- [x] Out-of-coverage (e.g. Cotonou, Lake Chad open water) returns `422 location_out_of_coverage`; border farms within 1 km are accepted. (Met 22 Nov 2026, run against the real published data: Cotonou, open sea and a point 15 km over the Niger border all return 422; two cells 0.8 km outside the border return 201; Lake Chad open water returns 422 because Nigeria's boundary excludes the lake. Caveat: a water body inside the boundary, such as a reservoir, is still scored.)
- [x] Tenant isolation suite passes for every route. (Met 22 Nov 2026: forced Row-Level Security on every tenant table is tested directly, and `test_every_tenant_route_is_isolated_between_organizations` walks every tenant-scoped route from a second organization: single report 404, report list and reference filter empty, key list empty, key revoke refused. In CI.)
- [ ] No coordinate appears in any log line, trace attribute or Sentry event (automated grep test on a staging soak). (Open: met locally by automated tests, including the error paths, and the Sentry scrubber is tested; the staging soak is pending.)
- [x] Re-requesting a report by ID returns a byte-identical payload. (Met 22 Nov 2026: automated test compares the raw bytes of two GETs.)
- [x] Demo: map click in the dashboard produces a report in under 1 s. (Met 22 Nov 2026 in a real browser against the API with real data: 140 to 240 ms warm, about 650 ms for the first report after a restart. Re-check on staging.)

### 8.4 Risks and fallback

| Risk | Fallback |
|---|---|
| HAND quality poor (noisy drainage network near flat floodplains) | Tune threshold against OSM rivers; if still poor, use cell-level flood for M1 and fix by M3 |
| Flood stack S3 reads too slow | Copy stack to Fargate ephemeral storage at start-up (ARCHITECTURE §9.4) |
| Auth slips | M1 demo uses a seeded org and API key; dashboard login lands in W6 |

---

## 9. M2: Sandbox Launch

**Date:** Fri 18 Dec 2026 (W7). **Owner:** FE + BE.

### 9.1 Objective

Pilot MFIs' developers can self-serve: sign up, get a test key, read docs, call the sandbox, and see results in the dashboard, including PDF.

### 9.2 Deliverables

| ID | Deliverable | WS |
|---|---|---|
| M2-C1 | Sandbox host + `livemode=false` (ADR-007), 0-kobo usage events, separate quotas | C |
| M2-C2 | Policy rule sets CRUD with versioning and validation (FR-3.8) | C |
| M2-C3 | Usage endpoint and hourly rollup (FR-3.10) | C |
| M2-C4 | Audit log writer for logins, key events, policy changes, report creation, exports | C |
| M2-C5 | Worker framework, SQS queues + DLQs, PDF worker (WeasyPrint, charts, static map, QR, limitations) (FR-3.6) | C |
| M2-C6 | `GET /risk-report/{id}/pdf` with pre-signed URLs | C |
| M2-C7 | Daily coordinate purge job (CR-6) | C |
| M2-D1 | API keys page (create, label, scope, revoke, show once) (FR-3.9) | D |
| M2-D2 | Usage page (FR-3.10), PDF download button, Test mode toggle | D |
| M2-D3 | Policy rules page (FR-3.8) | D |
| M2-D4 | Public docs site at `docs.terratrix.io`: API reference, getting started, errors, limitations (PRD §10) (FR-5.1) | D |
| M2-D5 | Postman / Bruno collection (FR-5.4) | D |
| M2-A1 | Hazard PMTiles per crop on CloudFront; map layer toggles (FR-3.4) | A + D |
| M2-A2 | C3S seasonal ingest to `outlook_cells` (behind feature flag) | A |
| M2-B1 | Seasonal outlook logic in scoring library | B |
| M2-B2 | Backtest input template and `backtest/preregistration.yaml` committed and tagged **before any partner data** | B |
| M2-E1 | Production stack provisioned (not yet serving live keys), backups and cross-region snapshot copies | E |
| M2-F1 | DPA final draft; DPIA draft; first 2 pilot MFIs selected; loan data request sent with template | F |

### 9.3 Exit criteria

- [ ] An engineer outside the team follows the getting-started guide and makes a successful sandbox call in **< 30 minutes** (PRD KPI).
- [ ] Same sandbox request returns identical scoring fields every time (FR-5.2).
- [ ] PDF contains report ID, model and data versions, timestamp, QR code, 3-decimal coordinates and the limitations statement.
- [ ] Changing policy thresholds changes the recommendation and never the score (FR-1.5), proven by an automated test.
- [ ] At least 2 pilot developers have test keys.
- [ ] Production change freeze for the holiday window announced.

---

## 10. Holiday Window

**Dates:** 21 Dec 2026 to 1 Jan 2027.

| Allowed | Not allowed |
|---|---|
| Long-running Sentinel-1 compute (unattended Spot jobs with checkpointing) | Production launches or live keys |
| Bug fixes to sandbox | Schema migrations in production |
| Documentation, runbooks | |
| Light on-call for sandbox (best effort) | |

---

## 11. M3: Pilot Launch

**Date:** Fri 15 Jan 2027 (W9). **Owner:** TL (technical) and PO (commercial and legal).

### 11.1 Objective

The first 2 MFIs use TerraTrix with live keys on real loan applications, under signed DPAs and a completed DPIA.

### 11.2 Deliverables

| ID | Deliverable | WS |
|---|---|---|
| M3-C1 | Batch jobs: JSON and CSV upload, validation, PII scan, worker, progress, CSV/JSON results (FR-2.1 to 2.3) | C |
| M3-C2 | Webhooks: endpoint registration, signing, delivery table, sweeper, SSRF guard (FR-2.4) | C |
| M3-C3 | Seasonal outlook in API (beta, `include_seasonal_outlook`) (FR-1.6) | C |
| M3-C4 | Live keys gated on `dpa_signed_at` (CR-2) | C |
| M3-D1 | Batch upload UI with progress and downloads | D |
| M3-D2 | Audit log page (FR-3.11, view only; export at M5) | D |
| M3-A1 | Sentinel-1 `INUND_FREQ` and per-season extents; data_version `2027.01` published to staging, QA passed, promoted to production | A + B |
| M3-E1 | Load test: 50 req/s sustained single reports + 10 concurrent 500-row batches | E |
| M3-E2 | Security review: ASVS L2 checklist, ZAP baseline, dependency and image scans clean of high/critical | E |
| M3-E3 | Production alarms, on-call rota, status page, runbooks (ARCHITECTURE §20.4) | E |
| M3-F1 | DPAs signed with pilots 1 and 2 (incl. calibration use, CR-10) | F |
| M3-F2 | DPIA completed and signed off | F |
| M3-F3 | NDPC registration filed (CR-3) | F |
| M3-F4 | Cross-border transfer basis documented (CR-8) | F |
| M3-F5 | Credit officer training session and one-page guide per pilot | F + D |

### 11.3 Exit criteria

See the gate checklist in §18.3. Headline:

- [ ] 2 MFIs have live keys and have created at least 20 live reports each in the first week.
- [ ] Load test passes the NFRs in TRD §27 (p95 < 500 ms at 50 req/s; 500-row batch < 2 min).
- [ ] No open high or critical security findings.
- [ ] DPA, DPIA, NDPC filing, transfer basis: all done and filed in `docs/compliance/`.

### 11.4 Risks and fallback

| Risk | Fallback |
|---|---|
| Sentinel-1 not ready | Launch on data_version `2026.12` (no `INUND_FREQ`), disclose lower flood confidence; publish S1 version in W10 to W11 |
| DPA signed by only 1 MFI | Launch with 1; second joins in W10 |
| Load test fails | Scale tasks, enable ephemeral flood stack copy, add RDS read replica for `ref` lookups |

---

## 12. M4: Backtest Report v1

**Date:** Fri 5 Feb 2027 (W12). **Owner:** DS.

### 12.1 Objective

Answer the most important product question with evidence: **do TerraTrix scores separate higher-default loans from lower-default loans?** Using point-in-time scores and the metrics pre-registered at M2.

### 12.2 Deliverables

| ID | Deliverable | WS |
|---|---|---|
| M4-B1 | Backtest upload validation (FR-6.1): schema, PII rejection, salted loan hash only, amount bands | B + C |
| M4-B2 | As-of pipeline runs per distinct disbursement season (FR-6.2) with leakage test passing | A + B |
| M4-B3 | Metrics: AUC + bootstrap CI, KS, Q4/Q1 ratio, incremental AUC via logistic regression, hazard-season lift, calibration by band, state fixed effects (FR-6.3) | B |
| M4-B4 | Backtest report (PDF + notebook) per MFI and pooled, printing the pre-registration tag | B |
| M4-B5 | Results stored and linked to `model_version` (FR-6.4) | B |
| Parallel C | Python and TypeScript SDKs on PyPI and npm with sandbox integration tests (FR-5.3) | C |
| Parallel C | Portfolio API (cell aggregates, distributions by band, state, LGA, crop) | C |
| Parallel C | MFA (TOTP) with org enforcement (FR-3.2) | C |
| Parallel C | Repeat-cell billing (FR-4.3) | C |
| Parallel C | Compliance page API: retention setting, DSR submission (FR-3.12) | C |
| Parallel D | Portfolio view with map by H3 cell, filters, CSV export (FR-3.7) | D |

### 12.3 Exit criteria

- [ ] Backtest executed on ≥ 2 MFIs' historical loans.
- [ ] Each result is reported against its pre-registered target with confidence intervals and sample sizes, **whether it passes or not**.
- [ ] Where the sample is below 1,000 loans or 100 defaults (TRD §24.6), the report says so prominently.
- [ ] Leakage test (no input after as-of date) passes in CI.
- [ ] Results shared with the participating MFIs in a review meeting.

### 12.4 Decision point after M4

| Outcome | Action |
|---|---|
| Meets targets | Use in sales material; proceed to M6 recalibration to improve further |
| Mixed (e.g. hazard-season lift positive, standalone AUC < 0.60) | Position as hazard-season tool and portfolio concentration view; prioritize recalibration |
| Fails all | Pause sales claims; root-cause (data quality, outcome definition, weights); extend pilot; re-test at M6 |

---

## 13. M5: All Five Pilots Live

**Date:** Fri 19 Feb 2027 (W14). **Owner:** PO.

### 13.1 Deliverables

| ID | Deliverable | WS |
|---|---|---|
| M5-F1 | DPAs and onboarding for pilots 3, 4, 5 | F |
| M5-C1 | Monthly invoice generation (manual send) matching the ledger (FR-4.5) | C |
| M5-C2 | DSR processor with tombstones and deletion certificates (CR-7) | C |
| M5-C3 | Audit log CSV export (FR-3.11) | C |
| M5-D1 | Compliance page UI (FR-3.12) | D |
| M5-E1 | Weekly model drift job and model dashboard | E + B |
| M5-B1 | Backtest for MFIs 3 to 5 as their data arrives | B |

### 13.2 Exit criteria

- [ ] 5 MFIs with live keys, each with ≥ 50 live reports in the last 2 weeks.
- [ ] At least 1 MFI integrated via API or batch (not just dashboard).
- [ ] Usage page totals equal the ledger for every org (automated reconciliation check).
- [ ] Pilot health review: weekly usage, support tickets, NPS-style feedback collected.

---

## 14. M6: Recalibration v1.1

**Date:** Fri 2 Apr 2027 (W20). **Owner:** DS.

### 14.1 Work

| Week | Work |
|---|---|
| W15 to W16 | Collect outcome updates from pilots; merge with historical backtest data; data quality report |
| W17 to W18 | Fit regularized logistic regression with MFI fixed effects (TRD §24.5); grouped cross-validation by MFI and year; constrain weights non-negative and summing to 1 |
| W18 to W19 | External reviewer reads results; produce `v1.1.yaml` + methodology changelog |
| W19 | Full pipeline run with `model_version 1.1`; QA; golden report diff review |
| W20 | Release `1.1` to production **as opt-in per org**; default remains 1.0 until each pilot's risk manager approves the switch |

### 14.2 Exit criteria

- [ ] Out-of-sample AUC of 1.1 > 1.0 on the same folds (otherwise 1.1 is not released, per TRD §24.5).
- [ ] Old reports still return their original `model_version` payload.
- [ ] Each pilot informed with a one-page "what changed and why".
- [ ] Switching default to 1.1 happens before peak origination only with written pilot approval.

### 14.3 Other work in W15 to W20

- Privacy mode (`h3_cell` input) (FR-1.9, P2).
- External penetration test (W18 to W19) and remediation.
- Performance and cost review; RDS sizing decision.
- Outlook promoted from beta if skill evaluation acceptable.

---

## 15. M7: Paid Conversion

**Date:** Fri 14 May 2027 (W26). **Owner:** PO.

### 15.1 Work

| Week | Work |
|---|---|
| W21 to W22 | Pricing validation interviews with each pilot (₦2,000 standard, ₦500 repeat, subscription tiers); usage-based cost estimates per MFI from the ledger |
| W22 to W23 | Commercial proposals; SLA document (99.5% availability, support hours); Enterprise asks (SSO, IP allowlist) logged for Phase 2 |
| W23 to W24 | DR drill (restore in eu-west-1), pen-test fixes verified, ASVS L2 evidence pack |
| W24 to W26 | Contracts signed; plans switched to take effect at each pilot's 6-month expiry; Phase 2 plan approved |

### 15.2 Exit criteria

- [ ] ≥ 3 of 5 MFIs have signed paid agreements.
- [ ] Pen test: no open high or critical findings.
- [ ] DR drill completed within RTO 4 h, report filed.
- [ ] Phase 2 roadmap and budget approved.

---

## 16. Week-by-Week Plan

| Week | A. Data pipeline | B. Methodology | C. Platform API | D. Dashboard / DX | E. Infra / Sec | F. Compliance / Partners |
|---|---|---|---|---|---|---|
| **W0** | ERA5 request; licence register | Book reviewer | Repo scaffold, ADRs | Review mockups vs PRD | AWS accounts, region opt-in | Lawyer engaged; MFI outreach |
| **W1** | CHIRPS archive ingest; boundaries; AEZ digitization; H3 cell index v0 | Indicator functions + unit tests; crop calendars v0 | Core: settings, DB, errors, logging redaction, OTel; Alembic baseline (all schemas); health | Mockup revision; Next.js shell, tokens, shadcn theme | Terraform base: network, ECR, S3, KMS; CI lint + test | DPA template; DPIA kickoff; crop question to MFIs |
| **W2** | ERA5 daily Tmax Zarr; WorldCover cropland; DEM download | Nationwide maize indicators; methodology.md v0; **reviewer session** | Identity (signup, verify, login, refresh); tenancy + RLS | Auth pages via BFF; app layout | Staging: RDS, Redis, ECS, ALB, WAF; OIDC deploys | Data licences doc; LOIs |
| **M0** | | **13 Nov: Methodology freeze v0** | | | | |
| **W3** | HAND (basin tiles); distance to river; GSW 500 m; drainage tuning | Normalization, percentiles, sub-scores, composite, bands, confidence, reasons; property tests | API keys, scopes, rate limit, quotas; tenant isolation suite | Map explorer: basemap, H3 layer prototype | Pipeline account, Step Functions skeleton, Spot env | LOIs continue |
| **W4** | Flood stack COG v1; cell flood fallback; quantiles; S1 pilot tile | Point flood scoring; QA gates; golden reports | `create_report` E2E: lookup, border check, flood sampler, finish, policy, encryption, ledger | Report detail + evidence charts | Observability baseline; integration tests with LocalStack | ≥ 2 LOIs signed |
| **W5** | Full pipeline on Step Functions → `2026.12`; **S1 nationwide run starts** | Reference location review; methodology v1.0 draft | Idempotency, PII detection, crops/coverage, latency tuning; k6 smoke | Map click → staging report | Staging CD, synthetic checks | DPA draft to pilots |
| **M1** | | | **4 Dec: Internal alpha** | | | |
| **W6** | Hazard PMTiles; C3S ingest; S1 continues | Outlook logic; backtest template | Sandbox livemode; policy CRUD; usage; audit writer; workers + SQS; PDF worker; purge | Keys page; usage page; PDF download | Prod stack Terraform | DPIA draft; loan data request + template |
| **W7** | S1 continues | **Pre-registration tagged** | OpenAPI public spec; PDF polish; webhook design | Policy page; docs site; Postman; getting-started guide | Prod provisioned, backups, snapshot copies | Pilot developers onboarded to sandbox |
| **M2** | | | | **18 Dec: Sandbox launch** | | |
| *Holiday* | *S1 unattended compute* | | *Sandbox fixes only* | *Docs* | *Runbooks* | |
| **W8** | S1 QA; 2022 validation; `2027.01` to staging | QA review of `2027.01` | Batch jobs; webhooks; outlook beta; live-key DPA gate | Batch UI; audit page | **Load test; security review** | DPAs signed (1 to 2); DPIA done; NDPC filed |
| **W9** | Promote `2027.01` to prod | Hypercare: score sanity on live traffic | Hypercare; bug fixes | Hypercare; training material | Go-live; on-call | Training sessions |
| **M3** | | | | | | **15 Jan: Pilot launch** |
| **W10** | As-of runs | Backtest runner; MFI 1 data cleaning | SDKs (Py, TS); portfolio API | Portfolio view | Cost review | Pilots 3 to 4 DPAs; chase loan files |
| **W11** | As-of runs (MFI 2) | Backtest MFIs 1, 2 | MFA; repeat-cell billing; compliance API | Portfolio filters, export; MFA UI | Alarm tuning | Pilot 5 DPA |
| **W12** | | **Backtest report v1** | SDK publish | Compliance page start | | Results review with MFIs |
| **M4** | | **5 Feb: Backtest v1** | | | | |
| **W13** | | Backtest MFIs 3 to 5 (as data arrives) | Invoices; DSR processor; audit export | Compliance page | Drift job | Onboard pilots 3 to 5 |
| **W14** | | | Hardening | Hardening | | **All 5 live** |
| **M5** | | | | | | **19 Feb** |
| **W15 to W16** | S1 refresh plan; data refresh before main season | Outcome data merge | Privacy mode (FR-1.9) | UX fixes from pilot feedback | | Pilot health reviews |
| **W17 to W19** | v1.1 pipeline run | Recalibration fit, review | Performance, cost | Co-branding spike (if Q-T7 yes) | **Pen test** | |
| **W20** | Publish v1.1 data | **v1.1 release (opt-in)** | | | Pen-test fixes | Pilot approvals for v1.1 |
| **M6** | | **2 Apr** | | | | |
| **W21 to W26** | Pre-season data refresh | Monitor v1.1 adoption | Enterprise asks triage; Phase 2 design | Phase 2 design | **DR drill**, ASVS evidence | Pricing validation, contracts |
| **M7** | | | | | | **14 May: Paid conversion** |

---

## 17. Requirements Traceability

Every PRD functional and compliance requirement mapped to its delivery milestone. Priority from PRD §7.

| Req | Summary | Priority | Milestone | Week |
|---|---|---|---|---|
| FR-1.1 | `POST /risk-report` | P0 | M1 | W4 |
| FR-1.2 | Coverage check with 1 km buffer | P0 | M1 | W4 |
| FR-1.3 | Full response schema | P0 | M1 | W4 to W5 |
| FR-1.4 | Reason codes | P0 | M1 | W3 to W4 |
| FR-1.5 | Policy-based recommendation | P0 | M1 (default rules), M2 (tenant rules) | W4, W6 |
| FR-1.6 | Seasonal outlook | P1 | M3 (beta) | W8 |
| FR-1.7 | Versions, immutability | P0 | M1 | W4 |
| FR-1.8 | Idempotency-Key | P1 | M1 (pulled forward) | W5 |
| FR-1.9 | Privacy mode (H3 input) | P2 | After M5 | W15 to W16 |
| FR-2.1 | Batch upload ≤ 500 | P0 | M3 | W8 |
| FR-2.2 | Async status | P0 | M3 | W8 |
| FR-2.3 | CSV / JSON results | P0 | M3 | W8 |
| FR-2.4 | Signed webhooks | P1 | M3 | W8 |
| FR-3.1 | Email login, JWT + refresh | P0 | M1 | W2 |
| FR-3.2 | MFA | P1 | M4 | W11 |
| FR-3.3 | Multi-tenant roles | P0 | M1 | W2 to W3 |
| FR-3.4 | Interactive map, hazard layers | P0 | M1 (map), M2 (layers) | W3 to W5, W6 |
| FR-3.5 | Report detail + charts | P0 | M1 | W4 |
| FR-3.6 | PDF | P0 | M2 | W6 to W7 |
| FR-3.7 | Portfolio view | P1 | M4 | W10 to W11 |
| FR-3.8 | Policy rules page | P0 | M2 | W6 to W7 |
| FR-3.9 | API key management | P0 | M2 | W6 |
| FR-3.10 | Usage page | P0 | M2 | W6 |
| FR-3.11 | Audit log | P1 | M3 (view), M5 (export) | W8, W13 |
| FR-3.12 | Compliance page | P1 | M5 | W11 to W13 |
| FR-4.1 | Append-only ledger | P0 | M1 | W4 |
| FR-4.2 | Rate limits, quotas | P0 | M1 | W3 |
| FR-4.3 | Repeat-cell pricing | P1 | M4 | W11 |
| FR-4.4 | Plans | P0 | M2 | W6 |
| FR-4.5 | Monthly invoices | P1 | M5 | W13 |
| FR-5.1 | API docs | P0 | M2 | W7 |
| FR-5.2 | Deterministic sandbox | P0 | M2 | W6 |
| FR-5.3 | SDKs | P1 | M4 | W10 to W12 |
| FR-5.4 | Postman / Bruno | P1 | M2 | W7 |
| FR-6.1 | Anonymized loan upload | P0 | M4 | W10 |
| FR-6.2 | Point-in-time scoring | P0 | M4 | W10 to W11 |
| FR-6.3 | Backtest report | P0 | M4 | W12 |
| FR-6.4 | Calibration storage | P1 | M4 / M6 | W12, W20 |
| CR-1 | Coordinates as personal data | n/a | M1 | W4 |
| CR-2 | DPA before live keys | n/a | M3 | W8 |
| CR-3 | NDPC registration | n/a | M3 | W8 |
| CR-4 | DPIA | n/a | M3 | W8 |
| CR-5 | No identifiers accepted | n/a | M1 (API), M3 (batch), M4 (backtest) | W5, W8, W10 |
| CR-6 | Retention + purge | n/a | M2 | W6 |
| CR-7 | Export and deletion within 30 days | n/a | M5 | W13 |
| CR-8 | Cross-border transfer basis | n/a | M3 | W8 |
| CR-9 | Decision-support disclaimers | n/a | M1 (API), M2 (PDF, docs) | W4, W7 |
| CR-10 | Calibration use in DPA | n/a | M3 | W8 |

**Note on P0 vs milestone.** PRD §7 defines P0 as "required for pilot launch". All P0 items land by M3 **except** FR-6.x (backtest), which by its nature needs pilot data and is scheduled for M4 as the PRD milestones also imply.

---

## 18. Go / No-Go Gate Checklists

### 18.1 M0 gate

- [x] Reviewer feedback resolved or logged
- [x] `v1.0.yaml` and calendars tagged `rc1`
- [x] Planting buckets and historical windows agreed (ARCHITECTURE C2, C3)
- [ ] Crop list confirmed with ≥ 2 MFIs (Open: six crops kept provisionally; MFI confirmation outstanding.)

### 18.2 M1 gate

- [ ] All M1 exit criteria in §8.3 checked
- [ ] Golden reports and reference locations green in CI
- [ ] No P0 bug open against the risk report endpoint

### 18.3 M3 gate (production launch: strictest)

**Product and data**

- [ ] Production data_version passed all blocking QA checks and was promoted by two approvers
- [ ] Limitations statement (PRD §10) present in docs, dashboard and PDF
- [ ] Decision-support disclaimer in every response and PDF (CR-9)

**Engineering**

- [ ] Load test passed (50 req/s, p95 < 500 ms; 10 concurrent batches)
- [ ] Tenant isolation suite 100% green on production build
- [ ] Coordinate redaction verified on production logs (automated check)
- [ ] Backups verified by a test restore
- [ ] Blue/green rollback rehearsed in staging
- [ ] Alarms routed to on-call; runbooks exist for every alarm

**Security**

- [ ] ASVS L2 checklist complete; exceptions risk-accepted by TL and PO
- [ ] No open high or critical findings from ZAP, `pip-audit`, `npm audit`, ECR scans
- [ ] Secrets only in Secrets Manager; GitHub OIDC only (no static AWS keys)

**Compliance**

- [ ] DPA signed with each live tenant (`dpa_signed_at` set)
- [ ] DPIA signed off
- [ ] NDPC registration filed
- [ ] Cross-border transfer basis documented
- [ ] `docs/data-licences.md` complete with attribution strings shown in docs and PDF

**Support**

- [ ] Support channel and hours published to pilots
- [ ] Credit officer guide delivered; training held
- [ ] Status page live

### 18.4 M6 gate (model release)

- [ ] Out-of-sample AUC improvement shown on grouped CV
- [ ] External reviewer read-out
- [ ] Golden report diffs reviewed and explained
- [ ] Opt-in mechanism tested; 1.0 reports unchanged

### 18.5 M7 gate

- [ ] ≥ 3 paid contracts signed
- [ ] Pen test clean of high/critical
- [ ] DR drill report filed

---

## 19. Delivery Risk Register

| # | Risk | Likelihood | Impact | Early warning | Mitigation | Owner |
|---|---|---|---|---|---|---|
| R1 | ERA5-Land downloads delayed by CDS queue | Medium | High (heat hazard) | Request not running by W1 | Submit in W0; split into yearly requests; NASA POWER fallback for dev | GEO |
| R2 | HAND / drainage network noisy on flat floodplains (Niger-Benue) | Medium | High | Reference flood points not HIGH in W4 | Tune threshold vs OSM rivers; burn known river lines into DEM; consult hydrologist | GEO |
| R3 | Sentinel-1 processing larger than estimated | High | Medium (off critical path) | Pilot tile takes > 1 h | Process only peak months (Aug to Oct); 30 m output; Spot with checkpointing; launch without it | GEO |
| R4 | External reviewer unavailable or late | Medium | High | No confirmed date by W0 | Book two candidates; internal freeze with later review | DS |
| R5 | MFIs slow to sign DPAs | High | High | No DPA redlines by W6 | Start legal in W0; simple DPA; escalate via MFI CEO sponsor | PO |
| R6 | MFIs cannot share clean historical loan data | High | High (M4) | No file by W10 | Simple template; accept partial data; on-site help cleaning; start with strongest partner | PO + DS |
| R7 | Backtest sample too small for conclusions | High | Medium | < 1,000 loans pooled | Pool across MFIs; emphasize hazard-season lift; extend to M6 | DS |
| R8 | Mockup-driven scope creep (global assets, financial impact) | Medium | Medium | Tickets referencing mockup suite | Mockup revision in W1 (ARCHITECTURE §14.6); PO approves UI scope | PO + FE |
| R9 | Small team, key-person dependency (GEO, DS) | Medium | High | Sick leave / attrition | Pair on pipeline; runbooks for every pipeline stage; fixture region for reproducibility | TL |
| R10 | Holiday slowdown spills over | Medium | Medium | W8 velocity < 70% | Front-load M3 prep in W6 to W7; keep W8 scope minimal | TL |
| R11 | Latency target missed due to S3 COG reads from Cape Town | Low | Medium | p95 > 300 ms in W5 smoke | Ephemeral local copy of flood stack | TL |
| R12 | RDS undersized for `cell_scores` | Medium | Low | Buffer cache hit < 95% in load test | `hist_window` = 30 only; compact indicators; r6g.large | OPS |
| R13 | Hosting region rejected by a pilot (data residency) | Low | High | Raised during DPA | Document transfer basis early; architecture is region-portable via Terraform | PO |
| R14 | Licence problem discovered for a data source | Low | Medium | `data-licences.md` review | Alternatives per hazard in TRD §16; precomputed data keeps service running | GEO |
| R15 | Outlook skill too low to be useful | Medium | Low | Skill evaluation in W15 | Keep beta label; do not use in default policy | DS |

---

## 20. Definition of Done

A ticket is done when:

1. Code merged to `main` with review from at least one other engineer (two for `packages/scoring` and `privacy/`).
2. Unit tests added; scoring changes include property tests; coverage on changed files ≥ 80%.
3. OpenAPI committed and regenerated clients compile (dashboard, SDKs).
4. Tenant isolation suite and golden reports pass.
5. Migrations are backward compatible (expand/contract).
6. Logs reviewed for redaction (no coordinates, no `client_reference`).
7. Metrics, traces and alarms added for new endpoints or jobs.
8. Docs updated: API reference, methodology (if scoring), runbook (if new operational behaviour), ADR (if architectural).
9. Deployed to staging and smoke-tested.
10. For UI: keyboard-accessible, band shown as text + colour + icon, tested on a low-end Android profile.

---

## 21. Cadence and Governance

| Ritual | Frequency | Who | Output |
|---|---|---|---|
| Sprint planning | Every 2 weeks (Monday) | Team | Sprint goal tied to the next milestone |
| Daily stand-up | Daily, 15 min | Team | Blockers |
| Workstream sync (A + B) | Twice weekly | GEO, DS | Pipeline and methodology alignment |
| Demo | End of each sprint | Team + PO | Working software in staging |
| Milestone gate review | At each milestone | TL, PO, relevant leads | Go / no-go against §18 |
| Pilot health review | Weekly from M3 | PO + TL | Usage, issues, feedback |
| Model governance | Before any `model_version` or `data_version` promotion | DS, TL, (reviewer for model) | Signed promotion record |
| Risk review | Every 2 weeks | TL + PO | Updated §19 |
| Architecture review | When an ADR is proposed | TL + leads | ADR accepted / rejected |

Sprints (2 weeks): S1 = W1 to W2 (M0), S2 = W3 to W4, S3 = W5 to W6 (M1 mid-sprint), S4 = W7 + W8 (M2, holiday between), S5 = W9 to W10 (M3), S6 = W11 to W12 (M4), S7 = W13 to W14 (M5), then S8 to S13 through W26.

---

## 22. Phase 2 and Phase 3 Roadmap

Indicative; refined after M7 based on pilot feedback and backtest results.

### 22.1 Phase 2 (about June to December 2027)

| Theme | Items | PRD ref |
|---|---|---|
| Billing | Paystack payment links and automated invoicing; self-serve plan changes | FR-4.5, §6 |
| Scale | Batch up to 10,000 rows (chunked parallel workers); read replica for `ref` | §6 |
| In-season monitoring | MODIS/Sentinel-2 NDVI anomalies, flood event alerts per portfolio cell, notification channels | §6 |
| Portfolio | Exposure limits per state/LGA/hazard, alerts when concentration exceeds policy | §6 |
| Geography | Ghana and Niger: boundaries, AEZs, crop calendars, normalization population per country | §6 |
| Input | Plot polygon input (zonal flood statistics over the plot) | §6 |
| Branding | Co-branded PDFs per tenant | §6 |
| SDKs | PHP and Java | §6 |
| Validation | Self-serve backtest for clients | §6 |
| Enterprise | SSO (SAML/OIDC), IP allowlists, custom crops and zones, SLA tiers | §8 |
| Localization | Hausa, Yoruba, Igbo reason texts; French for Niger | TRD §27 |
| Events | More webhook events (report.created, data_version.published, alert.triggered) | §6 |

### 22.2 Phase 3 (2028)

- Wider West Africa coverage (Senegal, Mali, Burkina Faso, Côte d'Ivoire, Benin, Togo).
- Climate projection layer (CMIP6-downscaled) for longer-tenor lending, reported separately like the outlook.
- Outcome-data network effects: per-zone calibrated models as the outcome dataset grows.
- Consider splitting `risk` scoring into a dedicated service if team and load justify it (ADR-001 revisited).
