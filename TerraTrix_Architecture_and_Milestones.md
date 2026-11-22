# TerraTrix: Architecture and Milestones

| Field | Value |
|---|---|
| Product | TerraTrix, Climate Risk Intelligence API and Dashboard |
| Document | Architecture Specification and Delivery Plan |
| Version | 0.1 (draft) |
| Derived from | `TerraTrix_PRD_TRD_v2.0.md` (PRD/TRD v2.0) |
| Status | Draft for engineering and co-founder review |
| Last updated | 23 October 2026 |

This document has two parts:

- **Part 1: System Architecture** (sections 1 to 23) explains how TerraTrix is built.
- **Part 2: Delivery Plan and Milestones** (sections 24 to 45) explains when and in what order it is built.

References like "TRD §18" or "PRD §7" point to the PRD/TRD file. A bare "§9.4" points to a section of this document.

---

## Table of Contents

**Part 1: System Architecture**

1. [Architecture at a Glance](#1-architecture-at-a-glance)
2. [Architectural Drivers](#2-architectural-drivers)
3. [Clarifications and Corrections to TRD v2.0](#3-clarifications-and-corrections-to-trd-v20)
4. [System Context (C4 Level 1)](#4-system-context-c4-level-1)
5. [Containers (C4 Level 2)](#5-containers-c4-level-2)
6. [Codebase and Module Architecture](#6-codebase-and-module-architecture)
7. [The Scoring Core (`terratrix-scoring`)](#7-the-scoring-core-terratrix-scoring)
8. [Offline Data Pipeline Architecture](#8-offline-data-pipeline-architecture)
9. [Online Serving Architecture](#9-online-serving-architecture)
10. [Asynchronous Workloads: Batch, PDF, Webhooks, Purge](#10-asynchronous-workloads-batch-pdf-webhooks-purge)
11. [Data Architecture](#11-data-architecture)
12. [Identity, Access and Tenancy](#12-identity-access-and-tenancy)
13. [Metering, Quotas and Billing](#13-metering-quotas-and-billing)
14. [Dashboard (Frontend) Architecture](#14-dashboard-frontend-architecture)
15. [Developer Experience Architecture](#15-developer-experience-architecture)
16. [Backtesting Architecture](#16-backtesting-architecture)
17. [Security Architecture](#17-security-architecture)
18. [Privacy Architecture](#18-privacy-architecture)
19. [Infrastructure and Deployment Topology](#19-infrastructure-and-deployment-topology)
20. [Observability, SLOs and Operations](#20-observability-slos-and-operations)
21. [Resilience, Failure Modes and Disaster Recovery](#21-resilience-failure-modes-and-disaster-recovery)
22. [Architecture Decision Records (ADR log)](#22-architecture-decision-records-adr-log)
23. [Open Technical Questions](#23-open-technical-questions)

**Part 2: Delivery Plan and Milestones**

24. [Planning Assumptions](#24-planning-assumptions)
25. [Milestone Summary](#25-milestone-summary)
26. [Timeline (Gantt)](#26-timeline-gantt)
27. [Critical Path and Dependencies](#27-critical-path-and-dependencies)
28. [Workstreams and Ownership](#28-workstreams-and-ownership)
29. [Week 0: Mobilization](#29-week-0-mobilization)
30. [M0: Methodology Freeze v0](#30-m0-methodology-freeze-v0)
31. [M1: Internal Alpha](#31-m1-internal-alpha)
32. [M2: Sandbox Launch](#32-m2-sandbox-launch)
33. [Holiday Window](#33-holiday-window)
34. [M3: Pilot Launch](#34-m3-pilot-launch)
35. [M4: Backtest Report v1](#35-m4-backtest-report-v1)
36. [M5: All Five Pilots Live](#36-m5-all-five-pilots-live)
37. [M6: Recalibration v1.1](#37-m6-recalibration-v11)
38. [M7: Paid Conversion](#38-m7-paid-conversion)
39. [Week-by-Week Plan](#39-week-by-week-plan)
40. [Requirements Traceability](#40-requirements-traceability)
41. [Go / No-Go Gate Checklists](#41-go--no-go-gate-checklists)
42. [Delivery Risk Register](#42-delivery-risk-register)
43. [Definition of Done](#43-definition-of-done)
44. [Cadence and Governance](#44-cadence-and-governance)
45. [Phase 2 and Phase 3 Roadmap](#45-phase-2-and-phase-3-roadmap)

---

# PART 1: SYSTEM ARCHITECTURE

> **How to read this document.** The PRD/TRD defines *what* TerraTrix must do and the main technology choices. Part 1 defines *how the pieces fit together*: module boundaries, data flows, contracts between components, runtime topology, failure behaviour, and the decisions (ADRs) behind them. Where it refines or corrects the TRD, it says so explicitly in [§3](#3-clarifications-and-corrections-to-trd-v20) and in the ADR log ([§22](#22-architecture-decision-records-adr-log)). Section references like "TRD §18" point to the PRD/TRD file.

---

## 1. Architecture at a Glance

TerraTrix is a **precompute-and-lookup** system with two halves that share one scoring library:

1. **Offline half (the "factory").** A batch pipeline ingests open climate and terrain datasets, computes hazard indicators for every grid cell in Nigeria for every supported crop, normalizes them against national farmland, and publishes an immutable, versioned set of score tables (`data_version`) plus a national 30 m flood raster stack.
2. **Online half (the "shop front").** A stateless FastAPI service authenticates the caller, converts the coordinate to an H3 cell, looks up precomputed cell scores, samples the 30 m flood stack at the exact point, finishes the composite score, applies the tenant's policy rules, and writes an immutable report. No external data provider is called at request time.

Both halves import the same Python package, **`terratrix-scoring`**, so the maths that produced the cell tables in the pipeline is the same maths that finishes the score online and that rebuilds scores in backtests.

```mermaid
flowchart LR
    subgraph Offline["OFFLINE (hours, scheduled)"]
        SRC[Open datasets] --> PIPE[Pipeline stages 1-9]
        PIPE --> PUB[Publish data_version]
    end
    subgraph Shared["SHARED LIBRARY"]
        LIB[[terratrix-scoring<br/>indicators, normalize, score,<br/>confidence, reasons, policy]]
    end
    subgraph Online["ONLINE (milliseconds, per request)"]
        REQ[POST /risk-report] --> LOOKUP[Cell lookup + 30 m point sample]
        LOOKUP --> FINISH[Finish score + policy]
        FINISH --> RPT[Immutable report]
    end
    PUB -->|cell_scores, percentile tables, flood COG stack| LOOKUP
    LIB -.used by.-> PIPE
    LIB -.used by.-> FINISH
    LIB -.used by.-> BT[Backtest runner]
```

### 1.1 Key decisions in one table

| # | Decision | Why | ADR |
|---|---|---|---|
| 1 | Modular monolith: one FastAPI service + one worker service + one Next.js app | Small team, one deployable for the API, strict internal module boundaries so it can be split later | ADR-001 |
| 2 | One shared scoring library used by pipeline, API and backtest | Prevents "two implementations of the model" drift, which would break reproducibility | ADR-002 |
| 3 | Compute indicators at each dataset's native pixel, then fan out to H3 res-7 cells | ~30k CHIRPS pixels and ~11k ERA5 pixels instead of ~180k H3 cells: 5 to 15× less compute | ADR-003 |
| 4 | Season handled as discrete **planting buckets**, not arbitrary dates | Makes full precomputation possible | ADR-004 |
| 5 | All 30 m flood layers packed into **one multi-band COG** | One windowed read per request instead of five | ADR-005 |
| 6 | Coverage and admin lookup from the H3 cell table; PostGIS only for border cells | Removes a spatial query from the hot path for about 97% of requests | ADR-006 |
| 7 | Sandbox = same production deployment with `livemode=false` (Stripe model) | No second full environment to run and keep in sync | ADR-007 |
| 8 | Dashboard uses a thin BFF in Next.js; JWTs never reach browser JavaScript | Avoids cross-site cookie problems and token theft through XSS | ADR-008 |
| 9 | Pipeline compute runs in `eu-west-1` near Copernicus data; serving runs in `af-south-1` | Pipeline handles no personal data; cheaper spot capacity and faster downloads | ADR-009 |
| 10 | Step Functions orchestrates pipeline stages as ECS tasks | Managed, visual, retryable DAG with no orchestrator server to run | ADR-010 |
| 11 | Reports are immutable, deletions leave a **tombstone** | Satisfies both immutability (CBN audit) and NDPA deletion requests | ADR-011 |
| 12 | Usage event is written in the **same transaction** as the report | Ledger can never disagree with created reports | ADR-012 |

---

## 2. Architectural Drivers

### 2.1 Quality attributes (ranked)

When two attributes conflict, the higher-ranked one wins.

| Rank | Attribute | Concrete scenario | Target |
|---|---|---|---|
| 1 | **Correctness and reproducibility** | An auditor re-requests report `rpt_X` 3 years later after two model upgrades | Byte-identical payload. Regenerating from stored versions gives the same scores. |
| 2 | **Privacy** | A database snapshot leaks | No plaintext farm coordinates. No direct identifiers anywhere. |
| 3 | **Tenant isolation** | A bug in a route forgets an `org_id` filter | Postgres RLS still returns zero foreign rows. |
| 4 | **Latency** | Credit officer clicks the map on a 4G connection | p95 server time < 500 ms, click-to-render < 1 s |
| 5 | **Availability** | Copernicus or NASA is down for a week | Zero impact on the API |
| 6 | **Operability** | One engineer on call | Every alert has a runbook. Deploys are one click with automatic rollback. |
| 7 | **Cost** | Pilot phase, 5 tenants | Steady-state AWS spend in the low hundreds to about USD 1,000 per month |
| 8 | **Evolvability** | Add Ghana, add a crop, add a hazard | Config and data change, not a rewrite |

### 2.2 Constraints

| Constraint | Source | Architectural consequence |
|---|---|---|
| Scoring must be Python | TRD §15 | API is FastAPI. Any future NestJS service calls it internally. |
| No Google Earth Engine in production | TRD §16 | All processing reproducible from open sources on our own compute |
| Exact coordinates are personal data | PRD CR-1 | Cell-keyed design throughout, field encryption, purge |
| No direct identifiers accepted | PRD CR-5 | PII detector on every inbound text field and upload |
| Decision support only | PRD CR-9 | Policy engine separated from model; disclaimers in every surface |
| Small team (assume 4 to 5 engineers) | Planning assumption | Managed services, a monolith, few moving parts |

---

## 3. Clarifications and Corrections to TRD v2.0

While turning the TRD into an architecture, the following gaps or inconsistencies came up. Each one has a proposed resolution that the rest of this document assumes. **These need sign-off from the product owner at M0.**

| # | Issue in TRD v2.0 | Impact | Proposed resolution | Where |
|---|---|---|---|---|
| C1 | TRD §14.1 says "roughly 30,000 land cells" at CHIRPS resolution, but the system keys on **H3 res 7 (~5.16 km²)**. Nigeria (~924,000 km²) is about **180,000 H3 res-7 cells**, not 30,000. | Storage, pipeline run time and cache sizing are about 6× higher than implied | Compute at native pixels (~30k CHIRPS, ~11k ERA5), fan out to 180k H3 cells (ADR-003). Sizing in §11.5. | §7, §8 |
| C2 | `season_start` is any date, but cell scores are precomputed. A precomputed table cannot cover every possible start date. | Either latency (compute on the fly) or unbounded storage | Map `season_start` to a **planting bucket** (`EARLY`, `MAIN`, `LATE`, plus `SECOND` for cowpea and bimodal south) per zone and crop. Response returns the bucket used. (ADR-004) | §7.3 |
| C3 | `historical_years` accepts any integer 10 to 30. Each value needs its own percentile tables. | 21× storage and pipeline time | Accept **{10, 20, 30}** only in MVP. Other values return `422 validation_error`. Document in API reference. | §7.3 |
| C4 | Point flood score needs point values converted to national percentiles, but the TRD only stores cell-level percentile tables. | Point flood score undefined | Pipeline publishes **national quantile arrays** (101 points) per 30 m layer over cropland pixels. API interpolates at request time. | §7.4 |
| C5 | `usage_events.report_id` references `risk_reports`, but deletion requests (CR-7) must delete reports, and the ledger is append-only. | FK violation or ledger mutation | Deleted reports become **tombstones** (row kept with id, org, versions, `deleted_at`; payload and coords removed). (ADR-011) | §11.4 |
| C6 | Webhook retries "for 24 h with exponential backoff", but SQS message delay is at most 15 minutes. | Retry schedule not implementable with SQS alone | `webhook_deliveries` table holds `next_attempt_at`; a scheduled sweeper re-enqueues due attempts. | §10.4 |
| C7 | Sandbox must be "deterministic", yet each request creates a new `report_id` and `created_at`. | Contract tests and SDK tests flake | Determinism is defined over the **scoring fields**. In sandbox, `Idempotency-Key` can be used to get a fixed report back. SDK test fixtures ignore `report_id`, `created_at`, `processing_ms`. | §15.2 |
| C8 | "Repeat-cell in the same season" is not defined. | Billing disputes | Season key = `(crop, agricultural_year, planting_bucket)`; agricultural year = calendar year of `season_start` (cassava and yam use the planting year). | §13.3 |
| C9 | TRD §19.1 does a PostGIS `ST_Contains` on every request. | 5 to 20 ms on the hot path, DB load | Coverage and state/LGA come from `grid_cells`; PostGIS only for cells flagged `is_border` or `is_lga_split`. (ADR-006) | §9.3 |
| C10 | Five separate 30 m COG reads per request | Five S3 range requests, latency tail | One **multi-band "flood stack" COG**, aligned grid, quantized dtypes. (ADR-005) | §8.6 |
| C11 | Per-record KMS `GenerateDataKey` on every report | Adds 10 to 30 ms and KMS cost per request | Use the AWS Encryption SDK **data-key cache** (max age 5 min, max 10,000 messages). Still per-record AES-GCM nonce. | §18.3 |
| C12 | Dashboard on CloudFront and API on ALB with refresh token in an httpOnly cookie. Cookie domain and CSRF are unspecified. | Login bugs, CSRF risk | Next.js BFF at `app.terratrix.io`; cookies are first-party to the dashboard. (ADR-008) | §12.3 |
| C13 | The UI mockup in `assets/TerraTrix Climate Risk Dashboard Suite.png` shows global assets, USD values, wildfire and storm hazards, and five risk bands. | Frontend would be built against the wrong product | Use the **brand guide "Brand in action"** panel (Nigeria, ₦, three hazards, four bands, Policy rules nav) as the source of truth. Revise the suite mockup before M2. | §14.6 |
| C14 | Sentinel-1 flood mapping over all of Nigeria for about 9 seasons is a large one-off processing job, and it sits on the critical path to M1 in TRD §32. | M1 slip risk | Flood score works **without** `INUND_FREQ` (weight redistributed, confidence lowered) so M1 is not blocked. S1 lands as a data_version upgrade. | §8.6, Part 2 |
| C15 | Points sitting on an H3 edge, or a farm in a cell that is mostly water | Rare wrong-zone results | Cell lookup uses the point itself (not the centroid) for state/LGA on split cells. AEZ still comes from the cell. | §9.3 |

---

## 4. System Context (C4 Level 1)

```mermaid
flowchart TB
    CO([Credit officer / Risk manager<br/>MFI staff])
    DEV([Integrator / Developer])
    ADM([TerraTrix internal staff<br/>ops, data science])
    LMS[MFI loan management system]

    TT[[TerraTrix Platform]]

    CHC[(UCSB CHC<br/>CHIRPS)]
    CDS[(Copernicus CDS<br/>ERA5-Land, C3S)]
    CDSE[(Copernicus Data Space /<br/>Planetary Computer<br/>Sentinel-1, DEM)]
    AWSOD[(AWS Open Data<br/>DEM GLO-30, JRC GSW, WorldCover)]
    GB[(geoBoundaries / GRID3)]
    EMAIL[Transactional email<br/>Amazon SES]
    IDP[Google / Microsoft<br/>OAuth]
    PAY[Paystack<br/>Phase 2]

    CO -->|browser| TT
    DEV -->|REST + SDKs| TT
    LMS -->|REST, webhooks| TT
    ADM -->|internal console, CLI| TT

    TT -->|scheduled download| CHC
    TT -->|scheduled download| CDS
    TT -->|one-off and yearly| CDSE
    TT -->|one-off| AWSOD
    TT -->|one-off| GB
    TT --> EMAIL
    TT --> IDP
    TT -.-> PAY
```

**Trust boundaries.** (1) Internet to ALB/CloudFront. (2) API to data stores (private subnets). (3) Serving account to pipeline account (cross-account S3 read only, no personal data crosses). (4) TerraTrix to tenant webhook endpoints (outbound, signed).

---

## 5. Containers (C4 Level 2)

```mermaid
flowchart TB
    subgraph Edge["Edge (af-south-1 + global)"]
        R53[Route 53]
        CF[CloudFront<br/>dashboard assets, map tiles, docs]
        WAF[AWS WAF]
        ALB[Application Load Balancer]
    end

    subgraph Serving["Serving account - af-south-1 - private subnets"]
        API["risk-api<br/>FastAPI / Uvicorn<br/>ECS Fargate, 2+ tasks"]
        WRK["workers<br/>Python SQS consumers<br/>batch, pdf, webhook, purge, aggregation"]
        DASH["dashboard<br/>Next.js App Router + BFF<br/>ECS Fargate, 2 tasks"]
        SCH[EventBridge Scheduler]
        PG[(RDS PostgreSQL 16<br/>+ PostGIS 3.4, Multi-AZ)]
        RD[(ElastiCache Redis 7)]
        SQS[(SQS queues + DLQs)]
        S3S[(S3: reports, uploads,<br/>serving-data replica)]
        KMS[KMS CMKs]
        SM[Secrets Manager]
    end

    subgraph Pipeline["Pipeline account - eu-west-1"]
        SFN[Step Functions<br/>pipeline DAG]
        PT["pipeline tasks<br/>ECS on EC2 Spot<br/>xarray, Dask, GDAL"]
        S3P[(S3: raw, processed<br/>Zarr, COGs, tiles)]
        PGW[(Staging Postgres<br/>for QA, ephemeral)]
    end

    R53 --> CF --> DASH
    R53 --> WAF --> ALB --> API
    DASH -->|server-side BFF calls| ALB
    API --> PG
    API --> RD
    API --> S3S
    API --> SQS
    API --> KMS
    WRK --> SQS
    WRK --> PG
    WRK --> S3S
    WRK --> KMS
    SCH --> WRK
    SFN --> PT
    PT --> S3P
    PT --> PGW
    S3P -->|S3 replication of published version| S3S
    PT -->|publish: load tables| PG
```

| Container | Tech | Responsibility | Scales on | State |
|---|---|---|---|---|
| `risk-api` | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async, rasterio | All public and dashboard REST endpoints, auth, scoring finish, policy, persistence, metering | CPU 60%, p95 latency | Stateless (warm COG handles, connection pools) |
| `workers` | Same codebase, different entrypoint (`python -m app.workers <queue>`) | Batch scoring, PDF rendering, webhook delivery, purge, usage rollups, email | Queue depth | Stateless |
| `dashboard` | Next.js 16 App Router, TypeScript, Tailwind, shadcn/ui, TanStack Query, MapLibre | UI and BFF (session cookies, proxy to API) | CPU | Stateless |
| `pipeline` | Python, xarray, rioxarray, Dask, GDAL, WhiteboxTools, h3 | Stages 1 to 9 (TRD §17) | Per task sizing | Writes versioned S3 prefixes |
| `backtest` | Same image as pipeline, CLI + notebooks | Point-in-time scoring, metrics, PDF report | Per run | Writes to `backtest` schema and S3 |
| PostgreSQL | RDS 16 + PostGIS 3.4 | Tenancy, reports, ledger, reference and score tables | Vertical, read replica later | Durable |
| Redis | ElastiCache 7 | API key cache, rate limits, idempotency, cell cache, quota counters | Vertical | Ephemeral (rebuildable) |
| SQS | Standard queues | `batch`, `pdf`, `webhook`, `email`, `maintenance`, each with a DLQ | n/a | Durable |
| S3 | Buckets per purpose | Raw data, processed data, tiles, PDFs, uploads, results | n/a | Durable |

---

## 6. Codebase and Module Architecture

### 6.1 Repository layout (refines TRD §31)

Monorepo, managed with `uv` workspaces (Python) and `pnpm` workspaces (TypeScript).

```text
terratrix/
├── packages/
│   └── scoring/                     # terratrix-scoring (pure library, no I/O)  ← NEW, shared
│       ├── terratrix_scoring/
│       │   ├── config/              # loader + pydantic schema for vX.Y.yaml
│       │   ├── calendars.py         # crop windows, buckets, onset rules
│       │   ├── indicators/          # drought.py, heat.py, flood.py (pure numpy/xarray)
│       │   ├── normalize.py         # percentile tables, inversion, quantile interpolation
│       │   ├── composite.py         # sub-scores, crop weights, max-hazard floor, bands
│       │   ├── confidence.py
│       │   ├── reasons.py           # catalogue + templating (i18n-ready)
│       │   ├── policy.py            # tenant rule evaluation (pure)
│       │   └── outlook.py           # tercile logic, bounded adjustment
│       ├── configs/v1.0.yaml        # moved from pipeline/scoring/config
│       └── tests/                   # property-based tests (hypothesis)
├── apps/
│   ├── api/                         # FastAPI service + workers entrypoints
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── core/                # settings, db, redis, logging, otel, errors (RFC 9457)
│   │   │   ├── modules/             # one folder per bounded context (see 6.2)
│   │   │   │   ├── identity/        # users, sessions, MFA, OAuth
│   │   │   │   ├── tenancy/         # orgs, memberships, roles, RLS context
│   │   │   │   ├── access/          # API keys, scopes, rate limit
│   │   │   │   ├── risk/            # risk-report endpoints, lookup, flood sampler, assembly
│   │   │   │   ├── policy/          # rule sets CRUD and versioning
│   │   │   │   ├── batch/           # batch jobs, items, CSV/JSON IO
│   │   │   │   ├── documents/       # PDF orchestration and signed URLs
│   │   │   │   ├── webhooks/        # endpoints, deliveries, signing
│   │   │   │   ├── metering/        # usage ledger, quotas, invoices
│   │   │   │   ├── audit/           # audit log writer and export
│   │   │   │   ├── privacy/         # envelope encryption, PII detection, redaction, DSR
│   │   │   │   └── reference/       # crops, coverage, versions (read-only)
│   │   │   └── workers/             # queue consumers, one per queue
│   │   ├── migrations/              # Alembic
│   │   └── tests/
│   └── dashboard/                   # Next.js
├── pipeline/
│   ├── terratrix_pipeline/
│   │   ├── ingest/                  # chirps, era5_land, dem, sentinel1, gsw, worldcover, c3s, boundaries
│   │   ├── prepare/                 # clip, reproject, zarr, cog, cell index
│   │   ├── compute/                 # call terratrix_scoring.indicators on pixels
│   │   ├── flood/                   # hydro-conditioning, HAND, S1 change detection, stack build
│   │   ├── fanout/                  # pixel → H3 cell mapping and materialization
│   │   ├── qa/                      # checks.py, reference_locations.csv
│   │   ├── tiles/                   # PMTiles for dashboard layers
│   │   └── publish.py
│   ├── statemachine/                # Step Functions ASL definition (generated)
│   └── cli.py                       # tt-pipeline run --stage --as-of --region
├── backtest/
├── sdks/{python,typescript}/
├── infra/terraform/
│   ├── modules/                     # network, ecs-service, rds, redis, s3-bucket, sqs-queue, waf, cloudfront, sfn-pipeline
│   └── envs/{staging,production,pipeline}/
├── docs/
│   ├── architecture-and-milestones.md  # this document
│   ├── adr/                         # one file per ADR
│   ├── api/                         # generated OpenAPI + guides
│   ├── methodology.md
│   ├── data-licences.md
│   └── runbooks/
└── docker-compose.yml
```

### 6.2 Bounded contexts and dependency rules

```mermaid
flowchart TB
    subgraph Core["Domain core (pure)"]
        SC[[terratrix-scoring]]
    end
    subgraph Platform["Platform contexts"]
        ID[identity] --> TN[tenancy]
        AC[access] --> TN
        AU[audit]
        PR[privacy]
        MT[metering] --> TN
    end
    subgraph Product["Product contexts"]
        RK[risk] --> SC
        RK --> PO[policy]
        RK --> PR
        RK --> MT
        RK --> REF[reference]
        BT[batch] --> RK
        DOC[documents] --> RK
        WH[webhooks]
        BT --> WH
    end
    RK --> AU
    PO --> AU
    AC --> AU
```

Rules enforced by `import-linter` in CI:

1. `terratrix-scoring` imports nothing from `apps/` or `pipeline/`, and does no I/O (no DB, no S3, no network). Inputs are arrays and dataclasses.
2. A module may import another module only through that module's `service.py` public interface, never its `models.py` or `repository.py`.
3. `risk` may call `metering` and `privacy`, never the reverse.
4. Routers contain no business logic: parse, call service, map result.

Each module folder has the same shape: `router.py`, `schemas.py` (Pydantic), `service.py`, `repository.py` (SQLAlchemy), `models.py`, `errors.py`, `tests/`.

---

## 7. The Scoring Core (`terratrix-scoring`)

### 7.1 Why a separate package

The model is the product's IP and must give the same answer in three places: the pipeline (cell-level drought, heat and fallback flood), the API (point flood, composite, confidence, reasons, policy), and the backtest (as-of rebuilds). A single versioned package, pinned by the pipeline image, the API image and the backtest image, is the only way to guarantee that.

### 7.2 Configuration

`configs/v1.0.yaml` is the single source of truth for `model_version = 1.0`. It is validated by a Pydantic schema at load time and stored verbatim in `model_versions.config` on publish.

```yaml
model_version: "1.0"
bands: { LOW: [0, 24], MODERATE: [25, 49], HIGH: [50, 74], EXTREME: [75, 100] }
composite:
  max_hazard_floor: 0.85
  crop_weights:
    maize:   { flood: 0.35, drought: 0.40, heat: 0.25 }
    # ... rice, sorghum, cassava, yam, cowpea (TRD §18.4)
subscores:
  flood:   { INUND_FREQ: 0.35, HAND: 0.30, DIST_RIVER: 0.15, GSW_OCC_500M: 0.10, RX5DAY: 0.10 }
  drought: { DRT_FREQ: 0.30, DRY_SPELLS: 0.25, CDD_MAX: 0.15, ONSET_SD: 0.15, RAIN_SEASON: 0.10, RAIN_TREND: 0.05 }
  heat:    { HEAT_DAYS: 0.50, HEAT_FREQ: 0.35, HEAT_TREND: 0.15 }
inverted: [HAND, DIST_RIVER, RAIN_SEASON, RAIN_TREND]
trend_significance_p: 0.10
missing_indicator_policy:          # used when INUND_FREQ unavailable (C14)
  flood: { redistribute: proportional, confidence_penalty: 0.15 }
reason_min_percentile: 60
reasons_per_hazard: 3
confidence:
  weights: { resolution: 0.30, source_agreement: 0.30, completeness: 0.20, flood_coverage: 0.20 }
  s1_full_coverage_seasons: 6
  labels: { HIGH: 0.75, MEDIUM: 0.50 }
outlook:
  trigger_probability: 0.45
  max_adjustment: 10
historical_years_allowed: [10, 20, 30]
calendars: !include calendars/v1.0.yaml   # per AEZ x crop x bucket windows and sensitive stages
```

### 7.3 Precomputation grain

| Dimension | Values | Count |
|---|---|---|
| H3 res-7 cell | Nigeria + 1 km border buffer | ~180,000 |
| Crop | maize, rice, sorghum, cassava, yam, cowpea | 6 |
| Planting bucket | `EARLY`, `MAIN`, `LATE` (+ `SECOND` where bimodal) | 3 to 4 |
| Historical window | 10, 20, 30 years | 3 |

`season_start` resolution: the API maps the requested date to the nearest bucket's nominal start for that AEZ and crop. If the date is more than 30 days from any bucket, it returns `422 validation_error` with the allowed windows. The response's `crop.season_window` shows the actual window used, and a new field `crop.planting_bucket` is added to the schema.

Not every crop is valid in every zone (Appendix B: sorghum "not primary" in the south, cassava "limited" in the north). Those combinations are still scored, but they carry a reason code `CROP_ATYPICAL_ZONE` (new, add to catalogue) and confidence is capped at `MEDIUM`.

### 7.4 What is computed where

| Quantity | Computed in | Stored as | Used online as |
|---|---|---|---|
| Drought indicators and sub-score | Pipeline, per CHIRPS pixel × AEZ × crop × bucket × window | `cell_scores.drought_score`, `indicators` | Read |
| Heat indicators and sub-score | Pipeline, per ERA5-Land pixel × AEZ × crop × bucket × window | `cell_scores.heat_score`, `indicators` | Read |
| `RX5DAY` percentile | Pipeline, per CHIRPS pixel | `cell_scores.indicators` | Input to point flood |
| Cell-level flood score | Pipeline, zonal mean of 30 m layers per H3 cell | `cell_scores.flood_cell_score` | Fallback (privacy mode, missing raster) |
| 30 m flood layer values | Pipeline (static), sampled online | Flood stack COG | Sampled at point |
| National quantiles of each 30 m layer | Pipeline | `percentile_tables` (101-point arrays) | Interpolated to get point percentile |
| Point flood sub-score | **API**, `terratrix_scoring.composite.flood_point()` | In report payload | Returned |
| Composite, band, confidence, reasons | **API** | In report payload | Returned |
| Policy recommendation | **API**, `terratrix_scoring.policy.evaluate()` | In report payload | Returned |
| Seasonal outlook terciles | Pipeline, monthly per H3 cell (from 1° C3S grid) | `outlook_cells` | Read, bounded adjustment in API |

### 7.5 Core interfaces (sketch)

```python
# terratrix_scoring/composite.py
@dataclass(frozen=True)
class PointFloodInputs:
    hand_m: float | None
    dist_river_m: float | None
    gsw_occ_500m: float | None
    inund_freq: float | None  # None until Sentinel-1 data_version lands
    s1_seasons_observed: int
    rx5day_pct: float  # already a percentile (cell-level)


def flood_point(inp: PointFloodInputs, q: QuantileTables, cfg: ModelConfig) -> HazardResult: ...
def composite(
    flood: HazardResult, drought: HazardResult, heat: HazardResult, crop: Crop, cfg: ModelConfig
) -> CompositeResult: ...
def confidence(parts: ConfidenceParts, cfg: ModelConfig) -> Confidence: ...
def reasons(
    result: HazardResult, evidence: Mapping[str, float], cfg: ModelConfig, locale: str = "en"
) -> list[Reason]: ...


# terratrix_scoring/policy.py
def evaluate(
    rules: PolicyRuleSet, summary: RiskSummary, outlook: Outlook | None
) -> Recommendation: ...
```

All functions are pure. `hypothesis` property tests cover: scores always in 0 to 100, composite ≥ 0.85 × max sub-score, monotonicity (raising any risk indicator never lowers a score), weights summing to 1, policy never changes the score.

### 7.6 Policy rule format

Rules are an ordered list evaluated top to bottom, first match wins. The low-confidence rule is placed first by default so it overrides band rules.

```json
{
  "version": 3,
  "use_season_adjusted_score": false,
  "rules": [
    { "when": { "confidence_level": { "eq": "LOW" } }, "then": { "code": "MANUAL_REVIEW", "label": "Refer for manual review (low data confidence)" } },
    { "when": { "composite_score": { "gte": 75 } },     "then": { "code": "MANUAL_REVIEW", "label": "Refer for manual review" } },
    { "when": { "composite_score": { "gte": 50 } },     "then": { "code": "REQUIRE_INSURANCE_OR_REDUCED_LTV", "label": "Require index insurance or reduce loan ratio" } },
    { "when": { "composite_score": { "gte": 25 } },     "then": { "code": "STANDARD_TERMS_MONITOR", "label": "Standard terms, monitor season" } },
    { "when": {}, "then": { "code": "STANDARD_TERMS", "label": "Standard terms" } }
  ]
}
```

Allowed condition fields: `composite_score`, `season_adjusted_score`, `flood_score`, `drought_score`, `heat_score`, `risk_level`, `confidence_level`, `crop_type`, `state`, `dominant_hazard`. Operators: `eq`, `in`, `gte`, `lt`. No arbitrary expressions, so rules cannot be used for injection and are easy to show in the UI. The schema rejects a rule set without a final catch-all.

---

## 8. Offline Data Pipeline Architecture

### 8.1 Orchestration

```mermaid
stateDiagram-v2
    [*] --> Ingest
    state Ingest {
        CHIRPS --> done1
        ERA5 --> done1
        C3S --> done1
        Static: DEM / GSW / WorldCover / Boundaries (if changed)
        Static --> done1
    }
    Ingest --> Prepare: clip, Zarr, COG
    Prepare --> CellIndex: H3 cells, AEZ, cropland, pixel map
    CellIndex --> Parallel
    state Parallel {
        ClimateIndicators: drought + heat per pixel x crop x bucket x window (Dask)
        FloodLayers: HAND, distance, GSW, S1 freq, stack COG
    }
    Parallel --> Normalize: national cropland percentiles
    Normalize --> Fanout: pixel -> H3 cell_scores
    Fanout --> QA
    QA --> Publish: pass
    QA --> Alert: fail
    Publish --> Tiles: PMTiles for dashboard
    Tiles --> [*]
    Alert --> [*]
```

- **Engine:** AWS Step Functions (standard workflow) calling `ecs:runTask.sync` for each stage, with `Map` states for fan-out (for example, per crop). Retries with backoff are declared per state.
- **Idempotency:** every stage reads from `s3://tt-processed/{data_version}/{stage-input}/` and writes to `s3://tt-processed/{data_version}/{stage}/`, with a `_SUCCESS` marker containing input checksums. Re-running a stage with the same inputs is a no-op.
- **Local runs:** `tt-pipeline run --stage indicators --region fixture-kogi --data-version dev` runs the same code on a small fixture region with LocalStack, so every stage is testable on a laptop.
- **As-of mode:** `--as-of 2022-05-31` restricts every input to timestamps before that date (used by backtests, §16). A guard in the Zarr reader raises `FutureDataError` if any selected time coordinate is later than `as_of`.

### 8.2 Storage layout

```text
s3://tt-raw-{env}/
  chirps/v2.0/daily/{yyyy}/chirps-v2.0.{yyyy}.{mm}.{dd}.tif
  era5-land/t2m/{yyyy}/{mm}.nc
  c3s/seasonal/{issue_yyyy_mm}/{system}.grib
  dem/glo30/{tile}.tif
  sentinel1/grd/{yyyy}/{scene_id}/...
  ...
s3://tt-processed-{env}/
  {data_version}/
    zarr/chirps_daily.zarr          # chunks: time=-1 (full series), lat=20, lon=20
    zarr/era5land_tmax_daily.zarr
    cog/flood_stack_30m.tif         # bands: ELEV, HAND, DIST_RIVER, GSW_OCC_500M, INUND_FREQ, S1_COVERAGE
    parquet/indicators_chirps_px/   # partitioned by crop, bucket, window
    parquet/indicators_era5_px/
    parquet/cell_scores/            # final table, loaded to Postgres at publish
    parquet/percentile_tables/
    tiles/{crop}/{hazard}.pmtiles
    qa/report.json
    lineage.json
```

Zarr chunking puts the **full time series of a small spatial block in one chunk**, because every indicator is a reduction over time per pixel. This turns a 30-year computation into one read per block.

### 8.3 Compute sizing (estimates, to validate in Week 1 and 2)

| Stage | Data volume (Nigeria + buffer) | Task size | Expected run time |
|---|---|---|---|
| CHIRPS ingest, 1981 to present | ~16,000 daily rasters, clipped ~250 × 270 px | 2 vCPU / 4 GB | 1 to 2 h first run, minutes monthly |
| ERA5-Land hourly → daily Tmax | 45 years × ~110 × 135 px × 24 h | 4 vCPU / 16 GB | 3 to 6 h first run (CDS queue time dominates) |
| Climate indicators | ~41k pixels × 6 crops × ~3.5 buckets × 3 windows | 16 vCPU / 64 GB Spot, Dask local cluster | < 1 h |
| HAND from GLO-30 | ~1 billion pixels | 16 vCPU / 128 GB, tiled with overlap | 4 to 8 h, one-off |
| Sentinel-1 flood extents | ~9 peak seasons, ~60 to 100 scenes each | 32 vCPU Spot, Dask | 1 to 3 days, one-off, then yearly |
| Fan-out to H3 + normalization | ~180k cells × 63 combinations | 8 vCPU / 32 GB | < 30 min |
| Publish (COPY to Postgres) | ~11M `cell_scores` rows (see §11.5) | 2 vCPU | 20 to 40 min |

### 8.4 Cell index (stage 3)

`grid_cells` gains these columns (beyond TRD §21.2):

| Column | Purpose |
|---|---|
| `chirps_px` (int) | Index of the CHIRPS pixel containing the cell centroid |
| `era5_px` (int) | Index of the ERA5-Land pixel containing the centroid |
| `c3s_px` (int) | Index of the 1° C3S grid point |
| `is_border` (bool) | Cell intersects national boundary or coastline: triggers PostGIS check and `DATA_BORDER_CELL` |
| `is_lga_split` (bool) | Cell crosses an LGA boundary: triggers PostGIS LGA lookup at the point |
| `flood_stack_valid` (bool) | 30 m stack has valid data across the cell |

### 8.5 Climate indicator stage (stage 4)

For each pixel, crop, bucket and window, `terratrix_scoring.indicators` computes the 11 indicators in TRD §17.2 with vectorized xarray operations over the time axis. The growing window per year is derived from the AEZ calendar; where the AEZ's computed onset is available (Appendix B onset rule), the window is anchored on the onset for that year, otherwise on the nominal bucket date. A pixel's AEZ is the majority AEZ of the H3 cells that map to it; when cells in one pixel span two AEZs, the pixel is computed for both.

### 8.6 Flood stage (stage 5)

```mermaid
flowchart LR
    DEM[GLO-30 tiles] --> COND[Breach depressions<br/>WhiteboxTools]
    COND --> FD[D8 flow direction] --> FA[Flow accumulation]
    FA --> NET[Drainage network<br/>threshold tuned vs known rivers]
    NET --> HAND[HAND]
    NET --> STR[Strahler order] --> DIST[Distance to order ≥ 4]
    GSW[JRC GSW occurrence] --> OCC[Focal max 500 m]
    S1[Sentinel-1 peak season VV] --> CD[Change detection vs dry reference<br/>Otsu per tile]
    CD --> MASK[Mask permanent water, slope > 5°, HAND > 20 m]
    MASK --> FREQ[INUND_FREQ, S1_COVERAGE]
    HAND & DIST & OCC & FREQ --> STACK[[flood_stack_30m.tif<br/>multi-band COG]]
```

**Flood stack COG specification** (ADR-005):

| Band | Layer | dtype | Scale / nodata |
|---|---|---|---|
| 1 | `ELEV` | int16 | metres, nodata −32768 |
| 2 | `HAND` | uint16 | decimetres (0 to 6553.5 m), nodata 65535 |
| 3 | `DIST_RIVER` | uint16 | tens of metres, nodata 65535 |
| 4 | `GSW_OCC_500M` | uint8 | 0 to 100, nodata 255 |
| 5 | `INUND_FREQ` | uint8 | 0 to 100 (%), nodata 255 |
| 6 | `S1_COVERAGE` | uint8 | count of usable seasons |

- **dtype deviation (31 Oct 2026):** a GeoTIFF has one dtype for all bands, so the mixed types above cannot live in one file. The stack stores every band as `uint16` with nodata 65535 (`ELEV` as metres + 32768, `GSW_OCC_500M` 0 to 100); the API reader casts per band. Implemented in `terratrix_pipeline.compute.flood`.
- Pixel-interleaved (`INTERLEAVE=PIXEL`) so one 512 × 512 block read returns all six bands.
- `COMPRESS=ZSTD`, `PREDICTOR=2`, internal overviews, EPSG:4326, 1 arc-second grid aligned to GLO-30.
- Expected size: about 3 to 6 GB for Nigeria.

**Tiling over Nigeria.** HAND is computed per hydrological basin (HydroBASINS level 6 boundaries, licence to verify) with a buffer, so flow paths do not break at arbitrary tile edges.

**Sentinel-1 fallback (C14).** Until the first S1 run is published, band 5 is nodata. The scoring config's `missing_indicator_policy` redistributes `INUND_FREQ`'s weight proportionally across the other flood indicators and applies a confidence penalty, and the `FLD_HISTORICAL_INUNDATION` reason code is unavailable. This keeps S1 off the M1 critical path.

### 8.7 Normalization and fan-out (stages 6 and 7)

1. Build the **normalization population**: all H3 cells with `cropland_fraction ≥ 0.05` (each cell counts once, so large CHIRPS pixels with many farm cells weigh more, which is correct).
2. For each indicator × crop × bucket × window, compute the 101-point quantile array over the population and store it in `percentile_tables`.
3. Convert every pixel's indicator value to a percentile (inverted where configured).
4. Compute drought and heat sub-scores per pixel, then **fan out** to H3 cells by joining on `chirps_px` / `era5_px`.
5. Compute `flood_cell_score` per H3 cell from zonal means of the flood stack (fallback only).
6. For 30 m layers, quantiles are computed over **cropland pixels** of the flood stack (WorldCover cropland class), sampled on a 1-in-16 grid for speed.

### 8.8 QA gates (stage 8)

All TRD §17.2 checks, plus:

| Check | Rule | Blocking |
|---|---|---|
| Coverage | Every `grid_cells` row has a `cell_scores` row for every crop × bucket × window | Yes |
| Range | All scores in 0 to 100, no NaN | Yes |
| Drift | Median shift < 10% per indicator vs previous version unless `method_change: true` in the run manifest | Yes |
| Reference locations | 50 points in `reference_locations.csv` within expected bands | Yes |
| 2022 flood validation | Mean flood score in 2022-affected LGAs > unaffected LGAs, Mann-Whitney p < 0.01 | Yes |
| Source agreement | Share of cells with CHIRPS-ERA5 correlation < 0.3 below 15% | Warning |
| Golden reports | 20 stored API request fixtures re-scored: identical results unless versions changed | Yes (in CI too) |

### 8.9 Publish protocol (stage 9)

```mermaid
sequenceDiagram
    participant P as publish task
    participant DB as Postgres
    participant S3 as S3 serving bucket
    participant R as Redis
    P->>S3: Copy flood_stack COG, tiles to serving prefix /{data_version}/
    P->>DB: INSERT data_versions (published_at NULL)
    P->>DB: COPY cell_scores, percentile_tables into new partition cell_scores_{dv}
    P->>DB: ATTACH PARTITION; ANALYZE
    P->>DB: Smoke query 50 reference cells
    P->>DB: BEGIN; UPDATE system_config SET active_data_version = dv; UPDATE data_versions SET published_at = now(); COMMIT
    P->>R: PUBLISH config:changed
    Note over R: API tasks reload active versions and reopen COG handle on message
```

- `cell_scores` is **list-partitioned by `data_version`**, so a publish is an attach (fast) and old versions remain queryable for reproducibility (7 years) without bloating the hot partition.
- Rollback is `UPDATE system_config SET active_data_version = previous`. No data is deleted.
- Cache keys include versions, so old keys simply stop being read (no mass invalidation needed) and expire through their TTL (eviction policy in §19.2).

### 8.10 Schedule

As TRD §17.3, triggered by EventBridge Scheduler in the pipeline account. A **publish never happens automatically to production**: the scheduled run publishes to staging; promotion to production is a manual approval step in Step Functions (task token) after a data scientist reviews the QA report.

---

## 9. Online Serving Architecture

### 9.1 Request pipeline inside `risk-api`

```mermaid
flowchart TB
    IN[HTTP request] --> MW1[Request ID + OTel span]
    MW1 --> MW2[Body size limit 1 MB / 5 MB upload]
    MW2 --> MW3[Log redaction context]
    MW3 --> AUTHN[Authenticate<br/>API key or BFF JWT]
    AUTHN --> RL[Rate limit<br/>Redis token bucket]
    RL --> TX[Open DB transaction<br/>set_config app.org_id]
    TX --> AUTHZ[Scope / role check]
    AUTHZ --> IDEM[Idempotency check]
    IDEM --> VAL[Pydantic validation + PII scan]
    VAL --> SVC[risk.service.create_report]
    SVC --> RESP[Serialize + RateLimit headers]
```

### 9.2 `create_report` sequence (refines TRD §19.1)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as risk-api
    participant R as Redis
    participant P as Postgres
    participant S as Flood stack (S3 COG / local)
    participant K as KMS (cached DEK)

    C->>A: POST /api/v1/risk-report
    A->>R: GET apikey:{sha256} (miss → P, SET 5 min)
    A->>R: EVAL token_bucket(key_id) + INCR quota:{org}:{yyyymm}
    A->>R: SET idem:{org}:{key} NX (if header)
    A->>A: Validate, PII scan client_reference
    A->>A: h3.latlng_to_cell(lat, lng, 7)
    A->>R: GET cell:{cell}:{crop}:{bucket}:{window}:{mv}:{dv}
    alt cache miss
        A->>P: SELECT grid_cells JOIN cell_scores (PK lookup)
        A->>R: SET ... EX 30d
    end
    opt cell.is_border or cell.is_lga_split
        A->>P: ST_Covers(country_buffer, point) / LGA lookup
    end
    A->>S: Windowed read 1 px × 6 bands (+ 500 m window not needed: precomputed)
    A->>A: flood_point(), composite(), confidence(), reasons()
    opt include_seasonal_outlook
        A->>R: GET outlook:{cell}:{issue} (miss → P)
    end
    A->>P: SELECT active policy_rule_set (cached per org 60 s)
    A->>A: policy.evaluate()
    A->>K: Encrypt {lat,lng} with cached DEK
    A->>P: INSERT risk_reports, report_requests, usage_events (one tx)
    A->>P: COMMIT
    A->>R: SET idem:{org}:{key} = report_id
    A-->>C: 201 + report JSON
    A--)SQS: enqueue pdf (only if org.auto_pdf)
```

### 9.3 Coverage and admin lookup (ADR-006)

1. `cell = h3.latlng_to_cell(lat, lng, 7)`.
2. Look up `grid_cells[cell]`. If absent → `422 location_out_of_coverage`.
3. If `is_border`: `ST_Covers(nigeria_buffer_1km, point)` must be true, else 422.
4. If `is_lga_split`: LGA (and state) from `ST_Covers(admin_boundaries.lga, point)`; otherwise from the cell row.

Precomputed coverage mean about 97% of requests never touch PostGIS geometry. Border and split cells are a few percent of cells (to measure in Week 1).

### 9.4 Latency budget (p95, server side)

| Step | Budget | Notes |
|---|---|---|
| Auth (Redis hit) | 3 ms | API key cache |
| Rate limit + quota (one Lua script) | 3 ms | |
| Validation + PII scan | 2 ms | |
| H3 + cell lookup (Redis hit / PG miss) | 3 / 15 ms | |
| Border/LGA PostGIS (when needed) | 15 ms | GiST index, simplified geometries |
| Flood stack read (S3 warm / cold) | 15 / 80 ms | GDAL block cache, persistent handle, HTTP/2 multiplex |
| Scoring finish + policy | 2 ms | Pure Python on small inputs |
| Encrypt (cached DEK) | 1 ms | |
| Persist (3 inserts, 1 commit) | 20 ms | Multi-AZ synchronous commit |
| Serialization | 3 ms | `orjson` |
| **Total** | **~70 ms typical, < 200 ms cold** | Leaves headroom under the 500 ms p95 target |

**If the S3 read tail misses budget:** the flood stack is small enough (3 to 6 GB) to copy to Fargate ephemeral storage (up to 200 GiB) at task start, making the read a local disk read. This is the documented escalation step, not the default, because it adds 1 to 2 minutes to task start-up.

### 9.5 Rasterio handle management

- One `rasterio.Env(GDAL_CACHEMAX=512MB, VSI_CACHE=TRUE, VSI_CACHE_SIZE=256MB, GDAL_HTTP_MULTIPLEX=YES, GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR, CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif)` per process.
- Dataset handle opened at start-up and re-opened on `config:changed`.
- Reads run in a thread pool (`anyio.to_thread.run_sync`) so they don't block the event loop. Pool size = 2 × vCPU.
- At start-up, a warm-up routine reads the 50 reference locations to fill the header and block cache before the task passes its readiness check.

### 9.6 Graceful degradation

| Dependency failure | Behaviour |
|---|---|
| Redis down | Auth falls back to Postgres; rate limiting fails **open** for 60 s then fails **closed** per key at a conservative limit held in process memory; idempotency falls back to the DB unique constraint |
| Flood stack unreadable | Use `flood_cell_score`, add `DATA_LOW_CONFIDENCE`, lower `resolution_factor`; emit alarm metric |
| Outlook table missing for the current month | Return previous issue if ≤ 45 days old, else omit `seasonal_outlook` with `outlook_unavailable: true` |
| KMS unavailable and DEK cache expired | Fail with `503 service_unavailable` (never store plaintext coordinates) |
| Postgres primary failover (~60 s) | 503 with `Retry-After: 30`; SDKs retry idempotent calls |

---

## 10. Asynchronous Workloads: Batch, PDF, Webhooks, Purge

### 10.1 Queue topology

| Queue | Producer | Consumer | Visibility timeout | Max receives → DLQ | Message |
|---|---|---|---|---|---|
| `tt-batch` | API (`POST /batch-jobs`) | `workers batch` | 15 min (extended by heartbeat) | 3 | `{job_id, org_id}` |
| `tt-pdf` | API, batch worker | `workers pdf` | 2 min | 5 | `{report_id, org_id}` |
| `tt-webhook` | batch worker, sweeper | `workers webhook` | 1 min | 1 (retries via table) | `{delivery_id}` |
| `tt-email` | identity, invites | `workers email` | 1 min | 5 | `{template, to, vars}` |
| `tt-maintenance` | EventBridge Scheduler | `workers maintenance` | 15 min | 3 | `{task: purge|rollup|drift|sweep_webhooks}` |

Messages carry only IDs, never coordinates. Every consumer sets `app.org_id` from the message before touching tenant tables.

### 10.2 Batch job flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as risk-api
    participant S3
    participant Q as tt-batch
    participant W as batch worker
    participant P as Postgres

    C->>A: POST /batch-jobs (JSON or CSV ≤ 5 MB, ≤ 500 rows)
    A->>A: Parse, header check, PII column + value scan
    A->>S3: PUT uploads/{org}/{job}.input (SSE-KMS, encrypted coords)
    A->>P: INSERT batch_jobs(state=queued, total_rows)
    A->>Q: SendMessage {job_id}
    A-->>C: 202 {job_id, state: queued}
    W->>Q: Receive
    W->>P: UPDATE state=processing
    W->>S3: GET input
    W->>W: Validate rows → row errors to batch_items
    W->>W: Map rows → (cell, crop, bucket, window); dedupe
    W->>P: Fetch unique cell_scores in one query (ANY array)
    W->>W: Sample flood stack for all points (rasterio sample, sorted by block)
    loop chunks of 100 rows
        W->>P: INSERT reports + requests + usage_events + batch_items; UPDATE progress; COMMIT
    end
    W->>S3: PUT results.csv / results.json
    W->>P: UPDATE state=completed|completed_with_errors
    W->>P: INSERT webhook_deliveries (if callback)
```

- **Idempotency:** `batch_items (job_id, row_number)` primary key. A restarted worker skips rows that already have a `report_id`.
- **Heartbeat:** worker extends message visibility every 60 s while processing.
- **Ordering:** results are written in input row order regardless of processing order.
- **CSV safety:** exported text cells starting with `=`, `+`, `-`, `@`, tab or CR are prefixed with `'`.
- **Upload coordinates:** the upload object in S3 contains exact coordinates, so it is encrypted with the same envelope scheme and deleted by lifecycle rule after **7 days** (results file keeps only the 3-decimal coordinates and cell ID).

### 10.3 PDF rendering

- Worker builds a view model from `risk_reports.payload` (never re-scores), renders a Jinja2 template, and calls WeasyPrint.
- Static map: pre-rendered at pipeline time is not possible per point, so the worker composes a small map image with `staticmap`/Pillow from cached basemap tiles (served from our own CloudFront tile cache, not a third-party tile server, to respect tile usage policies), with the marker placed at the 3-decimal coordinate.
- Charts: rendered server-side as SVG (matplotlib with brand colours) and embedded.
- Output: `s3://tt-reports/{org}/{yyyy}/{mm}/{report_id}.pdf`, SSE-KMS. `risk_report_documents` row stores key and hash (so `risk_reports` stays strictly immutable, see §11.4).
- `GET /risk-report/{id}/pdf`: if the document exists, return a 15-minute pre-signed URL; otherwise enqueue and return `202` with `Retry-After: 3`.
- Fonts embedded: Inter (UI headings) and Source Sans 3 (body), matching the brand guide.

### 10.4 Webhook delivery

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> sending: sweeper/enqueue
    sending --> delivered: 2xx within 10 s
    sending --> retry_scheduled: timeout / 5xx / 429
    sending --> failed_permanent: 4xx (except 408, 429)
    retry_scheduled --> sending: next_attempt_at reached
    retry_scheduled --> exhausted: attempt > 8 or age > 24 h
    exhausted --> [*]
    delivered --> [*]
    failed_permanent --> [*]
```

- Schedule after first failure: 1 min, 5 min, 15 min, 1 h, 3 h, 6 h, 12 h, 24 h (with ±20% jitter).
- `webhook_deliveries(id, endpoint_id, event, payload, attempt, next_attempt_at, last_status, last_error)`.
- Sweeper runs every minute, selects due rows with `FOR UPDATE SKIP LOCKED`, enqueues.
- Signature as TRD §20.5 (`TerraTrix-Signature: t=…,v1=…`). Secret rotation supports two active secrets (both signatures sent) for 24 h.
- **SSRF protection:** endpoint URLs must be HTTPS, resolve to public IPs (re-checked at send time, blocking RFC 1918, link-local, metadata 169.254.169.254), no redirects followed. Egress goes through the NAT gateway only.
- An endpoint that is exhausted 5 times in a row is auto-disabled and the org admin is emailed.

### 10.5 Scheduled maintenance tasks

| Task | Schedule | Action |
|---|---|---|
| `purge_coordinates` | Daily 01:00 WAT | Delete `report_requests` where `purge_after < now()`, batch of 10k, audit-logged with counts |
| `purge_uploads` | S3 lifecycle | Delete `uploads/` objects after 7 days |
| `usage_rollup` | Hourly | Refresh `usage_daily` (org, key, user, day, event_type, count, amount) for the Usage page |
| `quota_reconcile` | Nightly | Reset Redis quota counters from the ledger (fixes drift) |
| `sweep_webhooks` | Every minute | See §10.4 |
| `model_drift` | Weekly | Score distribution by state × crop vs reference; share of LOW confidence; alert on shift |
| `dsr_processor` | Hourly | Execute approved deletion requests, produce certificates |

---

## 11. Data Architecture

### 11.1 Schemas

| Schema | Tables | Owner role | App access |
|---|---|---|---|
| `tenant` | organizations, users, memberships, api_keys, policy_rule_sets, webhook_endpoints, webhook_deliveries, invitations, refresh_tokens, mfa | `tt_migrator` | `tt_app` read/write, **RLS** |
| `reports` | risk_reports, report_requests, risk_report_documents, batch_jobs, batch_items | `tt_migrator` | `tt_app` insert/select, **RLS**, no UPDATE on `risk_reports` |
| `billing` | usage_events, usage_daily, invoices, invoice_lines, plans | `tt_migrator` | `tt_app` insert/select only on `usage_events` |
| `audit` | audit_logs, dsr_requests | `tt_migrator` | `tt_app` insert/select |
| `ref` | grid_cells, admin_boundaries, cell_scores (partitioned), percentile_tables, outlook_cells, model_versions, data_versions, system_config, crops | `tt_publisher` | `tt_app` select only |
| `backtest` | bt_runs, bt_loans, bt_scores, bt_metrics | `tt_backtest` | none |

Roles: `tt_app` (API and workers), `tt_publisher` (pipeline publish task only), `tt_backtest`, `tt_migrator` (CI migrations), `tt_readonly` (support, read replicas later). No role is a superuser. `tt_app` is never the table owner, and RLS is `FORCE`d.

### 11.2 Additions to the TRD data model

```sql
-- Season/bucket and window are part of the score key (C2, C3)
ALTER TABLE ref.cell_scores ADD COLUMN planting_bucket TEXT NOT NULL;
ALTER TABLE ref.cell_scores ADD COLUMN hist_window SMALLINT NOT NULL CHECK (hist_window IN (10,20,30));
-- PK becomes (data_version, cell_id, crop_type, planting_bucket, hist_window, model_version)
-- PARTITION BY LIST (data_version)

CREATE TABLE ref.percentile_tables (
    data_version  TEXT NOT NULL,
    indicator     TEXT NOT NULL,          -- e.g. HAND, DRT_FREQ
    crop_type     TEXT,                   -- NULL for crop-independent layers
    planting_bucket TEXT,
    hist_window   SMALLINT,
    quantiles     REAL[] NOT NULL CHECK (array_length(quantiles,1) = 101),
    PRIMARY KEY (data_version, indicator, crop_type, planting_bucket, hist_window)
);

CREATE TABLE ref.system_config (
    id                   BOOLEAN PRIMARY KEY DEFAULT true CHECK (id),  -- single row
    active_model_version TEXT NOT NULL REFERENCES ref.model_versions(version),
    active_data_version  TEXT NOT NULL REFERENCES ref.data_versions(version),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE reports.risk_reports
    ADD COLUMN livemode        BOOLEAN NOT NULL DEFAULT true,       -- ADR-007
    ADD COLUMN planting_bucket TEXT NOT NULL,
    ADD COLUMN agri_year       SMALLINT NOT NULL,                   -- C8
    ADD COLUMN idempotency_key TEXT,
    ADD COLUMN request_hash    BYTEA,
    ADD COLUMN deleted_at      TIMESTAMPTZ,                         -- tombstone (ADR-011)
    DROP COLUMN pdf_s3_key;                                         -- moved to risk_report_documents
CREATE UNIQUE INDEX ON reports.risk_reports (org_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX ON reports.risk_reports (org_id, cell_id, crop_type, agri_year, planting_bucket) WHERE livemode;

CREATE TABLE reports.risk_report_documents (
    report_id  TEXT PRIMARY KEY REFERENCES reports.risk_reports(id),
    kind       TEXT NOT NULL DEFAULT 'pdf',
    s3_key     TEXT NOT NULL,
    sha256     BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE billing.usage_events ADD COLUMN idempotency_ref TEXT UNIQUE; -- report_id; prevents double billing
```

### 11.3 Row-Level Security mechanics

```sql
ALTER TABLE reports.risk_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE reports.risk_reports FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON reports.risk_reports
    USING (org_id = current_setting('app.org_id', true))
    WITH CHECK (org_id = current_setting('app.org_id', true));
```

- The API opens a transaction per request and runs `SELECT set_config('app.org_id', :org, true)` (transaction-local), so a pooled connection never carries a previous tenant's context.
- If `app.org_id` is unset, `current_setting(..., true)` returns NULL and the policy matches nothing, so the system **fails closed**.
- Platform-staff support access uses a separate `tt_support` role with an audited `SECURITY DEFINER` function, never by disabling RLS.
- CI test `test_tenant_isolation.py` enumerates every route from the OpenAPI spec and asserts cross-tenant access returns 404.

### 11.4 Immutability and tombstones (ADR-011)

- `tt_app` has no `UPDATE` grant on `reports.risk_reports`. A trigger additionally rejects updates except the DSR function setting `deleted_at` and nulling `payload`, `client_reference`.
- Deletion request flow: `dsr_requests` row (controller submits `client_reference` list) → admin approval → `dsr_processor` tombstones matching reports, hard-deletes `report_requests`, PDFs and batch results, writes audit entries, and generates a deletion certificate PDF. `GET /risk-report/{id}` on a tombstone returns `410 Gone`.
- The usage ledger keeps referencing the tombstone id, so invoices remain auditable.

### 11.5 Volume and sizing

| Table | Rows | Row size | Size |
|---|---|---|---|
| `grid_cells` | 180k | ~0.5 KB (with boundary) | ~90 MB |
| `cell_scores` per data_version | 180k × 6 crops × ~3.5 buckets × 3 windows ≈ **11.3M** | ~0.6 KB (compact JSONB) | **~7 GB** + indexes ~2 GB |
| `risk_reports` | 5 MFIs × 1,000/month × 12 ≈ 60k/year | ~4 KB | ~250 MB/year |
| `usage_events` | ≈ reports | 100 B | small |

Implication: `db.t4g.large` (8 GB RAM) cannot keep a 9 GB active partition in memory, but the Redis cell cache absorbs repeat cells and the PK index is what matters (~2 GB). If MVP only enables `hist_window = 30` (recommended for M1, §7.3), the partition is ~3 GB. Revisit instance class at M3 load test.

Reducing `indicators` JSONB to a compact array (positional, schema per model_version) cuts row size roughly in half. Decide in Week 3.

### 11.6 IDs

Prefixed ULIDs (`rpt_`, `bat_`, `org_`, `usr_`, `key_`, `pol_`, `whk_`, `dlv_`, `req_`), generated in the app with `python-ulid`. ULIDs sort by time, which keeps B-tree inserts append-friendly.

### 11.7 Migrations

- Alembic, one revision per PR, reviewed. Expand → migrate → contract across at least two releases so blue/green deploys keep working (TRD §29.3).
- `ref` schema tables loaded by the pipeline are not migrated with Alembic data operations; only their DDL is.
- A CI job runs migrations up and down on an empty DB and on a fixture DB with data.

---

## 12. Identity, Access and Tenancy

### 12.1 Principals

| Principal | Credential | Used by | Org context from |
|---|---|---|---|
| User | Session (BFF) → access JWT (RS256, 15 min) | Dashboard | `org_id` claim (active org) |
| API key | `tt_live_…` / `tt_test_…` bearer | Integrations, SDKs | Key row |
| Worker | IAM task role | Workers | Message payload |
| Pipeline | IAM task role (pipeline account) | Pipeline | n/a, no tenant access |

### 12.2 Role and scope matrix

| Capability | owner | admin | risk_manager | credit_officer | developer | viewer | API key scope |
|---|---|---|---|---|---|---|---|
| Create report (map/API) | ✅ | ✅ | ✅ | ✅ | ✅ (test only by default) | | `reports:write` |
| View reports | ✅ | ✅ | ✅ | own + team | ✅ | ✅ | `reports:read` |
| See full-precision coordinates (before purge) | ✅ | ✅ | ✅ | | | | n/a |
| Batch upload | ✅ | ✅ | ✅ | ✅ | ✅ | | `batch:write` |
| Portfolio view | ✅ | ✅ | ✅ | | | ✅ | n/a |
| Edit policy rules | ✅ | ✅ | ✅ | | | | n/a |
| Manage API keys | ✅ | ✅ | | | ✅ (test keys) | | n/a |
| Manage webhooks | ✅ | ✅ | | | ✅ | | n/a |
| Manage members | ✅ | ✅ | | | | | n/a |
| Usage / billing | ✅ | ✅ | ✅ (usage) | | ✅ (usage) | | `usage:read` |
| Audit log export | ✅ | ✅ | | | | | n/a |
| Compliance page, DSR, retention | ✅ | ✅ | | | | | n/a |
| Delete organization | ✅ | | | | | | n/a |

"Own + team" for credit officers is a product decision to confirm (open question Q-T5). Implemented as an extra RLS-independent filter in the service layer.

### 12.3 Dashboard session architecture (ADR-008)

```mermaid
sequenceDiagram
    participant B as Browser
    participant N as Next.js BFF (app.terratrix.io)
    participant A as risk-api (internal via ALB)
    B->>N: POST /bff/auth/login {email, password}
    N->>A: POST /api/v1/auth/login
    A-->>N: {access_jwt, refresh_token, mfa_required?}
    N-->>B: Set-Cookie tt_at (15 min), tt_rt (30 d, path=/bff/auth/refresh), HttpOnly, Secure, SameSite=Lax
    B->>N: GET /bff/api/risk-reports (cookie + X-TT-CSRF header)
    N->>A: GET /api/v1/risk-reports, Authorization: Bearer access_jwt
    A-->>N: data
    N-->>B: data
    Note over N,A: On 401, N calls /auth/refresh with tt_rt, rotates both cookies once, retries
```

- The browser never sees a JWT in JavaScript. XSS cannot exfiltrate tokens.
- CSRF: `SameSite=Lax` cookies plus a required custom header (`X-TT-CSRF`) on all mutating BFF routes; Next.js rejects cross-origin `Origin` headers.
- Refresh token rotation with reuse detection: reuse of an old refresh token revokes the whole token family and logs `auth.refresh_reuse_detected`.
- MFA (TOTP): login returns `mfa_required` with a short-lived challenge token; secret stored encrypted with KMS.
- OAuth (Google/Microsoft): Authorization Code + PKCE, handled by the API; the BFF only relays the callback.
- **As built (25 Oct 2026, M1-C1/D2):** the sign-in forms are Next.js Server Actions rather than `/bff/auth/*` routes; Next.js rejects Server Actions whose `Origin` does not match the host, which gives the same CSRF protection. Token refresh happens in `proxy.ts` (Next.js 16's renamed middleware) on any page request, so `tt_rt` uses path `/` instead of `/bff/auth/refresh`; it stays httpOnly, `SameSite=Lax` and is only ever sent to the dashboard server. The generic `/bff/api/*` proxy with `X-TT-CSRF` arrives with the first client-side data fetching.

### 12.4 API key lifecycle

- Generation: `tt_{env}_{base62(32 random bytes)}`; stored as `sha256(key)`; `prefix` = first 12 characters.
- Lookup: `apikey:{sha256}` in Redis (5 min TTL). Revocation deletes the cache key immediately, so revocation is effectively instant on the next request (better than the TRD's 5-minute bound).
- `last_used_at` updated asynchronously at most once per minute per key (Redis flag) to avoid write amplification.
- **Live keys require `organizations.dpa_signed_at IS NOT NULL`** (CR-2), enforced in the service and with a DB check trigger.
- Secret scanning: key format registered with GitHub secret scanning partner program (Phase 2) so leaked keys get flagged.

### 12.5 Sandbox (ADR-007)

- `sandbox.api.terratrix.io` and `api.terratrix.io` both route to the same `risk-api` service. The host header must match the key type (`tt_test_` on sandbox host only, `tt_live_` on live host only), otherwise `401 invalid_api_key`.
- Test-key reports: `livemode=false`, usage event type `report_sandbox` at 0 kobo, quota counter separate, excluded from portfolio and billing, retention fixed at 30 days.
- Same data_version as live, so sandbox results are realistic.
- Dashboard shows a "Test mode" toggle that filters by `livemode`.

---

## 13. Metering, Quotas and Billing

### 13.1 Flow

```mermaid
flowchart LR
    REQ[Report request] --> QC{Quota check<br/>Redis INCR quota:org:yyyymm}
    QC -->|over| E429[429 quota_exceeded]
    QC -->|ok| SCORE[Score] --> RC{Repeat cell?<br/>org, cell, crop, agri_year, bucket}
    RC --> TX[(One transaction:<br/>risk_report + usage_event)]
    TX --> ROLL[usage_daily rollup hourly]
    ROLL --> UI[Usage page]
    ROLL --> INV[Monthly invoice job]
    INV --> PDF[Invoice PDF + lines]
```

### 13.2 Rules

- **Quota counter** is incremented before scoring; if the request then fails, it is decremented. Nightly reconcile resets counters from the ledger (small overshoot under concurrency is accepted and bounded by the per-key rate limit).
- **Rate limit** uses a Redis token bucket per key (Lua script) with headers `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`; on 429 add `Retry-After`.
- **Prices** are stored in `billing.plans` and copied onto each usage event (`unit_price_kobo`) at creation time, so plan changes never rewrite history.
- **Idempotent replays** return the original report and create no usage event (`usage_events.idempotency_ref` unique).

### 13.3 Repeat-cell determination (C8)

A report is `report_repeat_cell` when a **live, non-deleted** report already exists for the same `(org_id, cell_id, crop_type, agri_year, planting_bucket)`. The check is an index-only lookup inside the same transaction. A concurrency edge case (two simultaneous first reports for the same cell) is resolved in the customer's favour: both may be billed standard; the monthly invoice job re-checks and converts the later one to repeat rate with a credit line.

### 13.4 Invoicing (MVP)

Monthly job creates `invoices` and `invoice_lines` (standard, repeat, plan fee), renders a PDF, and stores it. Sending is manual in MVP (FR-4.5). Paystack payment links are Phase 2; the `invoices` table already carries `external_payment_ref`.

---

## 14. Dashboard (Frontend) Architecture

### 14.1 Structure

```text
apps/dashboard/
├── app/
│   ├── (auth)/login, signup, verify, reset, mfa
│   ├── (app)/
│   │   ├── layout.tsx              # sidebar, org switcher, test-mode toggle
│   │   ├── overview/               # KPI tiles, risk distribution, Nigeria heatmap
│   │   ├── explorer/               # map + click-to-score (FR-3.4)
│   │   ├── reports/                # list + [reportId] detail (FR-3.5, 3.6)
│   │   ├── portfolio/              # map by H3 cell, distributions, filters, export (FR-3.7)
│   │   ├── batch/                  # upload, progress, results (FR-2.x)
│   │   ├── policy/                 # rule editor + version history (FR-3.8)
│   │   ├── developers/             # keys, webhooks, docs links (FR-3.9)
│   │   ├── usage/                  # FR-3.10
│   │   └── settings/               # profile, members, security/MFA, compliance (FR-3.11, 3.12)
│   └── bff/                        # route handlers: auth/*, api/[...path] proxy
├── components/ui/                  # shadcn/ui, themed with brand tokens
├── components/map/                 # MapLibre wrappers, layer toggles, legend
├── components/charts/              # Recharts evidence charts
├── lib/api/                        # generated TS client from OpenAPI (openapi-typescript)
└── styles/tokens.css
```

### 14.2 Data fetching

- Server Components fetch initial data through the BFF's internal helper (server-to-server, no extra hop for the browser).
- Client interactivity uses TanStack Query against `/bff/api/*`. Query keys include `livemode`.
- Types are generated from the API's OpenAPI spec in CI (`openapi-typescript`), so a breaking API change fails the dashboard build.

### 14.3 Maps

| Layer | Source | Format | Privacy |
|---|---|---|---|
| Basemap | Self-hosted OSM-derived vector tiles (Protomaps build for West Africa) | PMTiles on CloudFront | Public |
| Hazard layers (flood, drought, heat) per crop | Pipeline `tiles` stage, H3 cells with scores | PMTiles vector | Public-level data (no tenant info) |
| 30 m flood detail (zoom ≥ 11) | Pipeline, rendered from flood stack | PMTiles raster (z8 to z13) | Public-level data |
| Portfolio | API `GET /portfolio/cells` aggregated by H3 cell (counts by band) | GeoJSON | **No exact points**, only cell aggregates; cells with < 3 reports shown at H3 res 6 to avoid singling out farms |

Map click flow: click → BFF `POST /risk-report` (dashboard user JWT) → render. Target < 1 s on 4G (TRD §27): API ~100 ms + BFF ~20 ms + network RTT Lagos–Cape Town ~70 to 120 ms ×2 + render.

### 14.4 Performance and low-end Android

- Route-level code splitting; MapLibre loaded only on map routes.
- JS budget: < 200 KB gzipped for non-map routes, < 450 KB for map routes.
- Lighthouse CI on PRs with thresholds (Performance ≥ 80 on simulated Moto G4).

### 14.5 Accessibility and i18n

- WCAG 2.1 AA: risk bands always shown as **text + colour + icon** (brand guide already pairs icons with band chips), never colour alone.
- All strings via `next-intl`; English only in MVP; reason texts come from the API already localized.

### 14.6 Design system and mockup alignment (C13)

Design tokens taken from `assets/TerraTrix Climate Tech Brand Guide.png`:

| Token | Value | Use |
|---|---|---|
| `--tt-forest` | `#174D3A` | Primary |
| `--tt-pine` | `#10382C` | Hover / sidebar |
| `--tt-sage` | `#A8C4AF` | Secondary |
| `--tt-ivory` | `#F7F8F5` | Background |
| `--tt-ink` | `#202923` | Text |
| `--tt-gold` | `#D9AE55` | Accent |
| `--tt-risk-low` | `#23845B` | Band LOW |
| `--tt-risk-moderate` | `#D9A12E` | Band MODERATE |
| `--tt-risk-high` | `#E77A32` | Band HIGH |
| `--tt-risk-extreme` | `#C94444` | Band EXTREME |
| Font | Inter (UI), Source Sans 3 (long text, PDF) | |

The **Dashboard Suite mockup does not match the product** and should not be implemented as drawn:

| Mockup shows | PRD requires |
|---|---|
| Global assets (Houston, Dubai, Rotterdam), "Riverside Plant", "Industrial" | Nigerian farm locations, crops, MFI loans |
| USD portfolio values ($2.8B) | Naira, and no loan values (we do not receive loan amounts) |
| Hazards: flood, heat, wildfire, storm, drought | Flood, drought, heat only |
| Five bands (Very Low to Very High) | Four bands: Low, Moderate, High, Extreme |
| Time horizons 2025 to 2035, "Financial impact" | 30-year historical baseline + seasonal outlook, no financial projections |
| No policy rules page | Policy rules is a P0 page |

The brand guide's "Brand in action" panel (Overview, Risk explorer, Reports, Portfolio, Batch analysis, Policy rules, Settings) is the correct information architecture. Recommend a mockup revision before Week 6.

---

## 15. Developer Experience Architecture

### 15.1 OpenAPI as the contract

- FastAPI generates OpenAPI 3.1; CI exports it to `docs/api/openapi.json` and fails if the committed file differs (contract changes are reviewed explicitly).
- Public spec = filtered to public tags; internal spec includes dashboard routes.
- Docs site: Scalar or Redoc static build on CloudFront at `docs.terratrix.io`, with guides (getting started in < 30 minutes, webhooks verification, batch CSV, errors, limitations).
- `schemathesis` runs against staging on every merge.

### 15.2 SDKs

| SDK | Generation | Hand-written layer |
|---|---|---|
| Python (`terratrix`) | `openapi-python-client` | Retries with backoff on 429/503 honouring `Retry-After`; automatic `Idempotency-Key`; webhook signature verifier; batch helper that polls to completion |
| TypeScript (`@terratrix/sdk`) | `openapi-typescript` + `openapi-fetch` | Same as above; works in Node 18+ and edge runtimes |

SDK integration tests run nightly against sandbox. Sandbox determinism (C7): tests compare scoring fields, not ids or timestamps.

### 15.3 Postman / Bruno collection

Generated from the OpenAPI spec with an environment file for sandbox; checked in under `docs/api/collections/`.

---

## 16. Backtesting Architecture

```mermaid
flowchart LR
    UP[MFI anonymized loan CSV] --> VAL[Validate: schema, PII scan,<br/>reject name/phone/BVN/NIN]
    VAL --> BIN[Group loans by<br/>as-of season = disbursement season]
    BIN --> ASOF[Pipeline as-of runs<br/>one per distinct season]
    ASOF --> TBL[(As-of cell_scores<br/>+ percentile tables<br/>in backtest schema)]
    TBL --> SCORE[Score each loan<br/>terratrix-scoring + flood stack<br/>with INUND_FREQ restricted]
    SCORE --> MET[Metrics: AUC, KS, Q4/Q1,<br/>incremental LR, hazard-season lift,<br/>calibration, state FE]
    MET --> RPT[Backtest report PDF + notebook]
```

- **As-of runs are per season, not per loan.** Loans disbursed in the 2022 main season share one as-of run (`as_of = 2022-04-30`), so a 3-year loan book needs about 6 to 9 as-of runs.
- **Sentinel-1 as-of:** `INUND_FREQ` is recomputed from only the seasons before the as-of date. This needs the per-season S1 flood extents kept as separate bands/files (not just the final frequency), which the flood stage must output (`s3://.../sentinel1/extents/{year}.tif`).
- **Leakage guard:** the `FutureDataError` guard (§8.1) plus a unit test that builds a synthetic dataset with a sentinel value after the as-of date and asserts it never reaches any output.
- **Pre-registration:** metrics and thresholds (PRD §4.3) are committed in `backtest/preregistration.yaml` with a git tag **before** the first partner file is loaded. The report generator prints the tag.
- **Data handling:** backtest inputs are personal data under the DPA. Stored in the `backtest` schema in the serving account (af-south-1), encrypted, access limited to the `tt_backtest` role, deleted after the run per DPA terms. As-of pipeline runs only use climate data, so they can run in the pipeline account; the loan-level join happens in the serving account.

---

## 17. Security Architecture

### 17.1 Threat model summary (STRIDE)

| Threat | Asset | Example | Controls |
|---|---|---|---|
| **S**poofing | API keys, sessions | Stolen API key used from elsewhere | Key hashing, per-key rate limit, instant revocation, optional IP allowlist per key (Enterprise), anomaly alert on key used from new ASN |
| **T**ampering | Reports, ledger | Insider edits a score after a loan default | No UPDATE grant, trigger, append-only ledger, audit log, payload SHA-256 stored and printed on PDF |
| **R**epudiation | Policy changes | "We never changed that threshold" | Versioned policy sets with actor; audit log retained 2 years |
| **I**nformation disclosure | Farm coordinates, tenant data | Cross-tenant bug, log leakage, DB snapshot | RLS, field encryption, log redaction, Sentry scrubber, S3 SSE-KMS, private subnets |
| **D**enial of service | API | Burst traffic, huge CSV | WAF rate rules, per-key limits, body limits, batch limits, auto-scaling |
| **E**levation of privilege | Roles | Credit officer edits policy | Route-level role checks + tests per role; least-privilege IAM per task |
| SSRF (extra) | Internal network | Webhook URL to metadata service | §10.4 SSRF controls |
| Supply chain (extra) | Images | Malicious dependency | Lockfiles, `pip-audit`, `npm audit`, ECR scanning, Dependabot, pinned base images by digest |

### 17.2 Controls map

| Layer | Control |
|---|---|
| Edge | WAF managed rules (Core, Known Bad Inputs, IP reputation), rate-based rule per IP, TLS 1.2+ with TLS 1.3 preferred, HSTS preload |
| Network | Only ALB in public subnets; security groups per service; VPC endpoints for S3, SQS, KMS, Secrets Manager, ECR, CloudWatch (reduces NAT traffic and exposure) |
| Identity | Argon2id (m=64 MB, t=3, p=1), HIBP k-anonymity check, MFA, refresh rotation |
| App | Pydantic strict models, RFC 9457 errors without stack traces, security headers (CSP strict on dashboard), CSV injection escaping |
| Data | KMS CMKs per data class (`reports`, `coords`, `secrets`), key rotation yearly, S3 Block Public Access on all buckets |
| Secrets | Secrets Manager, injected into ECS task definitions as secrets; none in images or Terraform state (state bucket encrypted, restricted) |
| CI/CD | OIDC from GitHub Actions to AWS (no long-lived keys); production deploy requires approval; branch protection |
| Verification | OWASP ASVS L2 checklist in `docs/security/asvs.md`, ZAP baseline scan on staging weekly, external pen test before M7 |

### 17.3 AWS account structure

| Account | Purpose |
|---|---|
| `tt-management` | Organizations, billing, SSO (IAM Identity Center) |
| `tt-security` | CloudTrail org trail, GuardDuty, Security Hub, log archive |
| `tt-pipeline` | Pipeline compute and raw/processed data (eu-west-1) |
| `tt-staging` | Staging serving stack (af-south-1) |
| `tt-production` | Production serving stack incl. sandbox host (af-south-1) |

---

## 18. Privacy Architecture

### 18.1 Coordinate lifecycle

```mermaid
flowchart LR
    IN[lat, lng in request<br/>TLS] --> MEM[In memory only<br/>never logged]
    MEM --> H3[H3 cell ID]
    MEM --> SAMPLE[Flood point sample]
    MEM --> ENC[AES-256-GCM<br/>envelope encrypt]
    ENC --> RR[(report_requests<br/>coords_enc, dek_enc,<br/>purge_after)]
    RR -->|purge_after reached| DEL[Hard delete<br/>daily job]
    H3 --> REP[(risk_reports<br/>cell_id only)]
    MEM --> RESP[Response to caller<br/>full precision]
    REP --> PDF[PDF / lists<br/>3-decimal coords from encrypted row<br/>or cell centroid after purge]
```

### 18.2 Where exact coordinates may exist

| Location | Allowed? | Retention |
|---|---|---|
| API process memory during request | Yes | Request duration |
| `report_requests.coords_enc` | Yes, encrypted | Org setting, default 90 days, max 730 |
| Batch upload object in S3 | Yes, encrypted | 7 days (lifecycle) |
| Response body to the caller | Yes (caller's own data) | n/a |
| `risk_reports.payload` | **No** (cell ID and 3-decimal display only) | Report lifetime |
| Logs, traces, Sentry, metrics | **No** (redaction middleware + scrubber + span attribute filter) | n/a |
| Redis | **No** (cell-keyed only) | n/a |
| Backtest schema | Yes, encrypted, under DPA | Deleted after the run |

After purge, the dashboard and PDF show the H3 cell centroid labelled "approximate (exact location deleted per retention policy)".

### 18.3 Envelope encryption

- ~~AWS Encryption SDK with a caching cryptographic materials manager (C11)~~ **Changed (22 Nov 2026, ADR 018):** the platform is Render, which has no KMS. Each report has its own data key, wrapped (AES-256-GCM, bound to `{org_id, report_id, purpose: "coords"}`) by a versioned key ring held in the secret environment variable `TT_COORDS_KEYS`; the wrapped value names its key so keys rotate. The ring is readable from the service environment, a lower bar than KMS. The API refuses to start in a deployed environment without it.
- Decryption is only performed for users with `risk_manager`+ on the report detail page, and for PDF rendering at 3-decimal precision. Every decryption for display writes an audit log entry.

### 18.4 PII detection

Implemented in `privacy/pii.py`, applied to `client_reference`, every CSV cell and every column header:

| Pattern | Rule |
|---|---|
| BVN / NIN | Exactly 11 digits (allowing spaces/dashes) |
| Nigerian phone | `^(\+?234|0)[789][01]\d{8}$` after normalization |
| Email | RFC-lite regex |
| Column names | `name`, `first_name`, `surname`, `phone`, `msisdn`, `bvn`, `nin`, `email`, `address`, `dob` (case- and separator-insensitive) |
| Free text | `client_reference` with whitespace + two capitalized words → flagged as a probable name (warning in MVP, reject in Phase 2 after tuning false positives) |

Violations return `422 pii_detected` with the field or row, **without echoing the value**.

### 18.5 DPIA and records

`docs/privacy/dpia.md`, `docs/privacy/ropa.md` (record of processing activities) and `docs/privacy/data-flows.md` are maintained alongside this document; the diagrams above are their technical source.

---

## 19. Infrastructure and Deployment Topology

> **Superseded for serving (22 Nov 2026, [ADR 018](adr/018-deploy-on-render.md)):** the stack runs on Render (`render.yaml`, `docs/DEPLOY_RENDER.md`), not AWS. The AWS topology below is kept as the reference for what the platform choice replaced.

### 19.1 Production topology (af-south-1)

```mermaid
flowchart TB
    subgraph Internet
        U[Users / LMS]
    end
    subgraph Global
        CF[CloudFront<br/>app, docs, tiles]
        R53[Route 53]
    end
    subgraph VPC["VPC 10.20.0.0/16 (3 AZs)"]
        subgraph Public["Public subnets"]
            ALB[ALB + WAF]
            NAT["NAT GW: 1 in MVP, 3 later"]
        end
        subgraph PrivApp["Private app subnets"]
            API1[risk-api task AZ-a]
            API2[risk-api task AZ-b]
            DSH[dashboard tasks]
            WK[workers tasks]
        end
        subgraph PrivData["Private data subnets"]
            RDSP[(RDS primary AZ-a)]
            RDSS[(RDS standby AZ-b)]
            REDIS[(Redis primary + replica)]
        end
        VPCE[VPC endpoints:<br/>S3, SQS, KMS, SM, ECR, Logs]
    end
    U --> R53 --> CF --> ALB
    U --> R53 --> ALB
    ALB --> API1 & API2 & DSH
    API1 & API2 & WK --> RDSP
    RDSP -.sync.-> RDSS
    API1 & API2 & WK --> REDIS
    API1 & API2 & WK --> VPCE
    WK -->|webhooks| NAT
```

Hostnames: `api.terratrix.io`, `sandbox.api.terratrix.io` (same target group, ADR-007), `app.terratrix.io` (CloudFront → ALB → dashboard), `docs.terratrix.io` (CloudFront → S3), `tiles.terratrix.io` (CloudFront → S3).

### 19.2 Service sizing (MVP start)

| Service | Task size | Min / max | Notes |
|---|---|---|---|
| `risk-api` | 1 vCPU / 2 GB | 2 / 8 | Gunicorn-managed Uvicorn workers = 2 per task |
| `workers` | 1 vCPU / 3 GB | 1 / 4 per queue group | WeasyPrint and rasterio memory |
| `dashboard` | 0.5 vCPU / 1 GB | 2 / 4 | |
| RDS | db.t4g.large → db.r6g.large if cell_scores working set requires | Multi-AZ | gp3 100 GB, PITR 35 days |
| Redis | cache.t4g.small × 2 (primary + replica) | | One cluster, `maxmemory-policy volatile-lru` |

Redis eviction policy is set per cluster, not per logical DB. Every key in TerraTrix has a TTL (TRD §19.3), so `volatile-lru` evicts the least recently used keys under memory pressure. Quota counters (`quota:{org}:{yyyymm}`) are rebuilt from the ledger by the nightly reconcile job (§10.5) if evicted. If evictions of rate-limit or idempotency keys are ever observed (`evicted_keys` metric > 0), split into a second small cluster with `noeviction` for security keys.

### 19.3 Indicative monthly cost (production, MVP; verify with AWS Pricing Calculator for af-south-1)

| Item | Approx. USD / month |
|---|---|
| RDS Multi-AZ db.t4g.large + storage + backups | 250 to 350 |
| ElastiCache 2 × t4g.small | 60 to 80 |
| Fargate (API 2, dashboard 2, workers 1 to 2) | 150 to 250 |
| ALB + WAF | 50 to 80 |
| NAT gateway + data | 50 to 80 |
| S3, CloudFront, Route 53 | 30 to 60 |
| CloudWatch, X-Ray, Secrets, KMS | 50 to 100 |
| **Production subtotal** | **~650 to 1,000** |
| Staging (smaller, single-AZ, scaled to zero overnight) | 200 to 350 |
| Pipeline (Spot, runs a few times a year; one-off S1/HAND runs more) | 50 to 150 average; 500 to 1,500 one-off |

### 19.4 CI/CD

```mermaid
flowchart LR
    PR[Pull request] --> L[Lint: ruff, mypy, eslint, tsc, import-linter]
    L --> UT[Unit + property tests]
    UT --> CT[Contract test vs committed OpenAPI]
    CT --> IT[Integration: docker compose<br/>Postgres, Redis, LocalStack]
    IT --> TI[Tenant isolation suite]
    TI --> TP[Terraform plan]
    TP --> IMG[Build + scan images]
    IMG --> MERGE{Merge to main}
    MERGE --> STG[Deploy staging<br/>migrations, ECS rolling]
    STG --> SMK[Smoke + golden reports + reference locations + schemathesis]
    SMK --> TAG{Release tag + approval}
    TAG --> BG[Blue/green prod<br/>CodeDeploy, 10% canary 10 min]
    BG -->|alarm| RB[Auto rollback]
```

- Python images: multi-stage build on `ghcr.io/osgeo/gdal:ubuntu-small-3.9.x` (pinned digest) so GDAL/rasterio versions match between pipeline and API.
- Pipeline image is built from the same repo and tagged with the `terratrix-scoring` version.

### 19.5 Local development

`docker compose up` starts Postgres+PostGIS, Redis, LocalStack (S3, SQS, KMS), the API with hot reload, workers, and the dashboard. `make seed` loads a **fixture region** (e.g. Kogi + Sokoto subsets, ~2,000 cells) with precomputed scores and a small flood stack, so the whole product runs offline on a laptop.

---

## 20. Observability, SLOs and Operations

### 20.1 SLOs and error budgets

| SLO | SLI | Objective | Budget (30 days) |
|---|---|---|---|
| Availability (live API) | Share of non-5xx responses on `/api/v1/*` excluding 429 | 99.5% | ~3.6 h |
| Latency | Share of `POST /risk-report` under 500 ms | 95% | 5% slow |
| Batch freshness | Share of ≤ 500-row jobs completed in 2 min | 99% | 1% |
| Webhook delivery | Share delivered within 5 min (endpoint healthy) | 99% | 1% |
| Pipeline QA | Published data_versions passing all blocking checks | 100% | 0 |

Burn-rate alerts (multi-window: 1 h / 6 h) replace raw threshold alerts for SLOs.

### 20.2 Telemetry

| Signal | Implementation |
|---|---|
| Traces | OpenTelemetry SDK (FastAPI, SQLAlchemy, Redis, botocore instrumentation) → ADOT collector sidecar → X-Ray. Custom spans: `auth`, `cell_lookup`, `border_check`, `flood_sample`, `score_finish`, `policy`, `persist`. |
| Metrics | EMF: `report.latency_ms{route,cache_hit}`, `report.created{org,livemode,event_type}`, `cog.read_ms`, `cache.hit_ratio`, `queue.depth`, `batch.duration_s`, `webhook.attempts`, `pii.rejections`, `confidence.low_share` |
| Logs | JSON (structlog), fields `request_id, org_id, key_id, route, status, duration_ms, data_version, model_version`. Redaction processor removes `latitude`, `longitude`, `client_reference`, `coords*`, `authorization`. |
| Errors | Sentry with `before_send` scrubber and `send_default_pii=False` |
| Synthetic | Every minute from an external region: `/health` and a sandbox report for a fixed reference point; asserts score fields unchanged unless versions changed |
| Status page | Hosted status page fed by synthetic checks |

### 20.3 Dashboards

1. **API health:** RPS, p50/p95/p99, error rate by `error_code`, cache hit ratio, COG read time, DB pool usage.
2. **Business:** reports per org per day (live vs test), repeat-cell share, quota usage, batch volume.
3. **Model:** score distributions by state × crop vs baseline, LOW-confidence share, reason-code frequencies, active versions.
4. **Pipeline:** last run per stage, durations, QA results, data freshness per source.

### 20.4 Runbooks (minimum set before M3)

`docs/runbooks/`: `api-latency-high.md`, `5xx-spike.md`, `dlq-not-empty.md`, `pipeline-qa-failed.md`, `data-version-rollback.md`, `rds-failover.md`, `redis-outage.md`, `api-key-compromise.md`, `personal-data-breach.md` (NDPA 72-hour notification steps), `webhook-endpoint-disabled.md`, `dsr-request.md`.

---

## 21. Resilience, Failure Modes and Disaster Recovery

### 21.1 Failure mode table

| Failure | Detection | Impact | Mitigation | Recovery |
|---|---|---|---|---|
| Single API task crash | ALB health check | None (≥ 2 tasks) | Auto-replace | Automatic |
| AZ outage | CloudWatch | Brief 5xx during RDS failover | Multi-AZ RDS, tasks in 2+ AZs | Automatic, ~60 to 120 s |
| Bad deploy | Canary alarms | 10% of traffic for ≤ 10 min | Blue/green with auto-rollback | Automatic |
| Bad data_version | QA gate, drift alert, golden reports | Wrong scores | Manual promotion, QA gates | `data-version-rollback` (one UPDATE) |
| Upstream data source outage | Pipeline ingest failure | Stale data only | Precomputed tables; fallback sources (TRD §16) | Re-run when back |
| Redis loss | Alarm | Higher DB load, rate limits degraded | §9.6 | Cache warms itself |
| Worker poison message | DLQ > 0 alarm | One job stuck | 3 attempts then DLQ, job → `failed` | Inspect, fix, redrive |
| Region outage (af-south-1) | Route 53 health | Full outage | Cross-region backup copies (eu-west-1) | Restore stack in eu-west-1 from IaC + snapshot; RTO ≤ 4 h requires a rehearsed runbook (drill once before M7). Note: cross-border transfer basis must already cover eu-west-1. |
| KMS key deletion | AWS Config rule, 30-day pending window | Coordinates unrecoverable | Deletion requires two-person approval; CloudTrail alert on `ScheduleKeyDeletion` | Cancel deletion within window |

### 21.2 Backups

| Data | Method | RPO | Retention |
|---|---|---|---|
| RDS | Automated backups + PITR; daily snapshot copy to eu-west-1 | ≤ 5 min (PITR) | 35 days PITR; monthly snapshots 7 years for `reports`/`ref` via logical export to S3 Glacier |
| S3 `reports`, `processed` | Versioning + cross-region replication | ~minutes | Lifecycle to Glacier after 1 year |
| S3 `uploads` | None (transient by design) | n/a | 7 days |
| Terraform state | S3 versioning + DynamoDB lock | n/a | Indefinite |

The 7-year reproducibility requirement (TRD §18.10) is met by: `model_versions` and `data_versions` rows, `cell_scores` partitions and flood stack COGs per data_version (kept in S3 Glacier Instant Retrieval when no longer active), and the pinned scoring library version recorded in `model_versions.config.library_version`.

---

## 22. Architecture Decision Records (ADR log)

Each ADR gets its own file in `docs/adr/NNN-title.md` (context, decision, consequences, alternatives). Summary:

| ADR | Title | Status | Decision | Main alternative rejected |
|---|---|---|---|---|
| 001 | Modular monolith | Proposed | One FastAPI codebase with bounded-context modules; workers share the codebase | Microservices (too much ops for team size); NestJS + Python split (two auth implementations) |
| 002 | Shared scoring library | Proposed | `packages/scoring`, pure functions, used by pipeline, API, backtest | Scoring duplicated in SQL or in pipeline only |
| 003 | Native-pixel compute, H3 fan-out | Proposed | Compute drought/heat per source pixel, materialize per H3 res-7 | Compute per H3 cell (6× work, false precision) |
| 004 | Planting buckets and fixed windows | Proposed | `season_start` → bucket; `historical_years` ∈ {10, 20, 30} | On-the-fly computation (latency); unbounded precompute |
| 005 | Multi-band flood stack COG | Proposed | Single 6-band pixel-interleaved COG | Five separate COGs; PostGIS raster (slow, heavy) |
| 006 | Cell-based coverage lookup | Proposed | `grid_cells` table answers coverage/state/LGA; PostGIS only on border/split cells | PostGIS on every request |
| 007 | Sandbox as livemode flag | Proposed | Same deployment, test keys → `livemode=false` | Separate sandbox environment and DB |
| 008 | Next.js BFF for sessions | Proposed | Tokens in first-party httpOnly cookies on app domain; BFF proxies to API | SPA holding JWT in memory/localStorage; cross-site cookies on API domain |
| 009 | Pipeline in eu-west-1 | Proposed | Pipeline account in eu-west-1, publish to af-south-1 | Pipeline in af-south-1 (slower downloads, pricier Spot) |
| 010 | Step Functions for pipeline | Proposed | Step Functions + ECS RunTask | Airflow/Dagster (server to run); plain cron (no DAG, poor retries) |
| 011 | Immutable reports with tombstones | Proposed | No UPDATE; DSR tombstones | Soft delete with payload kept (violates DSR); hard delete (breaks ledger) |
| 012 | Same-transaction metering | Proposed | `usage_events` inserted in report transaction | Async metering via queue (can drift) |
| 013 | Partition `cell_scores` by data_version | Proposed | List partitions, attach on publish | Single table with version column (slow swaps, bloat) |
| 014 | Region af-south-1 for serving | Proposed (pending Q3 in PRD) | Cape Town, with documented NDPA transfer basis | Nigerian provider (fewer managed services); eu-west-1 (higher latency) |
| 015 | Self-hosted map tiles (PMTiles) | Proposed | Protomaps basemap + our hazard tiles on CloudFront | Mapbox / Google Maps (per-load fees, licence terms on derived data) |
| 016 | Policy rules as constrained JSON DSL | Proposed | Ordered conditions on whitelisted fields | Expression language (injection risk, hard UI) |
| 017 | Web first, no mobile app in MVP | Accepted | One responsive web dashboard (Next.js) for all users; phone layouts use a bottom nav; no native or PWA app | Native iOS/Android app (second codebase, store releases); PWA install (no MVP need) |

---

## 23. Open Technical Questions

| # | Question | Needed by | Owner | Default if unanswered |
|---|---|---|---|---|
| Q-T1 | Confirm Sentinel-1 source and licence (Planetary Computer `sentinel-1-rtc` vs Copernicus Data Space GRD + own preprocessing) | Week 3 | Data lead | Copernicus Data Space GRD, own preprocessing |
| Q-T2 | Licence of HydroBASINS (used only for tiling basins, not shipped) | Week 3 | Data lead | Use our own watershed delineation from DEM |
| Q-T3 | Is `historical_years` 10 and 20 needed by pilots, or only 30? | M0 | Product | Only 30 at M1; 10/20 added by M2 if requested |
| Q-T4 | Do pilots need yearly second-season (cowpea, bimodal south) at launch? | M0 | Product + agronomist | Yes for cowpea only |
| Q-T5 | Credit officers see only their own reports, or all org reports? | Week 6 | Product | All org reports (simpler), configurable later |
| Q-T6 | Is the cross-border transfer to af-south-1 (and DR to eu-west-1) acceptable to all 5 pilots? | M3 (DPA) | Legal | Yes, with SCC-style contractual clauses in DPA |
| Q-T7 | Should partner logos (co-branding) be in MVP PDFs? (PRD Q6) | Week 7 | Product | No; TerraTrix-branded only |
| Q-T8 | Which LMS/core banking systems do pilots use? (PRD Q4) | Week 8 | Partnerships | Generic REST + CSV only |
| Q-T9 | Basemap: Protomaps self-hosted build vs a commercial vector tile provider with a free tier | Week 5 | Frontend | Protomaps self-hosted |
| Q-T10 | Who signs off pipeline promotions to production (two-person rule)? | M1 | CTO | Data lead + tech lead |

---

# PART 2: DELIVERY PLAN AND MILESTONES

> Part 2 keeps the PRD's milestone sequence (M0 to M7) and relative timing, turns it into calendar dates, and breaks each milestone into workstream deliverables with testable exit criteria. Where it changes the TRD's week-by-week plan, it says why (mostly: holiday period, Sentinel-1 off the critical path, auth moved earlier).

---

## 24. Planning Assumptions

| # | Assumption | If it is wrong |
|---|---|---|
| A1 | **Week 1 starts Monday 2 November 2026.** Week 0 (26 to 30 Oct) is mobilization. | Shift every date by the same amount |
| A2 | Team of about 5.5 engineering FTE (see §28) plus a founder covering partnerships and compliance | With 3 engineers, add about 40% to M1 to M3 and move FR P1 items after M5 |
| A3 | **21 Dec 2026 to 1 Jan 2027 is a low-capacity holiday window**: no production launches, long-running compute jobs only | TRD's "M3 at Week 9" would land on New Year's Day, which is not a realistic pilot launch date |
| A4 | An external agronomist or climate scientist is booked for a review session in Week 2 | M0 slips, and everything downstream with it |
| A5 | A Nigerian data protection lawyer is engaged by Week 1 | DPAs and DPIA block M3 |
| A6 | At least 2 pilot MFIs sign letters of intent by Week 4 and share historical loan files by Week 10 | M4 slips; backtest starts with whoever delivers first |
| A7 | AWS `af-south-1` is the serving region (ADR-014). Region opt-in done in Week 0. | Infra plan changes if a pilot requires in-country hosting |
| A8 | The business deadline is **pilots live before the 2027 main-season loan origination peak** (roughly April to June in the middle belt, June to July in the north) | This is why M5 is mid-February: credit officers need 6 to 10 weeks of use before peak |

### 24.1 Week-to-date mapping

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

## 25. Milestone Summary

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

## 26. Timeline (Gantt)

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

## 27. Critical Path and Dependencies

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

1. **Sentinel-1 flood history.** In the TRD it gates M1 (Week 5). Here the flood score runs without `INUND_FREQ` (weight redistributed, confidence lowered, §8.6), and Sentinel-1 lands as data_version `2027.01` before M3 if ready. Launching without it is acceptable but weaker.
2. **Seasonal outlook.** It is P1 (FR-1.6) and labelled beta. It ships at W8 if C3S ingest is stable, otherwise after M3.

The longest external lead times are **legal (DPA, DPIA, NDPC registration)** and **historical loan data from MFIs**. Both start in Week 0/1, not when engineering needs them.

---

## 28. Workstreams and Ownership

| Code | Workstream | Lead role | FTE | Scope |
|---|---|---|---|---|
| **A** | Data pipeline | Geospatial data engineer (GEO) | 1.0 | Ingestion, Zarr/COG, cell index, flood terrain, Sentinel-1, fan-out, publish, tiles |
| **B** | Methodology and validation | Climate data scientist (DS) | 1.0 | `terratrix-scoring` maths, configs, QA gates, outlook, backtest, recalibration, methodology doc |
| **C** | Platform API | Tech lead (TL) + backend engineer (BE) | 2.0 | FastAPI modules, auth, tenancy, metering, batch, PDF, webhooks, privacy |
| **D** | Dashboard and developer experience | Frontend engineer (FE) | 1.0 | Next.js app, BFF, maps, charts, docs site, SDK packaging support |
| **E** | Infra, security, operations | DevOps / SRE (OPS) | 0.5 | AWS accounts, Terraform, CI/CD, observability, load and security tests, runbooks |
| **F** | Compliance and partnerships | Founder / Product owner (PO) | n/a | Lawyer, DPA, DPIA, NDPC, pilot MFIs, loan data, pricing, contracts |
| | External | Agronomist / climate scientist, data protection lawyer, pen-test vendor | part-time | Review and sign-off |

### 28.1 RACI for milestones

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

## 29. Week 0: Mobilization

**Dates:** 26 to 30 Oct 2026. **Goal:** remove every long-lead blocker before Week 1.

| # | Task | Owner | Why now |
|---|---|---|---|
| 0.1 | Create Copernicus CDS account and **submit ERA5-Land hourly 2 m temperature and total precipitation requests for 1981 to present, Nigeria + 50 km buffer** | GEO | CDS queues can take days; this is the slowest download |
| 0.2 | AWS Organization, accounts (management, security, pipeline, staging, production), IAM Identity Center, `af-south-1` opt-in, budget alarms | OPS | Region opt-in and account setup can take a day or more |
| 0.3 | GitHub org, monorepo scaffold, branch protection, CODEOWNERS, issue templates, ADR template | TL | |
| 0.4 | Engage data protection lawyer, share PRD §9 and §18 | PO | DPA/DPIA lead time |
| 0.5 | Book external methodology reviewer for 12 or 13 Nov | DS | M0 depends on it |
| 0.6 | Shortlist 8 to 10 MFIs for 5 pilot slots; send pilot one-pager; ask PRD open questions Q1 (crops), Q2 (loan-level data), Q4 (LMS) | PO | LOIs needed by W4 |
| 0.7 | Register domains `terratrix.io` subdomains, SES domain verification (sandbox exit request takes time) | OPS | SES production access approval |
| 0.8 | Start `docs/data-licences.md` with every source in TRD §16, licence text, attribution string | GEO | Blocks nothing yet, but must exist before M3 |
| 0.9 | Write ADRs 001 to 016 as files from §22 and get TL + PO approval on the corrections table (§3) | TL | Decisions needed before code |

**Exit:** ERA5 request in queue, accounts live, repo up, lawyer and reviewer booked, pilot outreach started.

---

## 30. M0: Methodology Freeze v0

**Date:** Fri 13 Nov 2026 (W2). **Owner:** DS.

### 30.1 Objective

Freeze `model_version 1.0` inputs so the pipeline and API can be built against a stable target. "Freeze" means changes after M0 need a written change note and TL + DS approval.

### 30.2 Deliverables

| ID | Deliverable | Workstream | Status |
|---|---|---|---|
| M0-D1 | `packages/scoring/configs/v1.0.yaml` and `calendars/v1.0.yaml`, schema-validated | B | ✅ Done (24 Oct 2026): both files schema-validated; calendar values are a draft awaiting agronomist review (exit criteria) |
| M0-D2 | Indicator functions (SPI, CDD, dry spells, onset, Sen's slope + Mann-Kendall, heat days, Rx5day) with unit tests against hand-computed fixtures | B | ✅ Done (24 Oct 2026): `terratrix_scoring.indicators`, 27 tests |
| M0-D3 | Indicators computed nationwide for drought and heat for maize (one crop end to end), with distribution plots | A + B | 🟡 In progress: drought half done (24 Oct): CHIRPS 1996–2025, provisional AEZ map, 30-season maize drought indicator maps and distributions; north drier than south confirmed. To do: ERA5-Land Tmax download, heat indicator maps |
| M0-D4 | `docs/methodology.md` v0: indicators, normalization, weights, composite floor, bands, confidence, reason codes, planting buckets, limitations | B | ✅ Done (24 Oct 2026): `docs/methodology.md`; external review approved, decisions in §13 |
| M0-D5 | Decisions on §3 items C2 (planting buckets), C3 (historical windows), C8 (season key), Q-T3, Q-T4 | PO + DS | ✅ Done (24 Oct 2026): decisions recorded in `docs/methodology.md` §13 (30-year window only; maize SECOND kept; national SPI baseline; tie rule) |
| M0-D6 | Reference location list: 50 points with expected bands (`pipeline/qa/reference_locations.csv`) | B | 🟡 Draft (24 Oct 2026): 50 points in `pipeline/qa/reference_locations.csv`; flood coordinates and expectations to verify (see `pipeline/qa/README.md`) |
| M0-D7 | Crop list confirmed with at least 2 MFIs (PRD Q1) | PO | 🟡 Provisional (24 Oct 2026): six crops kept; confirmation from 2 MFIs outstanding |
| Parallel | Repo, CI (lint, unit tests), Docker Compose, API skeleton with RFC 9457 errors and health endpoint, Alembic baseline, Next.js shell with brand tokens, identity module started | C, D, E | ✅ Done (25 Oct 2026): repo, CI, Docker Compose, API skeleton, Alembic baseline, Next.js shell with brand tokens, identity module (M1-C1, M1-D2) |

### 30.3 Exit criteria

- [x] External reviewer has reviewed M0-D1 to D4 and either approved or listed changes, all resolved or logged as v1.1 candidates. (Approval reported 24 Oct 2026; decisions in methodology §13.)
- [x] Crop calendars validated for the 6 crops × 6 AEZs (or exceptions logged with reason code `CROP_ATYPICAL_ZONE`). (Approved at review 24 Oct 2026; sorghum south, cassava and yam north flagged atypical.)
- [ ] Maize drought and heat indicator maps look plausible: north drier and hotter than south, known reference points in expected ranges. (Drought: met on 30 seasons, 24 Oct. Heat: waiting for the ERA5-Land download.)
- [x] Planting bucket windows published and agreed. (Methodology §4.3; decisions §13.2, 24 Oct 2026.)
- [x] `v1.0.yaml` tagged `scoring-config-v1.0-rc1` (commit `087167e`, 24 Oct 2026).

### 30.4 Risks and fallback

| Risk | Fallback |
|---|---|
| Reviewer unavailable | Freeze internally, schedule review before M3; treat result as v1.0 patch |
| ERA5 download not complete | Freeze heat methodology on NASA POWER sample; ERA5 in W3 |

---

## 31. M1: Internal Alpha

**Date:** Fri 4 Dec 2026 (W5). **Owner:** TL.

### 31.1 Objective

A single-location risk report works end to end in **staging**, for any point in Nigeria, all 6 crops, all three hazards, from precomputed data, with auth.

### 31.2 Deliverables by workstream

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
| M1-D1 | Revised mockups aligned with PRD (§14.6) approved by PO | ⬜ Not started |
| M1-D2 | Login, signup, verify, reset via BFF | ✅ Done (25 Oct 2026): sign-in, sign-up, confirm email, reset via Server Actions; httpOnly cookies; silent refresh in `proxy.ts` |
| M1-D3 | Map explorer: Protomaps basemap, click or type coordinates, crop picker, report panel against staging | ✅ Done (22 Nov 2026): `/explorer`: MapLibre map of Nigeria, click or type coordinates, crop picker, "Score this location" creates a report through a Server Action (the browser never calls the API) and shows composite, band, confidence, the three hazards with how precisely each was measured, recommendation and notices, with a link to the full report; out-of-coverage and quota errors are explained. The basemap is OpenFreeMap (no key), set by `TT_MAP_STYLE_URL`; Protomaps on CloudFront was dropped with AWS. Driven in a real headless browser against the API and real data: map renders, click fills the coordinates and drops a marker, score in 140 to 240 ms warm (first report after a restart about 650 ms), phone width has no horizontal scroll (`scripts/e2e/dashboard.mjs`). MapLibre's worker is served as a static file (a bundler does not emit it) |
| M1-D4 | Report detail page with evidence charts (rainfall history, heat days) | 🟡 Mostly done (22 Nov 2026): `/reports/{id}` with the summary, a card per hazard (score, why, evidence with meters for the share-type values), location and crop, provenance; `/reports` lists reports with cursor pagination. Not done: per-year charts (rainfall history, heat days by season): a report carries averages, not per-year series, so those need the API to return them |

**E. Infra**

| ID | Deliverable | Status |
|---|---|---|
| M1-E1 | Staging stack on Render: Postgres + PostGIS, Redis, API and dashboard services, purge cron, flood-stack disk | 🟡 Partial (22 Nov 2026): `render.yaml` (validated against Render's published schema), generated shared secrets, database bootstrap (roles and extensions, idempotent) and migrations as the pre-deploy command, `scripts/render_secrets.py`, `docs/DEPLOY_RENDER.md`, ADR 018 (replaces the AWS plan, which is in git history at ea8ede2). Simulated end to end locally: fresh single-user database, bootstrap, migrate, API as `tt_app` on `PORT=10000`, smoke test. To do: create the blueprint on Render, upload the flood stack to the disk, publish the data version |
| M1-E2 | CI/CD: PR checks, merge → staging deploy, smoke tests, golden reports, reference locations | 🟡 Partial (22 Nov 2026): PR checks (lint, types, import boundaries, tests including the 20 golden reports, audits, migrations); a CI job that builds both images and boots the API as a deployed environment (staging guards on, `PORT=10000`) against Postgres and Redis, then runs `scripts/smoke.py` and checks the dashboard; Render redeploys each service once checks pass (`autoDeployTrigger: checksPass`), migrations run first. Not done: reference-location checks (need verified rows and a published version), k6 load script Update 22 Nov: identical-bytes re-request and "no coordinate or client reference in any log line" are automated API tests (the log test was checked by deliberately leaking a latitude); `scripts/loadtest.py` (plain Python, many test keys, open loop): 1,200 reports at 20 per second for 60 seconds on one local container, all succeeded, p95 28 ms (run the full 10 minutes against staging). |
| M1-E3 | OpenTelemetry → X-Ray, structured logs, Sentry, API health dashboard | 🟡 Partial: structured JSON logs done; tracing, Sentry, dashboard to do |

### 31.3 Exit criteria

- [ ] For each of the 50 reference locations and all 6 crops, staging returns a valid report that matches the OpenAPI schema. (Open: needs a deployed staging, the verified reference rows, and all six crops published.)
- [ ] Reference locations land in expected bands (QA gate passes) and 2022 flood-affected LGAs score materially higher on flood. (Open: the 50 rows are still draft, and the list of 2022 flood-affected LGAs is not in the repo.)
- [ ] k6 smoke at 20 req/s for 10 minutes: p95 < 500 ms, error rate < 0.1%. (Open: `scripts/loadtest.py` did 1,200 reports at 20 req/s for 60 s on one local container, p95 28 ms, no errors; the 10-minute run against staging is pending.)
- [x] Out-of-coverage (e.g. Cotonou, Lake Chad open water) returns `422 location_out_of_coverage`; border farms within 1 km are accepted. (Met 22 Nov 2026, run against the real published data: Cotonou, open sea and a point 15 km over the Niger border all return 422; two cells 0.8 km outside the border return 201; Lake Chad open water returns 422 because Nigeria's boundary excludes the lake. Caveat: a water body inside the boundary, such as a reservoir, is still scored.)
- [x] Tenant isolation suite passes for every route. (Met 22 Nov 2026: forced Row-Level Security on every tenant table is tested directly, and `test_every_tenant_route_is_isolated_between_organizations` walks every tenant-scoped route from a second organization: single report 404, report list and reference filter empty, key list empty, key revoke refused. In CI.)
- [ ] No coordinate appears in any log line, trace attribute or Sentry event (automated grep test on a staging soak). (Open: met locally by automated tests, including the error paths, and the Sentry scrubber is tested; the staging soak is pending.)
- [x] Re-requesting a report by ID returns a byte-identical payload. (Met 22 Nov 2026: automated test compares the raw bytes of two GETs.)
- [x] Demo: map click in the dashboard produces a report in under 1 s. (Met 22 Nov 2026 in a real browser against the API with real data: 140 to 240 ms warm, about 650 ms for the first report after a restart. Re-check on staging.)

### 31.4 Risks and fallback

| Risk | Fallback |
|---|---|
| HAND quality poor (noisy drainage network near flat floodplains) | Tune threshold against OSM rivers; if still poor, use cell-level flood for M1 and fix by M3 |
| Flood stack S3 reads too slow | Copy stack to Fargate ephemeral storage at start-up (§9.4) |
| Auth slips | M1 demo uses a seeded org and API key; dashboard login lands in W6 |

---

## 32. M2: Sandbox Launch

**Date:** Fri 18 Dec 2026 (W7). **Owner:** FE + BE.

### 32.1 Objective

Pilot MFIs' developers can self-serve: sign up, get a test key, read docs, call the sandbox, and see results in the dashboard, including PDF.

### 32.2 Deliverables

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

### 32.3 Exit criteria

- [ ] An engineer outside the team follows the getting-started guide and makes a successful sandbox call in **< 30 minutes** (PRD KPI).
- [ ] Same sandbox request returns identical scoring fields every time (FR-5.2).
- [ ] PDF contains report ID, model and data versions, timestamp, QR code, 3-decimal coordinates and the limitations statement.
- [ ] Changing policy thresholds changes the recommendation and never the score (FR-1.5), proven by an automated test.
- [ ] At least 2 pilot developers have test keys.
- [ ] Production change freeze for the holiday window announced.

---

## 33. Holiday Window

**Dates:** 21 Dec 2026 to 1 Jan 2027.

| Allowed | Not allowed |
|---|---|
| Long-running Sentinel-1 compute (unattended Spot jobs with checkpointing) | Production launches or live keys |
| Bug fixes to sandbox | Schema migrations in production |
| Documentation, runbooks | |
| Light on-call for sandbox (best effort) | |

---

## 34. M3: Pilot Launch

**Date:** Fri 15 Jan 2027 (W9). **Owner:** TL (technical) and PO (commercial and legal).

### 34.1 Objective

The first 2 MFIs use TerraTrix with live keys on real loan applications, under signed DPAs and a completed DPIA.

### 34.2 Deliverables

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
| M3-E3 | Production alarms, on-call rota, status page, runbooks (§20.4) | E |
| M3-F1 | DPAs signed with pilots 1 and 2 (incl. calibration use, CR-10) | F |
| M3-F2 | DPIA completed and signed off | F |
| M3-F3 | NDPC registration filed (CR-3) | F |
| M3-F4 | Cross-border transfer basis documented (CR-8) | F |
| M3-F5 | Credit officer training session and one-page guide per pilot | F + D |

### 34.3 Exit criteria

See the gate checklist in §41.3. Headline:

- [ ] 2 MFIs have live keys and have created at least 20 live reports each in the first week.
- [ ] Load test passes the NFRs in TRD §27 (p95 < 500 ms at 50 req/s; 500-row batch < 2 min).
- [ ] No open high or critical security findings.
- [ ] DPA, DPIA, NDPC filing, transfer basis: all done and filed in `docs/compliance/`.

### 34.4 Risks and fallback

| Risk | Fallback |
|---|---|
| Sentinel-1 not ready | Launch on data_version `2026.12` (no `INUND_FREQ`), disclose lower flood confidence; publish S1 version in W10 to W11 |
| DPA signed by only 1 MFI | Launch with 1; second joins in W10 |
| Load test fails | Scale tasks, enable ephemeral flood stack copy, add RDS read replica for `ref` lookups |

---

## 35. M4: Backtest Report v1

**Date:** Fri 5 Feb 2027 (W12). **Owner:** DS.

### 35.1 Objective

Answer the most important product question with evidence: **do TerraTrix scores separate higher-default loans from lower-default loans?** Using point-in-time scores and the metrics pre-registered at M2.

### 35.2 Deliverables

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

### 35.3 Exit criteria

- [ ] Backtest executed on ≥ 2 MFIs' historical loans.
- [ ] Each result is reported against its pre-registered target with confidence intervals and sample sizes, **whether it passes or not**.
- [ ] Where the sample is below 1,000 loans or 100 defaults (TRD §24.6), the report says so prominently.
- [ ] Leakage test (no input after as-of date) passes in CI.
- [ ] Results shared with the participating MFIs in a review meeting.

### 35.4 Decision point after M4

| Outcome | Action |
|---|---|
| Meets targets | Use in sales material; proceed to M6 recalibration to improve further |
| Mixed (e.g. hazard-season lift positive, standalone AUC < 0.60) | Position as hazard-season tool and portfolio concentration view; prioritize recalibration |
| Fails all | Pause sales claims; root-cause (data quality, outcome definition, weights); extend pilot; re-test at M6 |

---

## 36. M5: All Five Pilots Live

**Date:** Fri 19 Feb 2027 (W14). **Owner:** PO.

### 36.1 Deliverables

| ID | Deliverable | WS |
|---|---|---|
| M5-F1 | DPAs and onboarding for pilots 3, 4, 5 | F |
| M5-C1 | Monthly invoice generation (manual send) matching the ledger (FR-4.5) | C |
| M5-C2 | DSR processor with tombstones and deletion certificates (CR-7) | C |
| M5-C3 | Audit log CSV export (FR-3.11) | C |
| M5-D1 | Compliance page UI (FR-3.12) | D |
| M5-E1 | Weekly model drift job and model dashboard | E + B |
| M5-B1 | Backtest for MFIs 3 to 5 as their data arrives | B |

### 36.2 Exit criteria

- [ ] 5 MFIs with live keys, each with ≥ 50 live reports in the last 2 weeks.
- [ ] At least 1 MFI integrated via API or batch (not just dashboard).
- [ ] Usage page totals equal the ledger for every org (automated reconciliation check).
- [ ] Pilot health review: weekly usage, support tickets, NPS-style feedback collected.

---

## 37. M6: Recalibration v1.1

**Date:** Fri 2 Apr 2027 (W20). **Owner:** DS.

### 37.1 Work

| Week | Work |
|---|---|
| W15 to W16 | Collect outcome updates from pilots; merge with historical backtest data; data quality report |
| W17 to W18 | Fit regularized logistic regression with MFI fixed effects (TRD §24.5); grouped cross-validation by MFI and year; constrain weights non-negative and summing to 1 |
| W18 to W19 | External reviewer reads results; produce `v1.1.yaml` + methodology changelog |
| W19 | Full pipeline run with `model_version 1.1`; QA; golden report diff review |
| W20 | Release `1.1` to production **as opt-in per org**; default remains 1.0 until each pilot's risk manager approves the switch |

### 37.2 Exit criteria

- [ ] Out-of-sample AUC of 1.1 > 1.0 on the same folds (otherwise 1.1 is not released, per TRD §24.5).
- [ ] Old reports still return their original `model_version` payload.
- [ ] Each pilot informed with a one-page "what changed and why".
- [ ] Switching default to 1.1 happens before peak origination only with written pilot approval.

### 37.3 Other work in W15 to W20

- Privacy mode (`h3_cell` input) (FR-1.9, P2).
- External penetration test (W18 to W19) and remediation.
- Performance and cost review; RDS sizing decision.
- Outlook promoted from beta if skill evaluation acceptable.

---

## 38. M7: Paid Conversion

**Date:** Fri 14 May 2027 (W26). **Owner:** PO.

### 38.1 Work

| Week | Work |
|---|---|
| W21 to W22 | Pricing validation interviews with each pilot (₦2,000 standard, ₦500 repeat, subscription tiers); usage-based cost estimates per MFI from the ledger |
| W22 to W23 | Commercial proposals; SLA document (99.5% availability, support hours); Enterprise asks (SSO, IP allowlist) logged for Phase 2 |
| W23 to W24 | DR drill (restore in eu-west-1), pen-test fixes verified, ASVS L2 evidence pack |
| W24 to W26 | Contracts signed; plans switched to take effect at each pilot's 6-month expiry; Phase 2 plan approved |

### 38.2 Exit criteria

- [ ] ≥ 3 of 5 MFIs have signed paid agreements.
- [ ] Pen test: no open high or critical findings.
- [ ] DR drill completed within RTO 4 h, report filed.
- [ ] Phase 2 roadmap and budget approved.

---

## 39. Week-by-Week Plan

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

## 40. Requirements Traceability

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

## 41. Go / No-Go Gate Checklists

### 41.1 M0 gate

- [x] Reviewer feedback resolved or logged
- [x] `v1.0.yaml` and calendars tagged `rc1`
- [x] Planting buckets and historical windows agreed (ARCHITECTURE C2, C3)
- [ ] Crop list confirmed with ≥ 2 MFIs (Open: six crops kept provisionally; MFI confirmation outstanding.)

### 41.2 M1 gate

- [ ] All M1 exit criteria in §31.3 checked
- [ ] Golden reports and reference locations green in CI
- [ ] No P0 bug open against the risk report endpoint

### 41.3 M3 gate (production launch: strictest)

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

### 41.4 M6 gate (model release)

- [ ] Out-of-sample AUC improvement shown on grouped CV
- [ ] External reviewer read-out
- [ ] Golden report diffs reviewed and explained
- [ ] Opt-in mechanism tested; 1.0 reports unchanged

### 41.5 M7 gate

- [ ] ≥ 3 paid contracts signed
- [ ] Pen test clean of high/critical
- [ ] DR drill report filed

---

## 42. Delivery Risk Register

| # | Risk | Likelihood | Impact | Early warning | Mitigation | Owner |
|---|---|---|---|---|---|---|
| R1 | ERA5-Land downloads delayed by CDS queue | Medium | High (heat hazard) | Request not running by W1 | Submit in W0; split into yearly requests; NASA POWER fallback for dev | GEO |
| R2 | HAND / drainage network noisy on flat floodplains (Niger-Benue) | Medium | High | Reference flood points not HIGH in W4 | Tune threshold vs OSM rivers; burn known river lines into DEM; consult hydrologist | GEO |
| R3 | Sentinel-1 processing larger than estimated | High | Medium (off critical path) | Pilot tile takes > 1 h | Process only peak months (Aug to Oct); 30 m output; Spot with checkpointing; launch without it | GEO |
| R4 | External reviewer unavailable or late | Medium | High | No confirmed date by W0 | Book two candidates; internal freeze with later review | DS |
| R5 | MFIs slow to sign DPAs | High | High | No DPA redlines by W6 | Start legal in W0; simple DPA; escalate via MFI CEO sponsor | PO |
| R6 | MFIs cannot share clean historical loan data | High | High (M4) | No file by W10 | Simple template; accept partial data; on-site help cleaning; start with strongest partner | PO + DS |
| R7 | Backtest sample too small for conclusions | High | Medium | < 1,000 loans pooled | Pool across MFIs; emphasize hazard-season lift; extend to M6 | DS |
| R8 | Mockup-driven scope creep (global assets, financial impact) | Medium | Medium | Tickets referencing mockup suite | Mockup revision in W1 (§14.6); PO approves UI scope | PO + FE |
| R9 | Small team, key-person dependency (GEO, DS) | Medium | High | Sick leave / attrition | Pair on pipeline; runbooks for every pipeline stage; fixture region for reproducibility | TL |
| R10 | Holiday slowdown spills over | Medium | Medium | W8 velocity < 70% | Front-load M3 prep in W6 to W7; keep W8 scope minimal | TL |
| R11 | Latency target missed due to S3 COG reads from Cape Town | Low | Medium | p95 > 300 ms in W5 smoke | Ephemeral local copy of flood stack | TL |
| R12 | RDS undersized for `cell_scores` | Medium | Low | Buffer cache hit < 95% in load test | `hist_window` = 30 only; compact indicators; r6g.large | OPS |
| R13 | Hosting region rejected by a pilot (data residency) | Low | High | Raised during DPA | Document transfer basis early; architecture is region-portable via Terraform | PO |
| R14 | Licence problem discovered for a data source | Low | Medium | `data-licences.md` review | Alternatives per hazard in TRD §16; precomputed data keeps service running | GEO |
| R15 | Outlook skill too low to be useful | Medium | Low | Skill evaluation in W15 | Keep beta label; do not use in default policy | DS |

---

## 43. Definition of Done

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

## 44. Cadence and Governance

| Ritual | Frequency | Who | Output |
|---|---|---|---|
| Sprint planning | Every 2 weeks (Monday) | Team | Sprint goal tied to the next milestone |
| Daily stand-up | Daily, 15 min | Team | Blockers |
| Workstream sync (A + B) | Twice weekly | GEO, DS | Pipeline and methodology alignment |
| Demo | End of each sprint | Team + PO | Working software in staging |
| Milestone gate review | At each milestone | TL, PO, relevant leads | Go / no-go against §41 |
| Pilot health review | Weekly from M3 | PO + TL | Usage, issues, feedback |
| Model governance | Before any `model_version` or `data_version` promotion | DS, TL, (reviewer for model) | Signed promotion record |
| Risk review | Every 2 weeks | TL + PO | Updated §42 |
| Architecture review | When an ADR is proposed | TL + leads | ADR accepted / rejected |

Sprints (2 weeks): S1 = W1 to W2 (M0), S2 = W3 to W4, S3 = W5 to W6 (M1 mid-sprint), S4 = W7 + W8 (M2, holiday between), S5 = W9 to W10 (M3), S6 = W11 to W12 (M4), S7 = W13 to W14 (M5), then S8 to S13 through W26.

---

## 45. Phase 2 and Phase 3 Roadmap

Indicative; refined after M7 based on pilot feedback and backtest results.

### 45.1 Phase 2 (about June to December 2027)

| Theme | Items | PRD ref |
|---|---|---|
| Billing | Paystack payment links and automated invoicing; self-serve plan changes | FR-4.5, PRD §6 |
| Scale | Batch up to 10,000 rows (chunked parallel workers); read replica for `ref` | PRD §6 |
| In-season monitoring | MODIS/Sentinel-2 NDVI anomalies, flood event alerts per portfolio cell, notification channels | PRD §6 |
| Portfolio | Exposure limits per state/LGA/hazard, alerts when concentration exceeds policy | PRD §6 |
| Geography | Ghana and Niger: boundaries, AEZs, crop calendars, normalization population per country | PRD §6 |
| Input | Plot polygon input (zonal flood statistics over the plot) | PRD §6 |
| Branding | Co-branded PDFs per tenant | PRD §6 |
| SDKs | PHP and Java | PRD §6 |
| Validation | Self-serve backtest for clients | PRD §6 |
| Enterprise | SSO (SAML/OIDC), IP allowlists, custom crops and zones, SLA tiers | PRD §8 |
| Localization | Hausa, Yoruba, Igbo reason texts; French for Niger | TRD §27 |
| Events | More webhook events (report.created, data_version.published, alert.triggered) | PRD §6 |

### 45.2 Phase 3 (2028)

- Wider West Africa coverage (Senegal, Mali, Burkina Faso, Côte d'Ivoire, Benin, Togo).
- Climate projection layer (CMIP6-downscaled) for longer-tenor lending, reported separately like the outlook.
- Outcome-data network effects: per-zone calibrated models as the outcome dataset grows.
- Consider splitting `risk` scoring into a dedicated service if team and load justify it (ADR-001 revisited).

---

*End of document.*
