# Deploying TerraTrix on Render

`render.yaml` describes everything. This guide is the order to do things in.

| Resource | What | Notes |
|---|---|---|
| `tt-db` | PostgreSQL 16 + PostGIS, Frankfurt | 20 GB disk to start; see "Database size" |
| `tt-redis` | Key Value (Redis) | rate limits, quotas, idempotency locks |
| `tt-api` | Docker web service, one instance, 10 GB disk at `/data` | migrates itself before each deploy |
| `tt-dashboard` | Docker web service | |
| `tt-purge` | Cron job, 00:00 UTC (01:00 in Nigeria) | deletes expired exact coordinates |

Paid plans are required (a disk needs one, and so does the database). Nothing here sleeps. For a free
demo stack with fewer features, see [Free plan](#free-plan-demo-or-trial).

## 1. Before you start

- Push the repository to GitHub (`git push`); Render builds from it.
- Choose an SMTP provider for sign-up and password-reset mail (Resend, Postmark, Brevo, SendGrid...)
  and verify your sending domain with them. Note the SMTP host, user and password.
- Generate the secrets: `uv run python scripts/render_secrets.py`. It prints a signing key and a
  coordinate key ring. **Store the output in a password manager.** Losing `TT_COORDS_KEYS` makes the
  stored exact coordinates unreadable (reports and scores are unaffected).

## 2. Create the stack

Render dashboard, **New, Blueprint**, pick the repository. Render reads `render.yaml` and asks for the
variables marked `sync: false`:

| Variable | Value |
|---|---|
| `TT_JWT_PRIVATE_KEY` | the one-line value from the script (about 1,600 characters starting `MII`; a multi-line PEM block also works) |
| `TT_COORDS_KEYS` | the `v1:...` line from the script |
| `TT_EMAIL_FROM`, `TT_SMTP_HOST`, `TT_SMTP_USER`, `TT_SMTP_PASSWORD` | from your SMTP provider (port 587 is set; use 465 for implicit TLS) |
| `TT_APP_BASE_URL` | the dashboard's URL, e.g. `https://tt-dashboard.onrender.com` (you can edit it after the first deploy) |
| `TT_API_URL` (on `tt-dashboard`) | the API's public URL, e.g. `https://tt-api.onrender.com` |
| `TT_LIVE_API_HOSTS`, `TT_SANDBOX_API_HOSTS` | leave empty until you have custom domains (see step 6) |
| `TT_SENTRY_DSN` | optional |

The first deploy of `tt-api` runs `python -m app.bootstrap && alembic upgrade head` (the
`preDeployCommand`): it creates the `tt_app` and `tt_publisher` roles with the generated passwords and
builds the schema. The API then runs as `tt_app`, never as the database owner.

**If the database refuses to create roles** (bootstrap exits with code 2): connect as the owner and run
`CREATE ROLE tt_app LOGIN PASSWORD '<TT_DB_APP_PASSWORD>'; CREATE ROLE tt_publisher LOGIN PASSWORD
'<TT_DB_PUBLISHER_PASSWORD>';` using the values from the `tt-shared` environment group, then redeploy.

## 3. Check it is up

```
python scripts/smoke.py https://tt-api.onrender.com
```

It checks health, that the database and Redis answer, and that anonymous callers are refused.

## 4. Put the flood stack on the disk

Without it every report still works and flood is read from the area average (reports say so). To get
exact-point flood, copy `data/derived/cog/flood_stack_30m.tif` (about 5 GB) to `/data/` on `tt-api`:
open the service, **Connect, SSH**, and use the `scp` command Render shows, targeting
`/data/flood_stack_30m.tif`. Restart the service; the next report uses it.

## 5. Publish the scores

The pipeline runs on your machine and writes the reference tables and scores to `tt-db`.

1. On `tt-db`, add your IP to the access list (Render shows the external connection string).
2. Run the publish with the `tt_publisher` role (its password is `TT_DB_PUBLISHER_PASSWORD` in the
   `tt-shared` group):

   ```
   uv run tt-pipeline publish --data-version 2026.12 \
     --indicators data/derived/indicators \
     --flood-stack data/derived/cog/flood_stack_30m.tif \
     --cropland data/derived/cells/cropland_res7.csv.gz \
     --dsn "postgresql://tt_publisher:<password>@<external-host>/terratrix?sslmode=require"
   ```
   `--indicators` publishes every crop and bucket found there (`<crop>_<bucket>_30y_rainfall.nc`, with its
   `_heat.nc` and `_agreement.nc` when they exist) as one data version. Run the stages first:
   `compute-rainfall`, `compute-heat` and `compute-agreement` for each crop and bucket, and `compute-cropland`
   once (it needs `ingest-worldcover`).
3. Remove your IP from the access list.

## 6. Domains

Add custom domains to `tt-api` (live and sandbox share the service, ADR-007) and `tt-dashboard`, then set
`TT_LIVE_API_HOSTS=["api.example.com"]` and `TT_SANDBOX_API_HOSTS=["sandbox.api.example.com"]` on `tt-api`
(live keys then only work on the live host, test keys only on the sandbox host) and update
`TT_APP_BASE_URL` and `TT_API_URL`.

## 7. First user

Open the dashboard and sign up; the verification mail goes through your SMTP provider. The first user
becomes the owner of a new organization.

## Operating it

- **Deploys.** Pushing to `main` redeploys each service once CI passes (`autoDeployTrigger: checksPass`).
  Migrations run before the new version takes traffic; a failed migration leaves the old version serving.
- **Rotate the coordinate key.** `uv run python scripts/render_secrets.py --rotate-coords "<current ring>"`
  prints the ring with a new key added last. Set it and redeploy. New reports use the new key; old ones
  still open. Never remove a key that old reports were wrapped with.
- **Rotate a database password.** Change `TT_DB_APP_PASSWORD` (or the publisher's) in `tt-shared` and
  redeploy: the bootstrap resets the role's password on every run.
- **Logs.** Render's log viewer. They are structured JSON with coordinates, references and credentials
  redacted. Set `TT_SENTRY_DSN` for error reports (also scrubbed).

## Free plan (demo or trial)

`render.free.yaml` runs the same app on Render's free instances. Use it to show the product, not for
customers: free services sleep, the free database is deleted, and there are no backups.

| | Paid (`render.yaml`) | Free (`render.free.yaml`) |
|---|---|---|
| Migrations | `preDeployCommand` | on every start of `tt-api`: `TT_MIGRATE_ON_START=true` (free services have no pre-deploy step; see `apps/api/docker-start.sh`) |
| Flood | exact point, from the disk | area average for every report (free services have no disk) |
| Purge cron | nightly | none (free has no cron jobs; the database is gone before the 90-day retention) |
| Database | 20 GB, kept | **1 GB, deleted 30 days after creation** (+14 days to upgrade it) |
| Redis | persisted | 25 MB, emptied on restart (rate-limit counters reset) |
| Sleep | never | after 15 idle minutes; the next request takes about a minute |
| Signing key | `TT_JWT_PRIVATE_KEY` | none to paste: `TT_JWT_EPHEMERAL_KEY=true` makes a new one at each start; sign-ins carry on through the refresh token |

Steps:

1. Commit and push to GitHub. Deploys wait for CI to pass (`autoDeployTrigger: checksPass`).
2. Run `uv run python scripts/render_secrets.py` and keep the `TT_COORDS_KEYS` line (the free plan does not need the signing key).
3. Render dashboard, **New, Blueprint**, pick the repository and set **Blueprint Path** to
   `render.free.yaml`. Fill in the `sync: false` variables as in step 2 above. Before the first
   deploy you do not know the URLs yet: put `https://tt-api.onrender.com` and
   `https://tt-dashboard.onrender.com`, then correct `TT_API_URL`, `TT_SITE_URL` and `TT_APP_BASE_URL`
   once Render shows the real ones (it may add a suffix if the name is taken), and redeploy both.
4. Check it: `python scripts/smoke.py https://<your tt-api URL>`.
5. Publish scores as in step 5 above, but **one crop** (maize is about 270 MB; the database has 1 GB in
   total) and without `--flood-stack`. Free databases accept outside connections once your IP is on the
   access list.
6. Sign up on the dashboard. The verification mail goes through Mailjet (below).

**Mail on the free plan.** Free Render services block outbound ports 25, 465 and 587, so the usual SMTP
ports fail silently. `render.free.yaml` uses Mailjet on port 2525, which is not blocked:
`TT_SMTP_HOST=in-v3.mailjet.com`, `TT_SMTP_PORT=2525`, `TT_SMTP_USER` = Mailjet API key,
`TT_SMTP_PASSWORD` = Mailjet secret key (both at app.mailjet.com/account/relay). `TT_EMAIL_FROM` must be a
sender Mailjet has validated (app.mailjet.com/account/sender); validate the whole domain with SPF and DKIM
so mail does not land in spam. On a paid instance port 587 works too.

Only one free database and one free Key Value can exist per Render workspace. To keep the data past
30 days, change `tt-db` to a paid plan in the Render dashboard before it expires.

## Limits to know

- **One API instance** while it has a disk, with a short gap on each redeploy. To scale out, move the
  flood stack to an object store and remove the disk.
- **Database size.** Each published crop and planting bucket adds about 200,000 `cell_scores` rows (measured: 270 MB each,
  1.6 GB for six crops, about 5 GB for all 19 combinations). The 20 GB disk covers all of them.
- **Region.** Frankfurt. Personal data leaves Nigeria: see ADR 018.
- **Not on Render yet:** batch jobs, PDFs and webhooks need background workers (M2, M3).
