# TerraTrix infrastructure (Terraform)

The serving stack of ARCHITECTURE §19, one environment per directory under `envs/`.
Only **staging** exists so far (`tt-staging` account, af-south-1). Production reuses the
same modules with bigger numbers.

```
modules/network   VPC, three subnet tiers, NAT, VPC endpoints, security groups
modules/data      KMS keys, RDS PostgreSQL 16, Redis, S3 (flood stack), SQS queues, secrets
modules/app       ECR, ECS Fargate services (risk-api, dashboard), ALB, WAF, IAM
envs/staging      composes the three with staging sizes
```

## Status

Written and checked with `terraform fmt` and `terraform validate`. **Never planned or applied**:
no AWS resource has been created from this code.

## First deploy, in order

1. In the `tt-staging` account create the Terraform state bucket, then enable the `backend "s3"`
   block in `envs/staging/versions.tf`.
2. Request an ACM certificate in af-south-1 for `api.`, `sandbox.api.` and `app.` of the domain.
3. `cp terraform.tfvars.example terraform.tfvars`, fill in the account id (a guard against applying
   to the wrong account), the certificate ARN and the domain.
4. `terraform init && terraform plan` and read the plan. Then `terraform apply`.
5. **Database roles.** The migrations expect `tt_app`, `tt_publisher`, `tt_backtest` and a migrator
   role to exist (`infra/local/postgres-init.sql` shows them). Connect once as `tt_admin` (password in
   the `db_master_secret_arn` secret, reachable from inside the VPC only), create the roles with
   strong random passwords, run the Alembic migrations as the migrator.
6. **Secrets.** Put the `postgresql+asyncpg://tt_app:...@<db_endpoint>:5432/terratrix?ssl=require` URL into
   the `database_url_secret_arn` secret and a generated RS256 private key (PEM) into `jwt_secret_arn`.
   ECS cannot start the API until both have a value.
7. Upload the flood stack: `aws s3 cp data/derived/cog/flood_stack_30m.tif s3://<cog_bucket>/`.
8. Build and push the images to the two ECR repositories (CI does this once M1-E2 lands), then set
   `api_image_tag` and `dashboard_image_tag` and apply again.
9. Point the three hostnames at `alb_dns_name`.

## What this does not do yet

- **Dockerfiles and CI/CD.** None exist; the task definitions reference ECR images that must be built (M1-E2).
- **KMS for coordinates.** The key is created and the task role may use it, but the API still wraps
  data keys with a local master key (M1-C5). Until a KMS key provider is written, set `TT_COORDS_MASTER_KEY`
  from a secret; the default all-zero key must never reach a deployed environment.
- **Workers and schedules.** Queues exist, but no worker service and no EventBridge schedule for the
  daily coordinate purge (`python -m app.maintenance purge`).
- **Redis AUTH.** Redis is encrypted in transit and reachable only from app tasks; add an auth token
  or RBAC before production.
- **Observability.** Log groups only: no alarms, dashboards, X-Ray or Sentry DSN (M1-E3).
- **Pipeline account** (eu-west-1) and the **production** environment.

## Cost note

Staging runs a NAT gateway, an ALB and a database around the clock. Expect roughly
USD 200 to 350 a month (ARCHITECTURE §19.3); set `desired_count` to 0 and stop the database when idle.
The WAF per-IP limit (2,000 requests per 5 minutes) is deliberately coarse and sits above the API's
own per-key limits; many clients behind one NAT address would share it.
