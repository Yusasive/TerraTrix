# TerraTrix infrastructure (Terraform)

The serving stack of ARCHITECTURE §19, one environment per directory under `envs/`.
Only **staging** exists so far (`tt-staging` account, af-south-1). Production reuses the
same modules with bigger numbers.

```
modules/network   VPC, three subnet tiers, NAT, VPC endpoints, security groups
modules/data      KMS keys, RDS PostgreSQL 16, Redis, S3 (flood stack), SQS queues, secrets
modules/app       ECR, ECS Fargate services (risk-api, dashboard), one-off migrate task, ALB, WAF, SES, IAM
modules/github_deploy   GitHub OIDC role that can push the images and update this stack, nothing else
envs/staging      composes them with staging sizes
```

## Status

Written and checked with `terraform fmt` and `terraform validate`. **Never planned or applied**:
no AWS resource has been created from this code. The container images, by contrast, are built and run
locally and in CI, with the deployed-environment guards switched on.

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
   the `database_url_secret_arn` secret, the schema owner's URL into `migrator_database_url_secret_arn` (used only
   by the migrate task) and a generated RS256 private key (PEM) into `jwt_secret_arn`. ECS cannot start the
   API until the first and last have a value.
7. Upload the flood stack: `aws s3 cp data/derived/cog/flood_stack_30m.tif s3://<cog_bucket>/`.
8. Set the GitHub repository variables `AWS_ROLE_ARN` (the `github_deploy_role_arn` output),
   `APP_SUBNET_IDS` (comma-separated `app_subnet_ids`), `APP_SECURITY_GROUP_ID` and `STAGING_API_URL`, and
   optionally the secret `STAGING_SMOKE_API_KEY` (a `tt_test_` key). The first push to `main` after that
   builds the images, runs the migrations as a one-off task, updates the services and smoke-tests staging
   (`.github/workflows/deploy-staging.yml`). The services need an image to start, so the very first
   deploy runs with the services at the initial `latest` placeholder tag failing until that run completes.
9. Point the three hostnames at `alb_dns_name`.
10. Verify the mail domain: create the three DKIM CNAME records from `ses_dkim_tokens`, wait for SES to show
    the identity as verified, and request SES production access (new accounts start in the sandbox).

## What this does not do yet

- **A real run of the deploy workflow.** Images, the boot smoke test and the Terraform are checked locally;
  the workflow's AWS steps (OIDC login, ECR push, task registration, `run-task`) have never run.
- **Coordinate key policy.** The API wraps each report's data key with KMS (`TT_COORDS_KMS_KEY_ID`), and
  refuses to start in a deployed environment without it. Only the API task role may use the key; review
  the key policy before production so no human role can decrypt.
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
