# TerraTrix: Product Requirements Document (PRD) & Technical Requirements Document (TRD)

| Field | Value |
|---|---|
| Product | TerraTrix, Climate Risk Intelligence API and Dashboard |
| Document version | 2.0 (MVP, revised) |
| Supersedes | v1.0 (MVP) |
| Status | Draft for engineering and co-founder review |
| Owner | Product & Engineering |
| Primary market | Nigeria (Phase 1), West Africa (Phase 2) |
| Last updated | October 2026 |

---

## Table of Contents

**Part 1: Product Requirements (PRD)**

1. [What Changed from v1.0](#1-what-changed-from-v10)
2. [Executive Summary](#2-executive-summary)
3. [Problem Statement](#3-problem-statement)
4. [Goals, Non-Goals and Success Metrics](#4-goals-non-goals-and-success-metrics)
5. [Users and Personas](#5-users-and-personas)
6. [Scope: MVP vs Later Phases](#6-scope-mvp-vs-later-phases)
7. [Functional Requirements](#7-functional-requirements)
8. [Pricing and Packaging](#8-pricing-and-packaging)
9. [Compliance and Data Protection Requirements](#9-compliance-and-data-protection-requirements)
10. [Product Limitations and Required Disclosures](#10-product-limitations-and-required-disclosures)
11. [Release Plan and Milestones](#11-release-plan-and-milestones)
12. [Product Risks and Mitigations](#12-product-risks-and-mitigations)
13. [Open Questions](#13-open-questions)

**Part 2: Technical Requirements (TRD)**

14. [System Architecture](#14-system-architecture)
15. [Technology Stack](#15-technology-stack)
16. [Data Sources](#16-data-sources)
17. [Offline Data Pipeline](#17-offline-data-pipeline)
18. [Risk Scoring Methodology](#18-risk-scoring-methodology)
19. [Online Serving Path](#19-online-serving-path)
20. [API Specification](#20-api-specification)
21. [Data Model](#21-data-model)
22. [Batch Processing](#22-batch-processing)
23. [PDF Report Generation](#23-pdf-report-generation)
24. [Backtesting and Validation Framework](#24-backtesting-and-validation-framework)
25. [Security](#25-security)
26. [Privacy Engineering](#26-privacy-engineering)
27. [Non-Functional Requirements and SLOs](#27-non-functional-requirements-and-slos)
28. [Observability](#28-observability)
29. [Infrastructure and Deployment](#29-infrastructure-and-deployment)
30. [Testing Strategy](#30-testing-strategy)
31. [Repository Structure](#31-repository-structure)
32. [Engineering Milestones](#32-engineering-milestones)
33. [Appendices](#33-appendices)

---

# PART 1: PRODUCT REQUIREMENTS DOCUMENT

## 1. What Changed from v1.0

Version 2.0 closes the gaps identified in the v1.0 review. Each gap maps to the section that resolves it.

| # | Gap in v1.0 | Resolution in v2.0 | Section |
|---|---|---|---|
| G1 | "Farm-level" accuracy was overstated. NASA POWER (~50 km) and CHIRPS (~5.5 km) cannot resolve a 1 to 2 ha plot. | Product is positioned as **location-level climate risk with plot-level flood exposure**. Each hazard reports its native resolution. Heat moves to ERA5-Land (~9 km). Flood uses 30 m terrain data. | 10, 16, 18 |
| G2 | Elevation was returned in the API, but no elevation dataset was listed. | Copernicus DEM GLO-30 added, with in-house HAND (Height Above Nearest Drainage) derived from it. | 16, 17 |
| G3 | Scoring methodology (the core IP) was undefined. | Full methodology: indicators, normalization, crop weighting, composite logic, risk bands, confidence and reason codes. | 18 |
| G4 | `crop_type` was accepted but had no effect. | Crop calendars and crop-specific thresholds per agro-ecological zone drive indicator windows and weights. | 18.4, Appendix B |
| G5 | Purely backward-looking, while loans run 6 months. | Optional **seasonal outlook** layer, reported separately from the baseline score. | 7 (FR-1.6), 18.8 |
| G6 | Recommendation text was hardcoded. | Recommendations come from **tenant-configurable policy rules**. TerraTrix supports decisions, it does not make them. | 7 (FR-1.5) |
| G7 | Under-3s latency target was not achievable with live satellite calls. | All hazard indicators are **precomputed offline**. The online path is a lookup. Target p95 < 500 ms. | 17, 19, 27 |
| G8 | Google Earth Engine commercial licensing was not addressed. | GEE is not used in the serving path. Open-licence sources and Copernicus Data Space or Microsoft Planetary Computer are used for processing. | 16 |
| G9 | "No PII linked to GPS" was inaccurate, and AES-256 on coordinates conflicted with PostGIS indexing. | Applicant farm coordinates are treated as personal data. Storage and caching are keyed by **grid cell**. Exact coordinates are envelope-encrypted, retention-limited and never indexed. | 9, 26 |
| G10 | Validation metric ("high correlation") was not testable. | Defined backtesting metrics, point-in-time scoring and pre-registered success thresholds. | 4.3, 24 |
| G11 | Per-report pricing ignored that nearby farms share most of the same data. | Repeat-cell pricing, batch tiers and portfolio subscription. | 8 |
| G12 | Competitive positioning against Pula was weak. | Positioning narrowed to lender underwriting workflow plus West African calibration. | 2.3 |
| G13 | Model versioning and auditability were missing. | Every score carries `model_version` and `data_version`. Reports are immutable and reproducible. | 7 (FR-1.7), 18.10 |
| G14 | Infrastructure issues (Lambda with GDAL, "CloudFront API Gateway"). | ECS Fargate behind an ALB. CloudFront only for the dashboard. | 29 |

---

## 2. Executive Summary

### 2.1 Product

TerraTrix is a Climate Risk Intelligence API and web dashboard. It lets Nigerian microfinance banks (MFBs), agricultural lenders and weather-index insurers assess the climate risk of a farm location in under a second.

A client sends a GPS coordinate and a crop. TerraTrix returns:

- A **composite climate risk score** (0 to 100) with a risk band.
- **Sub-scores** for flood, drought and heat stress, each with plain-language reason codes.
- **Historical evidence** behind each sub-score (for example, dry spells per season, flowering-period heat days, historical inundation).
- A **confidence level** and the native resolution of each hazard.
- An optional **seasonal outlook** for the coming growing season.
- A **policy recommendation** based on rules the lender configures.

### 2.2 Why now

- Lenders already collect farm GPS coordinates in digital loan origination flows, but they have no objective way to use them in underwriting.
- Open satellite and reanalysis datasets now cover 30+ years at useful resolution, at zero data cost.
- The 2022 floods showed lenders that concentrated climate exposure in a portfolio can wipe out a season's book.

### 2.3 Positioning

TerraTrix is **infrastructure for lenders**, not an insurance product and not a farm-management app.

| Player type | Examples | What they sell | How TerraTrix differs |
|---|---|---|---|
| Index insurance and insurtech | Pula, ACRE Africa | Insurance product design and distribution, often B2B to insurers and governments | TerraTrix focuses on the **loan underwriting decision** and plugs into the lender's own system |
| Agri-intelligence platforms | Cropin | Farm management and crop monitoring for agribusinesses | TerraTrix is a scoring API, not a farm operations tool |
| Global climate analytics | Jupiter Intelligence, ClimateAi | Enterprise climate risk for large corporates and assets | TerraTrix is priced and calibrated for **smallholder-scale lending in West Africa** |

The defensible core is:

1. A scoring model **calibrated on West African agro-ecological zones and crop calendars**.
2. A growing **outcome dataset** (scores matched to repayment results) from pilot partners, which no global provider has.
3. A **workflow fit**: API, batch, PDF for physical credit files, and portfolio views built for MFI credit teams.

---

## 3. Problem Statement

Nigeria has over 36 million smallholder farmers, and most of them are excluded from formal credit and insurance. The core reason is information asymmetry. Lenders cannot measure the climate risk of a specific farm location cheaply, accurately or at scale.

Without that data, lenders:

- Reject agricultural loans outright.
- Charge high interest rates to cover unpriced risk.
- Rely on collateral and guarantors that say nothing about environmental exposure.
- Build portfolios with hidden geographic concentration (for example, many loans on the same flood plain).

Climate exposure in Nigeria is geographically concentrated:

- **Flood:** along the Niger and Benue river basins, including Kogi, Benue, Niger, Anambra and Bayelsa.
- **Drought and heat:** across the northern agricultural belts, including Sokoto, Kano and Borno.

---

## 4. Goals, Non-Goals and Success Metrics

### 4.1 Goals (MVP)

1. Give credit officers an objective climate risk score for any farm location in Nigeria, in under one second.
2. Integrate with 5 pilot MFIs through API, batch upload or dashboard.
3. Prove, through backtesting on pilot repayment data, that TerraTrix scores separate higher-default loans from lower-default loans.
4. Give each MFI a portfolio view of climate concentration across its active agricultural loans.

### 4.2 Non-Goals (MVP)

- TerraTrix does **not** make automated credit decisions. It provides decision support.
- TerraTrix does **not** issue, price or sell insurance policies.
- TerraTrix does **not** collect farmer names, phone numbers, BVNs or other direct identifiers.
- No mobile app for farmers in the MVP.
- No coverage outside Nigeria in the MVP.
- No real-time crop monitoring during the season (Phase 2).

### 4.3 Success Metrics

**Product and business KPIs**

| KPI | Target (pilot phase) |
|---|---|
| Pilot MFIs integrated (API or batch, in live use) | 5 |
| Reports generated per active MFI per month | ≥ 200 |
| Pilot-to-paid conversion | ≥ 3 of 5 MFIs |
| Time from signup to first successful API call (sandbox) | < 30 minutes |

**Technical KPIs**

| KPI | Target |
|---|---|
| Single report latency, p95 | < 500 ms |
| Single report latency, p99 | < 1.5 s |
| Batch of 500 locations, end-to-end | < 2 minutes |
| Monthly API availability | ≥ 99.5% |

**Model validation KPIs (pre-registered before any backtest is run)**

These thresholds are agreed before seeing partner data, so results cannot be tuned after the fact.

| Metric | Definition | Target |
|---|---|---|
| Quartile default ratio | Default rate (90+ days past due) in the highest risk quartile ÷ default rate in the lowest risk quartile | ≥ 1.5× |
| Standalone AUC | Area under ROC curve, TerraTrix composite score vs 90+ DPD outcome | ≥ 0.60 |
| Incremental AUC | AUC improvement when TerraTrix score is added to the MFI's existing baseline variables | ≥ +0.03 |
| Hazard-season lift | Default rate in seasons where the scored hazard actually occurred, high-risk vs low-risk locations | Directionally higher, statistically tested |

---

## 5. Users and Personas

| Persona | Role and goal | Key workflow | Primary surface |
|---|---|---|---|
| **P1: Credit Officer** (MFI) | Decide whether a farm location is acceptable for a 6-month agricultural loan, and on what terms | Enters coordinates or picks a point on the map, reads score and reasons, downloads PDF for the credit file, follows policy recommendation | Dashboard, or TerraTrix embedded in the MFI's own loan system |
| **P2: Insurance Underwriter** | Price weather-index cover for a cluster of farms | Uploads CSV of locations, reviews hazard breakdown and historical evidence, exports results to pricing model | Dashboard batch, API |
| **P3: Head of Credit / Risk Manager** | Understand climate concentration across the loan book and set policy | Views portfolio map and risk distribution, configures recommendation thresholds, reviews backtest results | Dashboard portfolio and policy pages |
| **P4: Developer / Integrator** (MFI or vendor) | Integrate TerraTrix into a loan management system | Reads API docs, uses sandbox keys, tests webhooks, moves to live keys | API docs, sandbox |
| **P5: Organization Admin** | Manage users, keys, usage and billing | Invites users, assigns roles, creates and revokes API keys, monitors quotas, views invoices | Dashboard settings |
| **P6: Compliance / DPO** (MFI) | Confirm data handling meets NDPA and internal policy | Reviews data processing agreement, retention settings, audit log exports | Dashboard compliance page |

---

## 6. Scope: MVP vs Later Phases

| Capability | MVP (Phase 1) | Phase 2 | Phase 3 |
|---|---|---|---|
| Single-location risk report (API + dashboard) | ✅ | | |
| Flood, drought, heat sub-scores with reason codes | ✅ | | |
| Crop-aware scoring (6 crops) | ✅ | More crops | |
| Seasonal outlook layer | ✅ (beta) | Full | |
| Batch scoring (CSV/JSON, up to 500) | ✅ | Up to 10,000 | |
| PDF report | ✅ | Co-branding per tenant | |
| Tenant policy rules for recommendations | ✅ | | |
| Portfolio map and concentration view | ✅ (basic) | Exposure limits and alerts | |
| API keys, quotas, usage metering | ✅ | | |
| Invoicing and online payment (Paystack) | Manual invoices | ✅ Automated | |
| Backtesting tool (internal) | ✅ | Self-serve for clients | |
| Webhooks | ✅ (batch complete) | More events | |
| In-season monitoring and alerts (NDVI, flood events) | | ✅ | |
| Coverage beyond Nigeria | | Ghana, Niger | Wider West Africa |
| Plot-boundary (polygon) input | | ✅ | |
| SDKs | Python, JavaScript/TypeScript | PHP, Java | |

---

## 7. Functional Requirements

Priority: **P0** = required for pilot launch, **P1** = required before paid conversion, **P2** = nice to have.

### Feature 1: Climate Risk Engine API

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-1.1 | `POST /api/v1/risk-report` accepts `latitude`, `longitude`, `crop_type`, optional `season_start`, optional `historical_years` (default 30), optional `client_reference` | P0 | Valid request returns 201 with a report. Invalid coordinates or unsupported crop return 422 with a field-level error. |
| FR-1.2 | Coordinates outside Nigeria are rejected | P0 | Returns 422 `location_out_of_coverage`. Point-in-polygon check against national boundary with a 1 km buffer for border farms. |
| FR-1.3 | Response contains composite score (0 to 100), risk band, three sub-scores, historical evidence per hazard, confidence, resolution per hazard and data sources | P0 | Schema matches section 20. All numeric fields have documented units. |
| FR-1.4 | Every sub-score includes 1 to 3 **reason codes** with human-readable text explaining the main drivers | P0 | Reason codes come from the fixed catalogue in Appendix C. Text is available in English. |
| FR-1.5 | Response includes a `recommendation` from the tenant's **policy rules** (or TerraTrix default rules if none are configured) | P0 | Changing tenant thresholds changes the recommendation, never the score. |
| FR-1.6 | Optional `include_seasonal_outlook=true` returns tercile probabilities (below / near / above normal rainfall and temperature) for the coming season | P1 | Outlook is reported **separately** from the baseline score. Baseline score is never silently modified. |
| FR-1.7 | Every report stores `model_version`, `data_version` and a unique `report_id`, and is **immutable** | P0 | `GET /api/v1/risk-report/{id}` returns the identical payload months later, even after model upgrades. |
| FR-1.8 | Support `Idempotency-Key` header | P1 | Repeating a request with the same key within 24 h returns the original report and is not billed twice. |
| FR-1.9 | Privacy mode: client may send an H3 cell index instead of exact coordinates | P2 | Report is produced at cell level. Flood precision is reduced and the response says so. |

### Feature 2: Batch Scoring

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-2.1 | Upload CSV or JSON of up to 500 locations (columns: `client_reference`, `latitude`, `longitude`, `crop_type`, optional `season_start`) | P0 | Upload is validated before any scoring. Row-level errors are returned without failing the whole job. |
| FR-2.2 | Batch runs asynchronously, with status `queued`, `processing`, `completed`, `completed_with_errors`, `failed` | P0 | Status endpoint and dashboard progress bar reflect real progress. |
| FR-2.3 | Results downloadable as CSV and JSON | P0 | One row per input row, same order, with `client_reference` preserved. |
| FR-2.4 | Webhook on batch completion, signed with HMAC-SHA256 | P1 | Signature verifiable with documented algorithm. Retries with exponential backoff for 24 h. |

### Feature 3: B2B Web Dashboard

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-3.1 | Email and password login with mandatory email verification. Optional Google / Microsoft sign-in. | P0 | JWT access token (15 min) + rotating refresh token in httpOnly cookie. |
| FR-3.2 | Multi-factor authentication (TOTP) | P1 | Org admin can enforce MFA for all members. |
| FR-3.3 | Multi-tenant organizations with roles: `owner`, `admin`, `risk_manager`, `credit_officer`, `developer`, `viewer` | P0 | Users can only see their own organization's data. Verified by automated tenant isolation tests. |
| FR-3.4 | Interactive map: click a point or type coordinates to get a report. Hazard layers (flood, drought, heat) can be toggled. | P0 | Report appears in under 1 s after click on a normal connection. |
| FR-3.5 | Report detail page with score, reasons, evidence charts (seasonal rainfall history, heat days per season) | P0 | Charts render the same values as the API payload. |
| FR-3.6 | One-click PDF download for physical credit files | P0 | PDF includes report ID, model version, timestamp, QR code linking to the online report, and limitations statement. |
| FR-3.7 | Portfolio view: all reports for the organization on a map, with distribution by risk band, state, LGA and crop | P1 | Filters by date range, crop, band and officer. Export to CSV. |
| FR-3.8 | Policy rules page: risk managers set score thresholds and recommendation labels | P0 | Changes are versioned and logged in the audit log. |
| FR-3.9 | API key management: create, label, scope (live/test), revoke | P0 | Full key shown once on creation. Only prefix shown afterwards. |
| FR-3.10 | Usage page: reports by day, by key, by user, and quota remaining | P0 | Numbers match the billing ledger. |
| FR-3.11 | Audit log: logins, key changes, policy changes, report creation, exports | P1 | Exportable as CSV by admins. |
| FR-3.12 | Compliance page: signed DPA, retention setting, data export and deletion requests | P1 | Retention changes apply to new and existing records. |

### Feature 4: Usage Metering, Quotas and Billing

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-4.1 | Every billable event (new report, batch row) is written to an append-only usage ledger | P0 | Ledger total equals the number of successfully created reports. |
| FR-4.2 | Rate limiting per API key (requests per minute) and quota per organization (reports per month) | P0 | Exceeding limits returns 429 with `Retry-After` and rate limit headers. |
| FR-4.3 | Repeat-cell pricing: a report for a grid cell and crop the same organization already scored in the same season is billed at the repeat rate | P1 | Invoice line items separate standard and repeat reports. |
| FR-4.4 | Plans: Pilot, Pay-per-report, Portfolio Subscription, Enterprise | P0 | Plan determines quota, rates and features. |
| FR-4.5 | Monthly invoice generation (manual send in MVP, Paystack payment links in Phase 2) | P1 | Invoice PDF matches ledger for the period. |

### Feature 5: Developer Experience

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-5.1 | Public API reference generated from OpenAPI, plus a getting-started guide | P0 | Every endpoint has a request and response example. |
| FR-5.2 | Sandbox environment with test keys (`tt_test_...`) returning realistic, deterministic data at no cost | P0 | Same request always returns the same sandbox response. |
| FR-5.3 | Python and TypeScript SDKs | P1 | Published to PyPI and npm, covered by integration tests against sandbox. |
| FR-5.4 | Postman / Bruno collection | P1 | Imports and runs against sandbox without edits. |

### Feature 6: Validation and Backtesting (internal in MVP)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-6.1 | Accept anonymized historical loan files from pilot MFIs (location, disbursement date, tenor, crop, outcome) | P0 | No names, phone numbers or BVNs accepted. Upload rejected if those columns exist. |
| FR-6.2 | Score each historical loan **as of its disbursement date** (point-in-time), using only data available then | P0 | Unit test proves no data after disbursement date is used. |
| FR-6.3 | Produce a backtest report with the metrics in section 4.3 | P0 | Report includes sample size, confidence intervals and charts. |
| FR-6.4 | Store results to support recalibration of weights | P1 | Calibration runs are versioned and linked to `model_version`. |

---

## 8. Pricing and Packaging

Prices are indicative for the pilot and will be validated with partner MFIs.

| Plan | Who it is for | Price | Included |
|---|---|---|---|
| **Pilot** | First 5 MFIs, 6 months | Free | Up to 1,000 reports/month, batch, dashboard, PDF, backtest. In exchange for anonymized repayment outcomes and feedback. |
| **Pay-per-report** | Small MFIs, occasional use | ₦2,000 per standard report. Repeat-cell report: ₦500. | API, dashboard, PDF, batch up to 500 |
| **Portfolio Subscription** | MFIs with active agri books | Annual fee, tiered by reports/year | Discounted per-report rate, portfolio view, policy rules, priority support |
| **Enterprise** | Commercial banks, insurers | Custom | Higher limits, SLA, SSO, custom crops and zones, dedicated support |

**Why repeat-cell pricing exists:** drought and heat data are shared across a grid cell (about 5 km²), so ten farms in one village get nearly identical drought and heat evidence. Charging the full rate for each one penalizes lenders for doing more lending in one community. The repeat rate keeps the per-loan cost low while still charging for the plot-level flood check.

**Affordability check:** at ₦2,000, a report adds about 0.7% to 1.3% of the cost of a ₦150,000 to ₦300,000 loan. Repeat-cell reports bring this below 0.4%.

---

## 9. Compliance and Data Protection Requirements

> TerraTrix is not a lender or insurer. It is a data processor providing decision support to regulated institutions. Legal review by a Nigerian data protection and fintech lawyer is required before pilot launch.

### 9.1 Roles under the Nigeria Data Protection Act (NDPA) 2023

| Party | Role | Responsibility |
|---|---|---|
| Partner MFI / insurer | **Data controller** | Lawful basis and consent from the farmer for using their farm location in credit assessment |
| TerraTrix | **Data processor** | Process locations only on the controller's instructions, under a signed Data Processing Agreement (DPA) |

### 9.2 Requirements

| ID | Requirement |
|---|---|
| CR-1 | Treat exact farm coordinates linked to a loan application as **personal data**. The v1.0 claim that GPS records carry no PII is withdrawn. |
| CR-2 | Sign a DPA with every client before live keys are issued. |
| CR-3 | Register with the Nigeria Data Protection Commission (NDPC) as required by the NDPA and the NDPC's General Application and Implementation Directive (GAID), and file compliance audit returns as required. |
| CR-4 | Run and document a Data Protection Impact Assessment (DPIA) before pilot launch. |
| CR-5 | Never accept direct identifiers (name, phone, BVN, NIN) in any API field or upload. Reject uploads containing them. |
| CR-6 | Default retention of exact coordinates: 90 days, configurable by the client up to 24 months. Reports themselves retain only grid cell and derived values. |
| CR-7 | Support data export and deletion requests from controllers within 30 days. |
| CR-8 | Document the lawful basis for any cross-border transfer if hosting outside Nigeria (see section 29). |
| CR-9 | Scores are **decision support**. Client contracts and PDF reports state that the lender remains responsible for the credit decision, in line with CBN expectations on credit risk management and fair treatment of customers. |
| CR-10 | Use of pilot outcome data for model calibration must be explicitly permitted in the DPA, with outcome data anonymized and aggregated. |

### 9.3 Sector regulators

| Regulator | Relevance to TerraTrix |
|---|---|
| Central Bank of Nigeria (CBN) | Governs partner MFBs. TerraTrix supports their credit risk processes and must provide audit trails (model version, immutable reports). |
| National Insurance Commission (NAICOM) | Governs partner insurers using TerraTrix for index insurance pricing. |
| NDPC | Governs TerraTrix's own processing of personal data. |

---

## 10. Product Limitations and Required Disclosures

These statements appear in the API docs, the dashboard and every PDF report.

1. **Resolution.** Drought and heat risk are assessed at the grid cell level (about 5 to 9 km). Flood exposure is assessed at about 30 m. TerraTrix describes the climate risk of a **location**, not the farming practices, soil quality or management of a specific farm.
2. **Historical basis.** Baseline scores reflect 30 years of observed climate. Past patterns may not fully represent future conditions.
3. **Seasonal outlook.** Outlooks are probabilistic and have limited skill in some regions and seasons. They are shown separately and labeled as such.
4. **Not a credit decision.** Scores are one input to a lender's assessment. TerraTrix does not approve or decline loans.
5. **Data gaps.** Where data quality is reduced (for example, few cloud-free or radar observations for flood history), the confidence level is lowered and a reason code explains why.

---

## 11. Release Plan and Milestones

| Milestone | Target | Exit criteria |
|---|---|---|
| M0: Methodology freeze v0 | Week 2 | Indicators, weights, crop calendars reviewed by an agronomist or climate scientist |
| M1: Internal alpha | Week 5 | Single-point API live in staging with all three hazards |
| M2: Sandbox launch | Week 7 | Docs, test keys, dashboard map and PDF available to pilot developers |
| M3: Pilot launch | Week 9 | Live keys for first 2 MFIs, DPAs signed, DPIA complete |
| M4: Backtest report v1 | Week 12 | Backtest run on at least 2 MFIs' historical data, results shared |
| M5: All 5 pilots live | Week 14 | 5 MFIs in live use |
| M6: Recalibration v1 | Week 20 | Weights refit on pilot outcomes, `model_version` 1.1 released |
| M7: Paid conversion | Month 6 | ≥ 3 MFIs on paid plans |

---

## 12. Product Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Scores do not separate defaults in backtesting | Medium | High | Pre-registered metrics. Use hazard-season analysis, since climate explains some defaults, not all. Recalibrate on pilot data. Position as one input among several. |
| MFIs cannot share clean historical loan data | High | High | Provide a simple template. Accept partial data. Help clean it. Start backtest with the strongest partner. |
| Resolution limits challenged by sophisticated buyers | Medium | Medium | Disclose openly (section 10). Show native resolution per hazard. Plot-level flood is the precision story. |
| Slow integration with legacy loan systems | High | Medium | Dashboard and CSV batch work with zero integration. SDKs and hands-on support for API integration. |
| Regulatory change in data protection | Medium | Medium | Cell-keyed design, short retention, DPAs and DPIA from day one. |
| Data source becomes unavailable or changes licence | Low | Medium | Precomputed indicators are stored, so the service keeps running. Alternative source documented per hazard (section 16). |
| Pricing too high for small MFIs | Medium | Medium | Repeat-cell pricing and subscription. Validate pricing during pilot. |

---

## 13. Open Questions

1. Which 6 crops matter most to the 5 pilot MFIs? (Default proposal: maize, rice, sorghum, cassava, yam, cowpea.)
2. Will pilot MFIs share loan-level outcomes, or only aggregated outcomes by LGA? (Loan-level is strongly preferred.)
3. Hosting location: AWS af-south-1 (Cape Town) or a Nigerian provider? Depends on clients' data residency requirements.
4. Do any pilot MFIs need TerraTrix inside a specific core banking or loan system? If yes, which one?
5. Who will review the scoring methodology externally (university partner, NiMet contact, independent climate scientist)?
6. Should co-branded PDFs be in the MVP, or is a TerraTrix-branded PDF enough for pilot?

---

# PART 2: TECHNICAL REQUIREMENTS DOCUMENT

## 14. System Architecture

### 14.1 Core design principle

**Precompute everything, look up at request time.**

Nigeria covers about 924,000 km². At the CHIRPS resolution of 0.05° (about 5.5 km), that is roughly 30,000 land cells. Every hazard indicator for every cell, every crop and every season can be computed offline in a few hours and stored. The online API then does a lookup plus one small raster read for plot-level flood, which keeps latency well below 500 ms and removes any runtime dependency on NASA, Copernicus or Google services.

### 14.2 High-level architecture

```mermaid
flowchart LR
    subgraph Sources["Open data sources"]
        CH[CHIRPS rainfall]
        ER[ERA5-Land temperature]
        DEM[Copernicus DEM GLO-30]
        S1[Sentinel-1 SAR]
        GSW[JRC Surface Water]
        WC[ESA WorldCover]
        C3S[C3S seasonal forecasts]
    end

    subgraph Offline["Offline pipeline (ECS scheduled tasks)"]
        ING[Ingest and clip to Nigeria]
        IND[Compute indicators per cell and crop]
        FLD[Compute 30 m flood layers]
        NRM[Normalize and score]
        QA[Quality checks]
    end

    subgraph Storage
        S3[(S3: raw data, Zarr, COGs, PDFs)]
        PG[(PostgreSQL + PostGIS)]
        RD[(Redis)]
    end

    subgraph Online["Online services (ECS Fargate)"]
        API[FastAPI: Risk API]
        WK[Workers: batch, PDF, webhooks]
    end

    subgraph Clients
        MFI[MFI loan systems]
        DASH[Next.js dashboard]
    end

    Sources --> ING --> IND --> NRM --> QA
    ING --> FLD --> QA
    QA --> S3
    QA --> PG

    MFI -->|HTTPS| ALB[ALB + WAF] --> API
    DASH -->|HTTPS| ALB
    API --> RD
    API --> PG
    API -->|windowed read| S3
    API -->|enqueue| SQS[(SQS)] --> WK
    WK --> PG
    WK --> S3
    WK -->|signed webhook| MFI
```

### 14.3 Components

| Component | Responsibility | Runtime |
|---|---|---|
| **Ingestion jobs** | Download source data, clip to Nigeria plus a 50 km buffer, convert to Zarr or COG, store in S3 | ECS scheduled tasks (EventBridge Scheduler) |
| **Indicator jobs** | Compute per-cell, per-crop, per-season indicators from 30-year time series | ECS tasks, memory-optimized |
| **Flood terrain jobs** | Compute HAND, distance-to-river, historical inundation frequency at 30 m | ECS tasks, run once and on data refresh |
| **Scoring job** | Normalize indicators, apply crop weights, write cell scores for a `data_version` | ECS task |
| **Risk API** | Auth, validation, lookup, flood point sampling, policy rules, report persistence, metering | FastAPI on ECS Fargate |
| **Workers** | Batch scoring, PDF rendering, webhook delivery, usage aggregation | Python workers on ECS Fargate consuming SQS |
| **Dashboard** | B2B web portal | Next.js on ECS Fargate (or AWS Amplify), served via CloudFront |
| **Backtest service** | Point-in-time scoring of historical loans and metric reporting | Internal CLI + notebook, runs as ECS task |

---

## 15. Technology Stack

| Layer | Choice | Reason |
|---|---|---|
| API framework | Python 3.12, **FastAPI**, Pydantic v2, Uvicorn | Async, OpenAPI generation, and the geospatial ecosystem is Python-native |
| ORM and migrations | SQLAlchemy 2.0, GeoAlchemy2, Alembic | Mature, PostGIS support |
| Geospatial processing | xarray, rioxarray, rasterio, GDAL, GeoPandas, Shapely 2, NumPy, SciPy, Dask | Standard stack for raster and vector work |
| Grid indexing | **H3** (v4, resolution 7, about 5.2 km² per cell) | Stable cell IDs for caching, privacy and aggregation |
| Climate indices | `climate-indices` (SPI), `pymannkendall` (trend tests) | Well-tested implementations |
| Hydrology | WhiteboxTools or `pysheds` | Flow direction, accumulation and HAND from DEM |
| Database | PostgreSQL 16 + **PostGIS 3.4** (AWS RDS) | Spatial queries, boundaries, reports |
| Cache, rate limits | **Redis 7** (AWS ElastiCache) | Report cache, token-bucket rate limiting, idempotency keys |
| Queue | AWS SQS | Managed, simple, durable |
| Object storage | AWS S3 | Raw data, Zarr stores, COGs, PDFs |
| PDF | WeasyPrint (HTML/CSS to PDF) | Template-driven, no headless browser needed |
| Frontend | **Next.js** (App Router), TypeScript, Tailwind CSS, shadcn/ui, TanStack Query | Matches team skills |
| Maps | **MapLibre GL JS** (vector) or react-leaflet, with tile layers served from S3/CloudFront | MapLibre is open source with no per-load fees |
| Charts | Recharts | Simple evidence charts |
| Auth | Backend-issued JWT + rotating refresh tokens; OAuth2 for Google/Microsoft | Keeps auth in one service |
| Payments (Phase 2) | Paystack | Nigerian card and bank transfer support |
| IaC | Terraform | Reproducible environments |
| CI/CD | GitHub Actions | Build, test, deploy |
| Observability | OpenTelemetry, CloudWatch, Sentry | Traces, logs, errors |

> **Note on NestJS:** the scoring engine must stay in Python. If the team later wants auth, billing and dashboard APIs in NestJS, they can be split into a separate service that calls the Python risk service internally. For the MVP, one FastAPI service is simpler to run.

---

## 16. Data Sources

All sources are open and permit commercial use with attribution, unless noted. **Licences must be re-checked and recorded in `docs/data-licences.md` before launch.**

| Hazard / use | Dataset | Native resolution | Temporal coverage | Access | Role |
|---|---|---|---|---|---|
| Drought (rainfall) | **CHIRPS v2.0** daily (evaluate v3) | 0.05° (~5.5 km) | 1981 to present | UCSB CHC download | Primary rainfall |
| Drought cross-check | ERA5-Land total precipitation | 0.1° (~9 km) | 1950 to present | Copernicus CDS | Confidence (source agreement) |
| Heat stress | **ERA5-Land** 2 m temperature (daily max derived from hourly) | 0.1° (~9 km) | 1950 to present | Copernicus CDS | Primary temperature |
| Heat fallback | NASA POWER (MERRA-2 based) | 0.5° × 0.625° (~50 km) | 1981 to present | NASA POWER API | Fallback only |
| Flood terrain | **Copernicus DEM GLO-30** | ~30 m | Static | Copernicus / AWS Open Data | Elevation, HAND, slope |
| Flood water history | **JRC Global Surface Water** | 30 m | 1984 to 2021 | JRC / AWS Open Data | Permanent and seasonal water, occurrence |
| Flood event history | **Sentinel-1 GRD** (SAR, sees through cloud) | 10 m (processed to 30 m) | 2015 to present | Copernicus Data Space or Microsoft Planetary Computer | Annual peak-season flood extents (e.g. 2018, 2020, 2022, 2024) |
| Extreme rainfall | CHIRPS (Rx5day) | 0.05° | 1981 to present | As above | Pluvial flood signal |
| Vegetation (secondary) | MODIS MOD13Q1 NDVI | 250 m | 2000 to present | NASA LP DAAC | Season-quality signal, Phase 2 monitoring |
| Cropland mask | **ESA WorldCover** 2021 | 10 m | 2021 | ESA / AWS Open Data | Restrict normalization to farmland |
| Seasonal outlook | **Copernicus C3S** multi-system seasonal forecasts | 1° | Monthly issue | Copernicus CDS | Tercile probabilities |
| Seasonal (reference) | NiMet Seasonal Climate Prediction | State / zone level | Annual | NiMet publication | Narrative cross-check for reports |
| Boundaries | **geoBoundaries** or **GRID3 Nigeria** (state, LGA) | Vector | Current | Download | State, LGA lookup and coverage check |
| Agro-ecological zones | Derived from FAO / IITA zone definitions, digitized | Vector | Static | Internal | Crop calendar selection |

**Google Earth Engine:** not used in the production path. Commercial use of Earth Engine requires a paid licence. If the team uses GEE for exploration, results must be reproduced from the sources above before use in production.

**MERIT Hydro:** not used, because its licence restricts commercial use. HAND is computed in-house from Copernicus DEM.

---

## 17. Offline Data Pipeline

### 17.1 Stages

```mermaid
flowchart TD
    A[1. Ingest raw data] --> B[2. Clip, reproject, convert to Zarr / COG]
    B --> C[3. Build H3 cell index and cropland mask]
    C --> D[4. Compute climate indicators per cell, crop, season]
    B --> E[5. Compute 30 m flood layers]
    D --> F[6. Normalize to national cropland percentiles]
    E --> F
    F --> G[7. Compute sub-scores and composite per cell and crop]
    G --> H[8. Quality checks]
    H -->|pass| I[9. Publish data_version]
    H -->|fail| J[Alert, keep previous version live]
```

### 17.2 Stage details

**Stage 1 to 2: Ingest and prepare**

- Clip all rasters to Nigeria plus a 50 km buffer (bbox about 3.5°N to 14.5°N, 2.0°E to 15.5°E).
- Store gridded time series as **Zarr** in S3, chunked by time for per-cell series reads.
- Store static high-resolution layers (DEM, HAND, flood frequency, surface water) as **Cloud-Optimized GeoTIFFs** (COGs), EPSG:4326, with internal overviews.
- Record source URL, file checksum, download timestamp and licence for every file in `data_lineage`.

**Stage 3: Cell index**

- Generate all H3 resolution-7 cells covering Nigeria.
- For each cell, store centroid, state, LGA, agro-ecological zone and **cropland fraction** from WorldCover.
- Cells with cropland fraction < 5% are still scored but marked `low_cropland` (affects nothing but the normalization population).

**Stage 4: Climate indicators**

For each cell, crop and growing season (year), using the crop calendar for that cell's agro-ecological zone (Appendix B):

| Indicator | Code | Computation |
|---|---|---|
| Seasonal rainfall total | `RAIN_SEASON` | Sum of daily CHIRPS over the crop's growing window |
| Standardized Precipitation Index | `SPI_SEASON` | SPI over the growing window, gamma fit on 30-year baseline |
| Drought season frequency | `DRT_FREQ` | Share of 30 seasons with `SPI_SEASON ≤ -1.0` |
| Max consecutive dry days | `CDD_MAX` | Longest run of days < 1 mm in the growing window, averaged over 30 seasons |
| Dry spells per season | `DRY_SPELLS` | Count of runs ≥ 7 consecutive days < 1 mm in the window, averaged |
| Onset variability | `ONSET_SD` | Standard deviation (days) of rainy-season onset date (agronomic definition, Appendix B) |
| Rainfall trend | `RAIN_TREND` | Sen's slope of `RAIN_SEASON` over 30 years, with Mann-Kendall p-value |
| Sensitive-stage heat days | `HEAT_DAYS` | Mean days per season with Tmax above crop threshold during the crop's sensitive stage |
| Heat season frequency | `HEAT_FREQ` | Share of seasons with `HEAT_DAYS` ≥ 5 |
| Heat trend | `HEAT_TREND` | Sen's slope of `HEAT_DAYS` |
| Extreme 5-day rainfall | `RX5DAY` | 90th percentile of the seasonal max 5-day rainfall |

**Stage 5: Flood layers (30 m)**

| Layer | Code | Computation |
|---|---|---|
| Elevation | `ELEV` | Copernicus DEM GLO-30 |
| Height above nearest drainage | `HAND` | Flow direction and accumulation from hydrologically conditioned DEM. Drainage network threshold tuned against known rivers. HAND = elevation minus elevation of the nearest drainage cell along the flow path. |
| Distance to major river | `DIST_RIVER` | Euclidean distance to river network (Strahler order ≥ 4) |
| Surface water occurrence nearby | `GSW_OCC_500M` | Max JRC occurrence within 500 m |
| Historical inundation frequency | `INUND_FREQ` | Share of analysed peak flood seasons (Sentinel-1, 2016 onward) where the pixel was detected as flooded but is not permanent water |
| Observation coverage | `S1_COVERAGE` | Number of usable Sentinel-1 peak-season acquisitions (feeds confidence) |

Sentinel-1 flood detection uses VV backscatter change detection against a dry-season reference, with thresholding (Otsu per tile) and removal of permanent water (JRC), steep slopes (> 5°) and HAND > 20 m to reduce false positives.

**Stage 6 to 7:** normalization and scoring are described in section 18.

**Stage 8: Quality checks (blocking)**

- No cell has missing indicators for a supported crop.
- Indicator distributions shift by < 10% at the median compared with the previous `data_version` (unless a deliberate method change is flagged).
- 50 reference locations (known flood plains, known dry zones, known low-risk sites) return bands in their expected range.
- Spot check: 2022 flood-affected LGAs have materially higher mean flood scores than unaffected LGAs.

**Stage 9: Publish**

- Write all cell scores with a new `data_version` (e.g. `2026.10`).
- Switch the active version atomically in the `system_config` table.
- Invalidate Redis keys for the old version.

### 17.3 Schedule

| Job | Frequency |
|---|---|
| CHIRPS and ERA5-Land ingest | Monthly |
| Indicator and score recompute | Before each major planting season (at least twice a year), or on method change |
| Sentinel-1 flood extent update | Once per year after the peak flood season (November) |
| C3S seasonal outlook ingest | Monthly, on issue |
| DEM, HAND, WorldCover | On method change only |

---

## 18. Risk Scoring Methodology

This section defines the TerraTrix scoring model `model_version 1.0`. All weights and thresholds are stored in versioned configuration files (`scoring/config/v1.0.yaml`), not in code.

### 18.1 Overview

```mermaid
flowchart LR
    I[Raw indicators] --> P[Percentile rank vs national cropland]
    P --> S1[Flood sub-score]
    P --> S2[Drought sub-score]
    P --> S3[Heat sub-score]
    S1 --> C[Composite with max-hazard floor]
    S2 --> C
    S3 --> C
    C --> B[Risk band]
    I --> CF[Confidence]
    S1 --> RC[Reason codes]
    S2 --> RC
    S3 --> RC
    B --> PR[Tenant policy rules]
    PR --> R[Recommendation]
```

### 18.2 Step 1: Normalization

Each indicator is converted to a **percentile rank (0 to 100)** against the distribution of that indicator across all Nigerian cells with cropland fraction ≥ 5%, for the same crop.

- Higher percentile always means **higher risk**. Indicators where higher values mean lower risk (e.g. `HAND`, `DIST_RIVER`, `RAIN_SEASON`) are inverted.
- A score of 85 therefore means: "this location is riskier than 85% of Nigerian farmland for this crop on this hazard."
- Percentile tables are stored per `data_version` so scores are reproducible.

Why percentiles: they are easy to explain to credit officers, robust to outliers, and comparable across hazards with different units.

### 18.3 Step 2: Sub-scores

Each sub-score is a weighted mean of its normalized indicators.

**Flood sub-score**

| Indicator | Weight |
|---|---|
| `INUND_FREQ` (historical inundation) | 0.35 |
| `HAND` (inverted) | 0.30 |
| `DIST_RIVER` (inverted) | 0.15 |
| `GSW_OCC_500M` | 0.10 |
| `RX5DAY` | 0.10 |

**Drought sub-score**

| Indicator | Weight |
|---|---|
| `DRT_FREQ` | 0.30 |
| `DRY_SPELLS` | 0.25 |
| `CDD_MAX` | 0.15 |
| `ONSET_SD` | 0.15 |
| `RAIN_SEASON` (inverted) | 0.10 |
| `RAIN_TREND` (inverted, only if p < 0.1, else neutral 50) | 0.05 |

**Heat sub-score**

| Indicator | Weight |
|---|---|
| `HEAT_DAYS` | 0.50 |
| `HEAT_FREQ` | 0.35 |
| `HEAT_TREND` (only if p < 0.1, else neutral 50) | 0.15 |

These are **expert-prior weights** for v1.0. They are refit on pilot outcome data in v1.1 (section 24.5).

### 18.4 Step 3: Crop adjustment

Crop affects the score in three ways:

1. **Growing window:** indicators are computed only over that crop's season in that agro-ecological zone (Appendix B).
2. **Thresholds:** heat days use crop-specific Tmax thresholds at the sensitive stage (Appendix B).
3. **Hazard weights in the composite:** crops differ in vulnerability. For example, rice tolerates waterlogging better than maize, and cassava is drought-tolerant.

**Composite hazard weights by crop (v1.0 defaults)**

| Crop | Flood | Drought | Heat |
|---|---|---|---|
| Maize | 0.35 | 0.40 | 0.25 |
| Rice (rainfed lowland) | 0.25 | 0.45 | 0.30 |
| Sorghum | 0.30 | 0.40 | 0.30 |
| Cassava | 0.40 | 0.30 | 0.30 |
| Yam | 0.45 | 0.35 | 0.20 |
| Cowpea | 0.35 | 0.35 | 0.30 |

### 18.5 Step 4: Composite score

A plain weighted average can hide a single extreme hazard (a farm with flood 95 and drought 10 would average out to "medium"). TerraTrix applies a **max-hazard floor**:

```
weighted   = w_flood × flood + w_drought × drought + w_heat × heat
floor      = 0.85 × max(flood, drought, heat)
composite  = round( max(weighted, floor) )
```

Example: flood 85, drought 60, heat 55, crop maize.
`weighted = 0.35×85 + 0.40×60 + 0.25×55 = 67.5`, `floor = 0.85×85 = 72.25`, so `composite = 72`.

### 18.6 Step 5: Risk bands

Bands apply to the composite and to each sub-score.

| Score | Band | Code |
|---|---|---|
| 0 to 24 | Low | `LOW` |
| 25 to 49 | Moderate | `MODERATE` |
| 50 to 74 | High | `HIGH` |
| 75 to 100 | Extreme | `EXTREME` |

### 18.7 Step 6: Confidence

Confidence is a value from 0 to 1, reported with a label.

```
confidence = 0.30 × resolution_factor
           + 0.30 × source_agreement
           + 0.20 × record_completeness
           + 0.20 × flood_observation_coverage
```

| Component | Definition |
|---|---|
| `resolution_factor` | 1.0 when point flood data exists at 30 m and climate cells are fully inside Nigeria; reduced near coastlines, borders and in privacy mode |
| `source_agreement` | Correlation of seasonal rainfall between CHIRPS and ERA5-Land for the cell (clipped to 0 to 1) |
| `record_completeness` | Share of the 30-year record with valid data |
| `flood_observation_coverage` | `min(1, S1_COVERAGE / 6)` |

| Confidence | Label |
|---|---|
| ≥ 0.75 | `HIGH` |
| 0.50 to 0.74 | `MEDIUM` |
| < 0.50 | `LOW` (adds reason code `DATA_LOW_CONFIDENCE`) |

### 18.8 Step 7: Seasonal outlook (separate layer)

- Source: C3S multi-system seasonal forecast, latest issue before the request date.
- For the crop's coming growing window, return tercile probabilities for rainfall and temperature (below / near / above normal).
- Return an `outlook_signal`: `ELEVATED_DROUGHT`, `ELEVATED_FLOOD`, `ELEVATED_HEAT`, or `NEUTRAL`, triggered when the relevant tercile probability is ≥ 0.45.
- Return an indicative `season_adjusted_score` bounded to ±10 points from the baseline composite, **clearly labeled**.
- The baseline `composite_score` is never changed by the outlook. Policy rules can choose whether to use the adjusted score.

### 18.9 Step 8: Reason codes

For each sub-score, the top contributing indicators (weight × normalized value) are converted to reason codes from a fixed catalogue (Appendix C). Up to 3 per hazard, only for indicators with normalized value ≥ 60.

### 18.10 Versioning and reproducibility

| Field | Meaning | Changes when |
|---|---|---|
| `model_version` (e.g. `1.0`) | Methodology, weights, thresholds, crop calendars | Scoring logic or config changes |
| `data_version` (e.g. `2026.10`) | The set of indicator and percentile tables | Pipeline re-run with new data |

Every report stores both. A report can be regenerated exactly from `(cell_id, point flood values, crop, season, model_version, data_version)`. Old versions stay queryable for at least 7 years for audit.

### 18.11 Tenant policy rules

Recommendations are not part of the model. They come from rules each organization configures. Default rules:

| Condition | Recommendation code | Label |
|---|---|---|
| composite < 25 | `STANDARD_TERMS` | Standard terms |
| 25 ≤ composite < 50 | `STANDARD_TERMS_MONITOR` | Standard terms, monitor season |
| 50 ≤ composite < 75 | `REQUIRE_INSURANCE_OR_REDUCED_LTV` | Require index insurance or reduce loan ratio |
| composite ≥ 75 | `MANUAL_REVIEW` | Refer for manual review |
| confidence = LOW | `MANUAL_REVIEW` | Refer for manual review (low data confidence) |

Rules are stored as ordered JSON conditions per organization, versioned, and the rule version is saved with each report.

---

## 19. Online Serving Path

### 19.1 Request flow: `POST /api/v1/risk-report`

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Risk API
    participant R as Redis
    participant P as PostGIS
    participant S as S3 (COGs)

    C->>A: POST /api/v1/risk-report (Bearer key)
    A->>R: Validate key hash, rate limit, idempotency
    A->>A: Validate payload (Pydantic)
    A->>P: ST_Contains(Nigeria boundary) + state/LGA/zone lookup
    A->>A: lat/lng -> H3 res 7 cell_id
    A->>R: GET cell:{cell_id}:{crop}:{season}:{model}:{data}
    alt cache miss
        A->>P: SELECT cell scores + indicators
        A->>R: SET (TTL 30 days)
    end
    A->>S: Windowed read of HAND, INUND_FREQ, DIST_RIVER at exact point
    A->>A: Point flood score, composite, confidence, reasons
    A->>A: Apply tenant policy rules
    A->>P: INSERT risk_report, report_request (encrypted coords), usage_event
    A-->>C: 201 Created + report JSON
```

### 19.2 Performance design

| Technique | Effect |
|---|---|
| Precomputed cell scores | No time-series computation at request time |
| Redis cell cache | Most repeat lookups served without touching Postgres |
| COG windowed reads with GDAL caching (`GDAL_CACHEMAX`, `VSI_CACHE`) and HTTP range requests | 30 m point sample in tens of milliseconds |
| Persistent rasterio dataset handles per worker | Avoids reopening COGs on every request |
| PostGIS GiST indexes on boundaries | Fast point-in-polygon |
| Async I/O for DB and Redis | High concurrency per container |

### 19.3 Cache keys

| Key | Value | TTL |
|---|---|---|
| `apikey:{sha256}` | org_id, key_id, scopes, plan | 5 min |
| `rl:{key_id}:{minute}` | request counter | 2 min |
| `cell:{cell_id}:{crop}:{season}:{model_version}:{data_version}` | cell scores and indicators | 30 days |
| `idem:{org_id}:{idempotency_key}` | report_id | 24 h |
| `outlook:{cell_id}:{issue_month}` | seasonal terciles | 35 days |

No exact coordinates are ever used in a cache key.

---

## 20. API Specification

### 20.1 Conventions

| Item | Rule |
|---|---|
| Base URLs | `https://api.terratrix.io` (live), `https://sandbox.api.terratrix.io` (sandbox) |
| Versioning | URI prefix `/api/v1`. Breaking changes only in a new major version, with 6 months notice. |
| Auth | `Authorization: Bearer tt_live_xxx` or `tt_test_xxx` |
| Content type | `application/json` (batch upload also accepts `multipart/form-data`) |
| Timestamps | ISO 8601, UTC |
| IDs | Prefixed ULIDs, e.g. `rpt_01JB...`, `bat_01JB...` |
| Errors | RFC 9457 Problem Details (`application/problem+json`) |
| Idempotency | `Idempotency-Key` header on POST endpoints |
| Rate limit headers | `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`, and `Retry-After` on 429 |

### 20.2 Endpoints

| Method | Path | Description | Auth |
|---|---|---|---|
| POST | `/api/v1/risk-report` | Create a single-location risk report | API key or user JWT |
| GET | `/api/v1/risk-report/{report_id}` | Retrieve an existing report | API key or JWT |
| GET | `/api/v1/risk-report/{report_id}/pdf` | Get a signed URL for the report PDF | API key or JWT |
| GET | `/api/v1/risk-reports` | List reports (filters: date, crop, band, client_reference) | API key or JWT |
| POST | `/api/v1/batch-jobs` | Create a batch job (JSON body or CSV upload) | API key or JWT |
| GET | `/api/v1/batch-jobs/{job_id}` | Batch status and progress | API key or JWT |
| GET | `/api/v1/batch-jobs/{job_id}/results?format=csv\|json` | Download results | API key or JWT |
| GET | `/api/v1/crops` | Supported crops and their calendars by zone | API key or JWT |
| GET | `/api/v1/coverage` | Coverage area and current data/model versions | Public |
| GET | `/api/v1/usage?from=&to=` | Usage summary for the organization | API key or JWT |
| POST | `/api/v1/webhooks` | Register webhook endpoint | JWT (admin) |
| GET | `/api/v1/health` | Liveness and version | Public |

Dashboard-only endpoints (`/api/v1/auth/*`, `/api/v1/org/*`, `/api/v1/api-keys/*`, `/api/v1/policy-rules/*`, `/api/v1/audit-logs`) use user JWTs and role checks. They are documented in the internal OpenAPI spec.

### 20.3 `POST /api/v1/risk-report`

**Request**

```http
POST /api/v1/risk-report
Authorization: Bearer tt_live_8f3k...
Content-Type: application/json
Idempotency-Key: 6c1d8f0e-2a7b-4c1e-9f3a-11d2e0b5c9aa
```

```json
{
  "latitude": 9.0820,
  "longitude": 8.6753,
  "crop_type": "maize",
  "season_start": "2027-05-01",
  "historical_years": 30,
  "include_seasonal_outlook": true,
  "client_reference": "LN-2027-000418"
}
```

| Field | Type | Required | Rules |
|---|---|---|---|
| `latitude` | number | Yes | -90 to 90, max 6 decimal places, must fall within coverage |
| `longitude` | number | Yes | -180 to 180, max 6 decimal places |
| `crop_type` | string | Yes | One of `GET /api/v1/crops` |
| `season_start` | date | No | Defaults to next main-season planting date for the zone and crop |
| `historical_years` | integer | No | 10 to 30, default 30 |
| `include_seasonal_outlook` | boolean | No | Default `false` |
| `client_reference` | string | No | Max 64 chars. **Must not contain personal identifiers.** |
| `h3_cell` | string | No | Privacy mode. If present, `latitude`/`longitude` must be omitted. |

**Response: `201 Created`**

```json
{
  "status": "success",
  "data": {
    "report_id": "rpt_01JBF4Q8X2M7K3N9P5R6T8V0W1",
    "client_reference": "LN-2027-000418",
    "created_at": "2026-10-21T14:35:00Z",
    "location": {
      "latitude": 9.0820,
      "longitude": 8.6753,
      "h3_cell": "873e6a4c8ffffff",
      "state": "Niger",
      "lga": "Lavun",
      "agro_ecological_zone": "SOUTHERN_GUINEA_SAVANNA",
      "country": "NG"
    },
    "crop": {
      "type": "maize",
      "season_window": { "start": "2027-05-01", "end": "2027-09-15" },
      "sensitive_stage": { "name": "flowering", "start": "2027-06-25", "end": "2027-07-20" }
    },
    "risk_summary": {
      "composite_score": 72,
      "risk_level": "HIGH",
      "dominant_hazard": "flood",
      "confidence": { "score": 0.81, "level": "HIGH" }
    },
    "breakdown": {
      "flood_risk": {
        "score": 85,
        "level": "EXTREME",
        "resolution_m": 30,
        "evidence": {
          "elevation_m": 120,
          "height_above_drainage_m": 2.4,
          "distance_to_major_river_m": 1850,
          "historical_inundation_frequency": 0.43,
          "flood_seasons_observed": 7,
          "flood_seasons_inundated": 3
        },
        "reasons": [
          { "code": "FLD_HISTORICAL_INUNDATION", "text": "Flooded in 3 of 7 recent peak flood seasons observed by satellite radar." },
          { "code": "FLD_LOW_HAND", "text": "Only 2.4 m above the nearest drainage channel." }
        ]
      },
      "drought_risk": {
        "score": 60,
        "level": "HIGH",
        "resolution_km": 5.5,
        "evidence": {
          "seasonal_rainfall_mean_mm": 812,
          "drought_season_frequency": 0.20,
          "dry_spells_per_season": 2.1,
          "max_consecutive_dry_days_mean": 14,
          "onset_variability_days": 18,
          "rainfall_trend_mm_per_decade": -21.5,
          "rainfall_trend_significant": false
        },
        "reasons": [
          { "code": "DRT_DRY_SPELLS", "text": "Averages 2.1 dry spells of 7+ days during the maize season." }
        ]
      },
      "heat_stress": {
        "score": 55,
        "level": "HIGH",
        "resolution_km": 9,
        "evidence": {
          "threshold_c": 35,
          "sensitive_stage_heat_days_mean": 6.2,
          "heat_season_frequency": 0.37,
          "days_above_threshold_full_season_mean": 22,
          "heat_trend_days_per_decade": 1.8,
          "heat_trend_significant": true
        },
        "reasons": [
          { "code": "HT_SENSITIVE_STAGE_HEAT", "text": "About 6 days above 35°C during flowering in an average season." },
          { "code": "HT_RISING_TREND", "text": "Hot days during flowering have increased significantly over 30 years." }
        ]
      }
    },
    "seasonal_outlook": {
      "issued": "2026-10-01",
      "source": "C3S_MULTI_SYSTEM",
      "rainfall_terciles": { "below": 0.42, "near": 0.33, "above": 0.25 },
      "temperature_terciles": { "below": 0.15, "near": 0.30, "above": 0.55 },
      "signal": "ELEVATED_HEAT",
      "season_adjusted_score": 76,
      "note": "Indicative only. Baseline composite_score is unchanged."
    },
    "recommendation": {
      "code": "REQUIRE_INSURANCE_OR_REDUCED_LTV",
      "label": "Require index insurance or reduce loan ratio",
      "policy_version": "org_policy_v3",
      "disclaimer": "Decision support only. The lender remains responsible for the credit decision."
    },
    "metadata": {
      "model_version": "1.0",
      "data_version": "2026.10",
      "historical_years": 30,
      "data_sources": ["CHIRPS_V2", "ERA5_LAND", "COPERNICUS_DEM_GLO30", "SENTINEL1_GRD", "JRC_GSW", "C3S_SEASONAL"],
      "processing_ms": 184
    }
  }
}
```

### 20.4 Error format

```json
{
  "type": "https://docs.terratrix.io/errors/location-out-of-coverage",
  "title": "Location out of coverage",
  "status": 422,
  "detail": "The coordinate (6.4550, 2.6340) is outside the current coverage area (Nigeria).",
  "instance": "/api/v1/risk-report",
  "error_code": "location_out_of_coverage",
  "request_id": "req_01JBF4R0..."
}
```

| HTTP | `error_code` | When |
|---|---|---|
| 400 | `malformed_request` | Invalid JSON |
| 401 | `invalid_api_key` | Missing, revoked or unknown key |
| 403 | `insufficient_scope` | Key or role lacks permission |
| 404 | `not_found` | Report or job not found in this organization |
| 409 | `idempotency_conflict` | Same key reused with a different body |
| 422 | `validation_error` | Field-level errors (with `errors[]` array) |
| 422 | `location_out_of_coverage` | Outside Nigeria |
| 422 | `unsupported_crop` | Crop not supported |
| 422 | `pii_detected` | Personal identifier pattern found in `client_reference` or upload |
| 429 | `rate_limited` | Per-key rate limit exceeded |
| 429 | `quota_exceeded` | Monthly organization quota exceeded |
| 500 | `internal_error` | Unexpected error (with `request_id`) |
| 503 | `service_unavailable` | Maintenance or dependency outage |

### 20.5 Batch jobs

**Create (JSON)**

```json
POST /api/v1/batch-jobs
{
  "crop_type_default": "maize",
  "include_seasonal_outlook": false,
  "callback_url": "https://mfi.example.com/hooks/terratrix",
  "locations": [
    { "client_reference": "LN-001", "latitude": 7.7975, "longitude": 6.7400, "crop_type": "rice" },
    { "client_reference": "LN-002", "latitude": 12.0022, "longitude": 8.5920 }
  ]
}
```

**Response: `202 Accepted`**

```json
{ "status": "success", "data": { "job_id": "bat_01JBF5...", "state": "queued", "total_rows": 2 } }
```

**CSV template**

```csv
client_reference,latitude,longitude,crop_type,season_start
LN-001,7.7975,6.7400,rice,2027-06-01
LN-002,12.0022,8.5920,sorghum,
```

**Webhook payload**

```json
{
  "event": "batch_job.completed",
  "job_id": "bat_01JBF5...",
  "state": "completed_with_errors",
  "total_rows": 500,
  "succeeded": 497,
  "failed": 3,
  "results_url": "https://api.terratrix.io/api/v1/batch-jobs/bat_01JBF5.../results",
  "sent_at": "2026-10-21T14:40:12Z"
}
```

Headers: `TerraTrix-Signature: t=1761057612,v1=<hex HMAC-SHA256 of "t.body">`. Clients reject signatures older than 5 minutes.

### 20.6 Rate limits and quotas (defaults)

| Plan | Requests per minute per key | Reports per month | Batch size |
|---|---|---|---|
| Sandbox | 60 | Unlimited (no charge) | 100 |
| Pilot | 120 | 1,000 | 500 |
| Pay-per-report | 120 | Pay as you go | 500 |
| Portfolio Subscription | 300 | Per contract | 500 |
| Enterprise | Custom | Custom | Custom |

---

## 21. Data Model

### 21.1 Entity relationships

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ MEMBERSHIPS : has
    USERS ||--o{ MEMBERSHIPS : has
    ORGANIZATIONS ||--o{ API_KEYS : owns
    ORGANIZATIONS ||--o{ POLICY_RULE_SETS : configures
    ORGANIZATIONS ||--o{ RISK_REPORTS : creates
    RISK_REPORTS ||--|| REPORT_REQUESTS : "raw input (encrypted)"
    ORGANIZATIONS ||--o{ BATCH_JOBS : runs
    BATCH_JOBS ||--o{ BATCH_ITEMS : contains
    BATCH_ITEMS }o--o| RISK_REPORTS : produces
    ORGANIZATIONS ||--o{ USAGE_EVENTS : bills
    ORGANIZATIONS ||--o{ AUDIT_LOGS : records
    ORGANIZATIONS ||--o{ WEBHOOK_ENDPOINTS : registers
    GRID_CELLS ||--o{ CELL_SCORES : scored
    DATA_VERSIONS ||--o{ CELL_SCORES : groups
    MODEL_VERSIONS ||--o{ CELL_SCORES : groups
```

### 21.2 Core tables (PostgreSQL DDL, abbreviated)

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;

-- Tenancy and access ---------------------------------------------------

CREATE TABLE organizations (
    id              TEXT PRIMARY KEY,                -- org_...
    name            TEXT NOT NULL,
    type            TEXT NOT NULL CHECK (type IN ('mfb','commercial_bank','insurer','dfi','aggregator','other')),
    plan            TEXT NOT NULL DEFAULT 'pilot',
    monthly_quota   INTEGER,
    coord_retention_days INTEGER NOT NULL DEFAULT 90 CHECK (coord_retention_days BETWEEN 0 AND 730),
    dpa_signed_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id              TEXT PRIMARY KEY,                -- usr_...
    email           CITEXT UNIQUE NOT NULL,
    password_hash   TEXT,                            -- argon2id; NULL for OAuth-only
    email_verified_at TIMESTAMPTZ,
    mfa_secret_enc  BYTEA,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE memberships (
    org_id   TEXT REFERENCES organizations(id) ON DELETE CASCADE,
    user_id  TEXT REFERENCES users(id) ON DELETE CASCADE,
    role     TEXT NOT NULL CHECK (role IN ('owner','admin','risk_manager','credit_officer','developer','viewer')),
    PRIMARY KEY (org_id, user_id)
);

CREATE TABLE api_keys (
    id           TEXT PRIMARY KEY,                   -- key_...
    org_id       TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    label        TEXT NOT NULL,
    environment  TEXT NOT NULL CHECK (environment IN ('live','test')),
    prefix       TEXT NOT NULL,                      -- e.g. tt_live_8f3k
    key_hash     TEXT NOT NULL UNIQUE,               -- SHA-256 of full key
    scopes       TEXT[] NOT NULL DEFAULT '{reports:write,reports:read,batch:write}',
    last_used_at TIMESTAMPTZ,
    revoked_at   TIMESTAMPTZ,
    created_by   TEXT REFERENCES users(id),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE policy_rule_sets (
    id          TEXT PRIMARY KEY,                    -- pol_...
    org_id      TEXT NOT NULL REFERENCES organizations(id),
    version     INTEGER NOT NULL,
    rules       JSONB NOT NULL,                      -- ordered conditions
    is_active   BOOLEAN NOT NULL DEFAULT false,
    created_by  TEXT REFERENCES users(id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, version)
);

-- Reference and precomputed data ---------------------------------------

CREATE TABLE model_versions (
    version     TEXT PRIMARY KEY,                    -- '1.0'
    config      JSONB NOT NULL,                      -- weights, thresholds, calendars
    released_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    notes       TEXT
);

CREATE TABLE data_versions (
    version     TEXT PRIMARY KEY,                    -- '2026.10'
    lineage     JSONB NOT NULL,                      -- sources, checksums, dates
    qa_report   JSONB NOT NULL,
    published_at TIMESTAMPTZ
);

CREATE TABLE grid_cells (
    cell_id          TEXT PRIMARY KEY,               -- H3 res 7
    centroid         GEOGRAPHY(POINT, 4326) NOT NULL,
    boundary         GEOGRAPHY(POLYGON, 4326) NOT NULL,
    state            TEXT NOT NULL,
    lga              TEXT NOT NULL,
    aez              TEXT NOT NULL,
    cropland_fraction REAL NOT NULL
);
CREATE INDEX ON grid_cells USING GIST (boundary);

CREATE TABLE cell_scores (
    cell_id        TEXT REFERENCES grid_cells(cell_id),
    crop_type      TEXT NOT NULL,
    model_version  TEXT REFERENCES model_versions(version),
    data_version   TEXT REFERENCES data_versions(version),
    drought_score  SMALLINT NOT NULL,
    heat_score     SMALLINT NOT NULL,
    flood_cell_score SMALLINT NOT NULL,              -- cell-level fallback
    indicators     JSONB NOT NULL,                   -- raw + percentile values
    confidence_parts JSONB NOT NULL,
    PRIMARY KEY (cell_id, crop_type, model_version, data_version)
);

CREATE TABLE admin_boundaries (
    id       SERIAL PRIMARY KEY,
    level    TEXT NOT NULL CHECK (level IN ('country','state','lga')),
    name     TEXT NOT NULL,
    geom     GEOGRAPHY(MULTIPOLYGON, 4326) NOT NULL
);
CREATE INDEX ON admin_boundaries USING GIST (geom);

-- Reports --------------------------------------------------------------

CREATE TABLE risk_reports (
    id               TEXT PRIMARY KEY,               -- rpt_...
    org_id           TEXT NOT NULL REFERENCES organizations(id),
    created_by_key   TEXT REFERENCES api_keys(id),
    created_by_user  TEXT REFERENCES users(id),
    client_reference TEXT,
    cell_id          TEXT NOT NULL REFERENCES grid_cells(cell_id),
    state            TEXT NOT NULL,
    lga              TEXT NOT NULL,
    crop_type        TEXT NOT NULL,
    season_start     DATE NOT NULL,
    composite_score  SMALLINT NOT NULL,
    risk_level       TEXT NOT NULL,
    confidence       REAL NOT NULL,
    model_version    TEXT NOT NULL,
    data_version     TEXT NOT NULL,
    policy_version   TEXT NOT NULL,
    is_repeat_cell   BOOLEAN NOT NULL DEFAULT false,
    payload          JSONB NOT NULL,                 -- full immutable response, coords removed
    pdf_s3_key       TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ON risk_reports (org_id, created_at DESC);
CREATE INDEX ON risk_reports (org_id, cell_id, crop_type, season_start);

-- Exact coordinates live only here, encrypted, never indexed spatially
CREATE TABLE report_requests (
    report_id      TEXT PRIMARY KEY REFERENCES risk_reports(id) ON DELETE CASCADE,
    coords_enc     BYTEA,                            -- envelope-encrypted {lat,lng}
    dek_enc        BYTEA,                            -- KMS-wrapped data key
    purge_after    TIMESTAMPTZ NOT NULL
);
CREATE INDEX ON report_requests (purge_after);

-- Batch ----------------------------------------------------------------

CREATE TABLE batch_jobs (
    id            TEXT PRIMARY KEY,                  -- bat_...
    org_id        TEXT NOT NULL REFERENCES organizations(id),
    state         TEXT NOT NULL CHECK (state IN ('queued','processing','completed','completed_with_errors','failed')),
    total_rows    INTEGER NOT NULL,
    succeeded     INTEGER NOT NULL DEFAULT 0,
    failed        INTEGER NOT NULL DEFAULT 0,
    callback_url  TEXT,
    input_s3_key  TEXT NOT NULL,
    results_s3_key TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at  TIMESTAMPTZ
);

CREATE TABLE batch_items (
    job_id      TEXT REFERENCES batch_jobs(id) ON DELETE CASCADE,
    row_number  INTEGER NOT NULL,
    report_id   TEXT REFERENCES risk_reports(id),
    error_code  TEXT,
    error_detail TEXT,
    PRIMARY KEY (job_id, row_number)
);

-- Billing, audit, webhooks ----------------------------------------------

CREATE TABLE usage_events (
    id          BIGSERIAL PRIMARY KEY,
    org_id      TEXT NOT NULL REFERENCES organizations(id),
    report_id   TEXT REFERENCES risk_reports(id),
    event_type  TEXT NOT NULL CHECK (event_type IN ('report_standard','report_repeat_cell','report_sandbox')),
    unit_price_kobo INTEGER NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);  -- append-only: UPDATE/DELETE revoked from app role
CREATE INDEX ON usage_events (org_id, occurred_at);

CREATE TABLE audit_logs (
    id          BIGSERIAL PRIMARY KEY,
    org_id      TEXT REFERENCES organizations(id),
    actor_type  TEXT NOT NULL CHECK (actor_type IN ('user','api_key','system')),
    actor_id    TEXT,
    action      TEXT NOT NULL,                       -- e.g. api_key.revoked
    target      TEXT,
    metadata    JSONB,
    ip_address  INET,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE webhook_endpoints (
    id          TEXT PRIMARY KEY,
    org_id      TEXT NOT NULL REFERENCES organizations(id),
    url         TEXT NOT NULL,
    secret_enc  BYTEA NOT NULL,
    events      TEXT[] NOT NULL,
    disabled_at TIMESTAMPTZ
);
```

### 21.3 Tenant isolation

- Every tenant table carries `org_id`.
- PostgreSQL **Row-Level Security** is enabled on tenant tables, with policy `org_id = current_setting('app.org_id')`. The API sets `app.org_id` per transaction from the authenticated principal.
- Automated tests attempt cross-tenant reads on every endpoint and must fail.

---

## 22. Batch Processing

1. API validates the upload (size ≤ 5 MB, ≤ 500 rows, required columns, PII scan), stores it in S3, creates `batch_jobs`, enqueues one SQS message per job.
2. Worker loads rows, **groups by `(cell_id, crop, season)`**, and fetches each cell score once.
3. For each row, worker samples the 30 m flood layers at the exact point (vectorized with rasterio `sample()` over all points in one pass per COG).
4. Worker creates reports in chunks of 100 within a transaction, updates progress counters, writes usage events.
5. Results CSV and JSON written to S3. Job state set. Webhook enqueued.
6. Failure handling: row-level errors do not fail the job. Worker crash leaves message visible again after the SQS visibility timeout; processing is idempotent on `(job_id, row_number)`. After 3 failed attempts the message goes to a dead-letter queue and the job is marked `failed`.

Target: 500 rows in under 2 minutes on a single worker (typical 15 to 40 seconds because rows share cells).

---

## 23. PDF Report Generation

- Generated asynchronously after report creation (or on first request to `/pdf`), by a worker using **WeasyPrint** and a Jinja2 HTML template.
- Contents:
  - Header: TerraTrix logo (and partner logo when co-branding is enabled), report ID, date, `client_reference`.
  - Location: state, LGA, zone, small static map (pre-rendered tile snapshot), **coordinates shown to 3 decimals only** (about 110 m).
  - Composite score gauge, band, dominant hazard, confidence.
  - Sub-score table with reason texts.
  - Evidence charts: 30-season rainfall bars with drought seasons highlighted, heat days per season.
  - Seasonal outlook box (if requested), labeled indicative.
  - Recommendation and policy version.
  - Limitations statement (section 10) and decision-support disclaimer.
  - Footer: `model_version`, `data_version`, QR code linking to the online report (requires login).
- Stored in S3 (SSE-KMS), served via 15-minute pre-signed URLs.
- Font: Inter or Source Sans for the PDF body; the PDF is not a legal document.

---

## 24. Backtesting and Validation Framework

### 24.1 Input template (anonymized)

```csv
loan_ref_hash,latitude,longitude,crop_type,disbursement_date,tenor_days,amount_band,outcome,days_past_due_max
a91f...,7.7975,6.7400,rice,2022-06-14,180,100k-250k,written_off,240
b22c...,12.0022,8.5920,sorghum,2023-07-02,180,50k-100k,repaid,0
```

- `loan_ref_hash`: salted hash produced by the MFI. TerraTrix never sees raw loan IDs.
- `amount_band`: banded, not exact, to reduce re-identification risk.
- Upload is rejected if it contains name, phone, BVN or NIN-like columns or values.

### 24.2 Point-in-time scoring

For each loan, TerraTrix rebuilds the score **using only climate data before the disbursement date**. This means:

- Percentile tables are recomputed for a 30-year window ending the season before disbursement.
- Sentinel-1 flood history only includes seasons before disbursement.
- This is done by the pipeline in "as-of" mode and is covered by a unit test that fails if any input timestamp is later than the as-of date.

Without this, a 2022 loan would be scored with knowledge of the 2022 flood, which would make the results look far better than reality.

### 24.3 Outcome definition

| Outcome | Definition |
|---|---|
| Default (primary) | Max days past due ≥ 90, or written off |
| Early stress (secondary) | Max days past due ≥ 30 |

### 24.4 Metrics and analysis

| Analysis | Method |
|---|---|
| Discrimination | ROC AUC and Gini with bootstrap 95% confidence intervals |
| Separation | Kolmogorov-Smirnov statistic |
| Quartile ratio | Default rate Q4 ÷ Q1 of composite score |
| Incremental value | Logistic regression: baseline (MFI's own variables if shared, otherwise amount band, tenor, crop, year) vs baseline + TerraTrix score. Compare AUC and likelihood ratio test. |
| Hazard-season lift | For loans whose season had a realized hazard (e.g. observed flood in 2022), compare default rates by flood sub-score band |
| Calibration | Default rate per band, plotted against band order (should rise monotonically) |
| Fairness and concentration | Check that score effect holds within states, not only between them (state fixed effects) |

### 24.5 Recalibration (v1.1)

- Fit logistic regression of default on the normalized indicators (or sub-scores) with regularization, using pooled pilot data with MFI fixed effects.
- Convert fitted coefficients into updated weights, constrained to be non-negative and to sum to 1 within each hazard.
- Accept new weights only if out-of-sample AUC (grouped cross-validation by MFI and year) improves.
- Release as a new `model_version`. Existing reports keep their original version.

### 24.6 Minimum sample guidance

- Aim for at least **1,000 loans and 100 defaults** pooled before drawing conclusions on AUC.
- Report confidence intervals with every result, and state clearly when the sample is too small.

---

## 25. Security

| Area | Requirement |
|---|---|
| Transport | TLS 1.2 minimum, TLS 1.3 preferred, HSTS on all domains |
| Edge | AWS WAF on the ALB with managed rule sets, IP rate limiting, and geo-allowlisting optional per enterprise client |
| API keys | Format `tt_{env}_{32 random bytes base62}`. Only SHA-256 hash stored. Shown once. Revocation takes effect within 5 minutes (cache TTL). |
| Passwords | Argon2id, minimum 10 characters, breached-password check (k-anonymity API) |
| Sessions | Access JWT 15 min (RS256, keys in AWS Secrets Manager, rotated quarterly). Refresh tokens rotated on every use, with reuse detection. |
| MFA | TOTP, enforceable per organization |
| Authorization | Role-based checks at route level plus Postgres RLS |
| Secrets | AWS Secrets Manager. No secrets in environment files or images. |
| Encryption at rest | RDS, S3, ElastiCache and EBS encrypted with KMS. Exact coordinates additionally envelope-encrypted at field level. |
| Input safety | Pydantic validation, size limits, CSV formula-injection escaping on exports (`=`, `+`, `-`, `@` prefixes) |
| Dependencies | Dependabot, `pip-audit`, `npm audit`, container scanning (ECR) |
| Audit | All admin actions and key events logged to `audit_logs`, retained 2 years |
| Testing | OWASP ASVS Level 2 as the target. External penetration test before paid launch. |
| Incident response | Documented runbook. NDPA breach notification to NDPC within 72 hours of awareness where required. |

---

## 26. Privacy Engineering

This section implements CR-1 to CR-10.

### 26.1 Principles

1. **Store cells, not points.** Everything indexed, cached, aggregated or analysed uses the H3 cell ID.
2. **Exact coordinates are transient.** They are used for the flood point sample, then stored only in `report_requests`, encrypted, until `purge_after`.
3. **No identifiers.** TerraTrix never receives names, phone numbers, BVNs or NINs.
4. **Minimal display.** PDFs and dashboard lists show coordinates to 3 decimals. Full precision is only visible to users with `risk_manager` or higher, on the report detail page, until purge.

### 26.2 Mechanics

| Mechanism | Implementation |
|---|---|
| Field encryption | Per-record data key from AWS KMS (`GenerateDataKey`), AES-256-GCM on `{lat,lng}`, wrapped key stored alongside |
| Purge | Daily job deletes `report_requests` rows past `purge_after`. Logged in `audit_logs`. |
| Report payload | `risk_reports.payload` stores the response with `location.latitude/longitude` removed and replaced with cell ID |
| Logs | Request logging middleware redacts `latitude`, `longitude` and `client_reference`. Sentry `before_send` scrubber does the same. |
| PII detection | Regex and heuristic checks on `client_reference` and upload columns (11-digit numbers, Nigerian phone patterns, email patterns, column names like `name`, `phone`, `bvn`, `nin`) |
| Privacy mode | Client sends `h3_cell` only. Flood uses cell-level values and confidence is reduced. |
| Data subject requests | Controller submits `client_reference` list. TerraTrix deletes matching reports and requests within 30 days and returns a deletion certificate. |
| Analytics | Internal analytics use aggregated cell-level data only |

---

## 27. Non-Functional Requirements and SLOs

| Category | Requirement | Target |
|---|---|---|
| Latency | Single report, server time | p50 < 200 ms, p95 < 500 ms, p99 < 1.5 s |
| Latency | Dashboard map click to rendered report | < 1 s on 4G |
| Throughput | Sustained single-report rate | 50 req/s with 2 API tasks; scale out linearly |
| Batch | 500 rows end to end | < 2 min |
| Availability | Monthly, live API | ≥ 99.5% (about 3.6 h downtime per month allowed) |
| Durability | Reports and usage ledger | RDS Multi-AZ, automated backups 35 days, PITR |
| RPO / RTO | Database | RPO ≤ 5 min, RTO ≤ 4 h |
| Scalability | API | ECS service auto scaling on CPU 60% and p95 latency |
| Data freshness | Climate indicators | Updated at least twice a year before main planting seasons |
| Reproducibility | Any report | Exactly reproducible from stored versions for 7 years |
| Accessibility | Dashboard | WCAG 2.1 AA for core flows |
| Browser support | Dashboard | Last 2 versions of Chrome, Edge, Firefox, Safari; usable on low-end Android Chrome |
| Localization | Reason texts | English in MVP. Structure ready for Hausa, Yoruba, Igbo, French. |

---

## 28. Observability

| Signal | Tooling | Key items |
|---|---|---|
| Traces | OpenTelemetry → AWS X-Ray (or Grafana Tempo) | Span per stage: auth, validation, boundary lookup, cache, COG read, persistence |
| Metrics | CloudWatch (EMF) | Request rate, latency percentiles, error rate by `error_code`, cache hit ratio, COG read time, queue depth, batch duration |
| Logs | Structured JSON to CloudWatch Logs | `request_id`, `org_id`, `key_id`, route, status, duration. Coordinates redacted. |
| Errors | Sentry (API, workers, dashboard) | PII scrubbing enabled |
| Uptime | External synthetic check every minute on `/api/v1/health` and a sandbox report | Status page for clients |
| Alerts | CloudWatch alarms → Slack / email / on-call | p95 > 1 s for 10 min, 5xx > 1% for 5 min, DLQ messages > 0, pipeline QA failure, RDS CPU > 80% |
| Model monitoring | Weekly job | Score distribution drift by state and crop, share of LOW confidence reports |

---

## 29. Infrastructure and Deployment

### 29.1 AWS layout

| Resource | Configuration (MVP) |
|---|---|
| Region | Primary **af-south-1** (Cape Town) for latency to Lagos. Cross-border transfer basis documented under NDPA. Revisit if a client requires in-country hosting. |
| Network | VPC with public subnets (ALB only) and private subnets (ECS, RDS, ElastiCache). NAT gateway for outbound data downloads. |
| Edge | Route 53, ACM certificates, ALB + WAF for API, CloudFront for dashboard static assets and map tiles |
| Compute | ECS Fargate: `risk-api` (2 tasks min, 1 vCPU / 2 GB), `workers` (1 to 4 tasks), `dashboard` (2 tasks). Pipeline jobs as ECS tasks (4 vCPU / 16 to 30 GB) triggered by EventBridge Scheduler. |
| Database | RDS PostgreSQL 16 + PostGIS, Multi-AZ, db.t4g.large to start, gp3 storage |
| Cache | ElastiCache Redis, 2-node replication group |
| Queue | SQS standard queues + dead-letter queues |
| Storage | S3 buckets: `raw`, `processed` (Zarr, COGs), `reports` (PDFs), `uploads`. SSE-KMS, versioning, lifecycle rules. |
| Secrets | Secrets Manager, KMS customer-managed keys |
| Registry | ECR with image scanning |

> **Why not Lambda for the API:** GDAL, rasterio and the geospatial stack create large packages with slow cold starts, and persistent COG handles and connection pools work better in long-running containers.

### 29.2 Environments

| Environment | Purpose | Data |
|---|---|---|
| `local` | Docker Compose (Postgres+PostGIS, Redis, LocalStack S3/SQS) | Small Nigeria subset |
| `staging` | Pre-production, mirrors production | Full data, synthetic tenants |
| `sandbox` | Public test environment for clients | Full data, test keys, no billing |
| `production` | Live | Live |

### 29.3 CI/CD (GitHub Actions)

1. On pull request: lint (ruff, mypy, eslint, tsc), unit tests, contract tests against OpenAPI, Terraform plan, container build and scan.
2. On merge to `main`: deploy to staging, run integration and smoke tests, run reference-location regression suite.
3. On release tag: manual approval, blue/green deploy to production via ECS and CodeDeploy, automatic rollback on alarm.
4. Database migrations: Alembic, backward-compatible (expand, then contract) so blue/green works.

---

## 30. Testing Strategy

| Level | Scope | Tools |
|---|---|---|
| Unit | Indicator functions (SPI, CDD, dry spells, onset), scoring math, band mapping, confidence, policy rules, PII detection | pytest, hypothesis (property-based tests on scoring bounds) |
| Pipeline | Each stage on a small fixture region with known answers | pytest + small Zarr/COG fixtures |
| Point-in-time | Proves no data after as-of date is used | pytest |
| API contract | Responses match the OpenAPI schema | schemathesis |
| Integration | API + Postgres + Redis + LocalStack | pytest + Docker Compose |
| Tenant isolation | Cross-organization access attempts on every route | pytest |
| Regression (model) | 50 reference locations must stay within expected bands across releases | pytest, run in CI |
| Load | 50 req/s single reports, 10 concurrent batches | k6 or Locust |
| Frontend | Components and key flows (login, map click, batch upload, key creation) | Vitest, Playwright |
| Security | Dependency audit, container scan, DAST on staging, external pen test before paid launch | pip-audit, npm audit, OWASP ZAP |

---

## 31. Repository Structure

```text
terratrix/
├── apps/
│   ├── api/                      # FastAPI service
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── core/             # config, security, logging, db, redis
│   │   │   ├── auth/             # JWT, API keys, RBAC
│   │   │   ├── routers/          # risk_report, batch, usage, orgs, keys, policy, webhooks
│   │   │   ├── services/         # scoring_service, flood_sampler, policy_engine, metering
│   │   │   ├── models/           # SQLAlchemy models
│   │   │   ├── schemas/          # Pydantic request/response models
│   │   │   └── privacy/          # encryption, PII detection, redaction
│   │   ├── migrations/           # Alembic
│   │   └── tests/
│   ├── workers/                  # batch, pdf, webhooks, purge
│   └── dashboard/                # Next.js app
├── pipeline/
│   ├── ingest/                   # chirps.py, era5_land.py, dem.py, sentinel1.py, gsw.py, worldcover.py, c3s.py
│   ├── indicators/               # drought.py, heat.py, flood_terrain.py, onset.py
│   ├── scoring/
│   │   ├── config/v1.0.yaml      # weights, thresholds, crop calendars
│   │   ├── normalize.py
│   │   └── score_cells.py
│   ├── qa/                       # checks.py, reference_locations.csv
│   └── publish.py
├── backtest/                     # point-in-time runner, metrics, report templates
├── sdks/
│   ├── python/
│   └── typescript/
├── infra/terraform/              # vpc, ecs, rds, redis, s3, sqs, waf, cloudfront
├── docs/
│   ├── api/                      # OpenAPI, guides
│   ├── methodology.md
│   ├── data-licences.md
│   └── runbooks/
└── docker-compose.yml
```

---

## 32. Engineering Milestones

| Week | Deliverable |
|---|---|
| 1 | Repo, CI, Terraform base, local Docker Compose. CHIRPS and ERA5-Land ingest for Nigeria. H3 cell index with boundaries and zones. |
| 2 | Drought and heat indicators. Crop calendars v0. Scoring config v1.0 draft. **Methodology review (M0).** |
| 3 | Normalization, sub-scores, composite, bands, confidence. Cell scores written to PostGIS. QA checks. |
| 4 | Copernicus DEM, HAND, distance to river, JRC surface water. COGs in S3. |
| 5 | Sentinel-1 flood extents for past peak seasons. Point flood sampler. Single-report API end to end in staging **(M1)**. |
| 6 | Auth, organizations, roles, API keys, rate limits, usage ledger, RLS. Privacy encryption and purge. |
| 7 | Dashboard: login, map, report detail, PDF, keys, usage. Sandbox and API docs **(M2)**. |
| 8 | Batch jobs, webhooks, policy rules UI, seasonal outlook (beta), audit log. |
| 9 | Load test, security review, DPIA, DPAs. First 2 pilots live **(M3)**. |
| 10 to 12 | Backtest runner (point-in-time), first backtest report **(M4)**. Portfolio view. SDKs. |

---

## 33. Appendices

### Appendix A: Glossary

| Term | Meaning |
|---|---|
| AEZ | Agro-ecological zone |
| AUC | Area under the ROC curve; 0.5 = no skill, 1.0 = perfect separation |
| CDD | Consecutive dry days |
| CHIRPS | Climate Hazards Group InfraRed Precipitation with Station data |
| COG | Cloud-Optimized GeoTIFF, a raster format readable in small windows over HTTP |
| DPA | Data Processing Agreement |
| DPIA | Data Protection Impact Assessment |
| DPD | Days past due |
| ERA5-Land | ECMWF land reanalysis dataset |
| H3 | Hexagonal hierarchical grid system; resolution 7 ≈ 5.2 km² per cell |
| HAND | Height Above Nearest Drainage, a terrain-based flood exposure measure |
| NDPA | Nigeria Data Protection Act 2023 |
| NDPC | Nigeria Data Protection Commission |
| SAR | Synthetic Aperture Radar; sees the ground through cloud, useful for rainy-season floods |
| SPI | Standardized Precipitation Index |

### Appendix B: Default Crop Calendars and Thresholds (v1.0)

> These defaults are based on general Nigerian agronomic calendars (for example, FAO GIEWS crop calendars) and **must be validated by an agronomist and the pilot MFIs' field teams** at milestone M0. Dates are typical windows; the engine uses the zone's computed rainfall onset where available.

**Agro-ecological zones used**

| Code | Zone | Example states |
|---|---|---|
| `HUMID_FOREST` | Humid forest / rainforest | Bayelsa, Rivers, Cross River, Ondo |
| `DERIVED_SAVANNA` | Derived savanna | Oyo, Enugu, Kogi (south), Ekiti |
| `SOUTHERN_GUINEA_SAVANNA` | Southern Guinea savanna | Niger, Kwara, Benue, Nasarawa, FCT |
| `NORTHERN_GUINEA_SAVANNA` | Northern Guinea savanna | Kaduna, Plateau (parts), Bauchi (south) |
| `SUDAN_SAVANNA` | Sudan savanna | Kano, Katsina, Sokoto, Zamfara, Jigawa |
| `SAHEL` | Sahel | Northern Borno, northern Yobe |

**Crop windows and sensitive stages (main rainfed season)**

| Crop | South (forest / derived savanna) | Middle belt (Southern Guinea) | North (Northern Guinea / Sudan / Sahel) | Sensitive stage | Heat threshold (Tmax) |
|---|---|---|---|---|---|
| Maize | Mar to Jul | Apr/May to Sep | Jun to Sep/Oct | Flowering (about 55 to 75 days after planting) | 35°C |
| Rice (rainfed) | Apr to Aug | Jun to Oct | Jun/Jul to Oct/Nov | Flowering | 35°C |
| Sorghum | Not primary | May/Jun to Oct | Jun to Oct/Nov | Flowering | 38°C |
| Cassava | Mar to following year | Apr to following year | Limited | Establishment (first 3 months) | 40°C |
| Yam | Feb/Mar to Aug/Oct | Mar/Apr to Oct | Limited | Tuber initiation (about 3 to 5 months after planting) | 38°C |
| Cowpea | Aug to Oct (second season) | Jul to Oct | Jul/Aug to Oct | Flowering and pod fill | 35°C |

**Rainy-season onset definition:** first day after 1 March (south) or 1 May (north) on which cumulative rainfall over 3 days is ≥ 20 mm, with no dry spell ≥ 10 days in the next 30 days.

### Appendix C: Reason Code Catalogue (v1.0)

| Code | Hazard | Triggered when | Example text |
|---|---|---|---|
| `FLD_HISTORICAL_INUNDATION` | Flood | `INUND_FREQ` percentile ≥ 60 | Flooded in {n} of {m} recent peak flood seasons observed by satellite radar. |
| `FLD_LOW_HAND` | Flood | `HAND` (inverted) percentile ≥ 60 | Only {x} m above the nearest drainage channel. |
| `FLD_NEAR_MAJOR_RIVER` | Flood | `DIST_RIVER` (inverted) percentile ≥ 60 | About {d} km from a major river. |
| `FLD_SEASONAL_WATER_NEARBY` | Flood | `GSW_OCC_500M` percentile ≥ 60 | Seasonal surface water is common within 500 m. |
| `FLD_EXTREME_RAINFALL` | Flood | `RX5DAY` percentile ≥ 60 | Heavy multi-day rainfall events are frequent here. |
| `DRT_FREQUENT_DROUGHT` | Drought | `DRT_FREQ` percentile ≥ 60 | {p}% of the last 30 seasons were drought seasons for this crop. |
| `DRT_DRY_SPELLS` | Drought | `DRY_SPELLS` percentile ≥ 60 | Averages {n} dry spells of 7+ days during the {crop} season. |
| `DRT_LONG_DRY_RUNS` | Drought | `CDD_MAX` percentile ≥ 60 | The longest dry run averages {n} days in the season. |
| `DRT_ONSET_VARIABLE` | Drought | `ONSET_SD` percentile ≥ 60 | Start of rains varies by about {n} days from year to year. |
| `DRT_LOW_SEASONAL_RAIN` | Drought | `RAIN_SEASON` (inverted) percentile ≥ 60 | Season rainfall averages {mm} mm, lower than most farmland. |
| `DRT_DECLINING_TREND` | Drought | Significant negative `RAIN_TREND` | Season rainfall has declined significantly over 30 years. |
| `HT_SENSITIVE_STAGE_HEAT` | Heat | `HEAT_DAYS` percentile ≥ 60 | About {n} days above {t}°C during {stage} in an average season. |
| `HT_FREQUENT_HOT_SEASONS` | Heat | `HEAT_FREQ` percentile ≥ 60 | {p}% of seasons had damaging heat during {stage}. |
| `HT_RISING_TREND` | Heat | Significant positive `HEAT_TREND` | Hot days during {stage} have increased significantly over 30 years. |
| `DATA_LOW_CONFIDENCE` | Any | Confidence < 0.50 | Data quality for this location is limited. Use this score with caution. |
| `DATA_PRIVACY_MODE` | Any | `h3_cell` input | Flood assessed at area level because exact location was not provided. |
| `DATA_BORDER_CELL` | Any | Cell crosses national border or coastline | Part of this area lies outside the main data coverage. |

### Appendix D: Default Reference Locations for QA (sample)

| Purpose | Area | Expected |
|---|---|---|
| Known flood plain | Lokoja confluence area, Kogi | Flood `HIGH` or `EXTREME` |
| Known flood plain | Makurdi riverside, Benue | Flood `HIGH` or `EXTREME` |
| Known dry zone | Northern Sokoto | Drought `HIGH` or `EXTREME` |
| Known heat zone | Maiduguri environs, Borno | Heat `HIGH` or `EXTREME` |
| Upland, lower flood | Jos Plateau | Flood `LOW` |
| Humid, lower drought | Ondo cocoa belt | Drought `LOW` or `MODERATE` |

The full list of 50 points with coordinates lives in `pipeline/qa/reference_locations.csv`.

---

*End of document.*



