# ADR 018: Deploy on Render, not AWS

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-22 |
| Decided by | Product owner |
| Supersedes | ADR 009 (pipeline in eu-west-1) and ADR 014 (serving in af-south-1) for the serving stack; ARCHITECTURE §17.3 and §19 |

## Context

ARCHITECTURE §19 described an AWS stack (ECS, RDS, ElastiCache, SQS, S3, KMS, SES, WAF) across five
accounts. The product owner decided to run on Render only. The pipeline still runs on a laptop or any
machine with the data; only the serving stack moves.

## Decision

Run on Render with `render.yaml` as the single description of the stack: managed PostgreSQL 16 with
PostGIS, a Key Value (Redis) instance, two Docker web services (API and dashboard) and a daily cron
job for the coordinate purge. Region: Frankfurt, the nearest Render offers to Nigeria.

AWS-specific pieces are replaced:

| Was | Now |
|---|---|
| KMS wraps each report's data key | A versioned key ring in a secret environment variable (`TT_COORDS_KEYS`); the wrapped key names the key that wrapped it, so keys rotate |
| SES for mail | Any SMTP relay (`TT_SMTP_*`) |
| S3 for the 5 GB flood stack | A Render persistent disk on the API service, mounted at `/data`; without the file, flood falls back to the cell average |
| `tt_app`, `tt_publisher` created by infrastructure | `python -m app.bootstrap` creates them before each migration, from generated passwords |
| ALB + WAF | Render's edge; API per-key rate limits are unchanged |
| SQS and workers | Not needed until batch, PDF and webhooks (M2, M3) |
| ECS deploy workflow | Render auto-deploys a commit once its CI checks pass |

## Consequences

- **Data location.** Render has no African region, so personal data is processed in Germany. ADR 014
  chose af-south-1 pending the cross-border question (PRD Q-T6); Frankfurt needs the same documented
  transfer basis that the eu-west-1 disaster-recovery copy already needed.
- **Coordinate keys are weaker than KMS.** The key ring is readable by anyone who can read the API's
  environment on Render, and there is no per-use audit trail. Exact coordinates are encrypted per report,
  bound to their report and organization, and purged after the retention period, but this is a lower
  bar than ARCHITECTURE §18.3 described. Revisit with a managed key service if a pilot's DPA requires one.
- **The API runs as one instance** while it has a disk (Render disks attach to a single instance), and
  a redeploy has a short gap. Acceptable for staging and the pilot; to scale out, move the flood stack to
  an object store and drop the disk.
- **Database size.** Every crop and planting bucket adds a full set of `cell_scores` rows (about 200,000
  rows, measured at 270 MB each; about 5 GB for all 19 combinations). The 20 GB disk covers them.
- No cross-region backups beyond what Render's managed Postgres provides (point-in-time recovery on
  paid plans). Check the plan's retention against the 35 days in ARCHITECTURE §20.
