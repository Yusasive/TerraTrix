# TerraTrix

Location-level climate risk for agricultural lending in Nigeria. Give it a farm's coordinates and a
crop; it returns flood, drought and heat risk, a composite score, a confidence level and a suggested
next step, from open satellite and climate data.

| Part | What it is |
|---|---|
| [`packages/scoring`](packages/scoring) | The scoring model: pure functions, no I/O. The API, the pipeline and the backtest all use it |
| [`apps/api`](apps/api) | The risk API (FastAPI, PostgreSQL with Row-Level Security, Redis) |
| [`apps/dashboard`](apps/dashboard) | The web dashboard (Next.js): sign-in, risk explorer map, reports, API keys |
| [`pipeline`](pipeline) | Offline jobs that turn climate and terrain data into scores ([how to run them](pipeline/README.md)) |
| [`render.yaml`](render.yaml) | The production stack on Render ([how to deploy](docs/DEPLOY_RENDER.md)) |
| [`scripts`](scripts) | Smoke test, load test, browser test, dev data seed, secrets generator |

More: [architecture](docs/ARCHITECTURE.md) · [milestones](docs/MILESTONES.md) · [methodology](docs/methodology.md) · [decisions](docs/adr)

## What you need

- [uv](https://docs.astral.sh/uv/) (Python 3.12 is picked from `.python-version`)
- Node 20.9 or newer and [pnpm](https://pnpm.io/) 9
- Docker, for Postgres (with PostGIS) and Redis

## Set up once

```bash
uv sync --all-packages --all-groups       # always from the repository root
pnpm install
docker compose up -d --wait               # Postgres on :5433 and Redis on :6379
```

The compose file creates the database roles and a separate `terratrix_test` database on first start.
If port 5433 is already taken on your machine, see [Troubleshooting](#troubleshooting).

`pnpm install` also turns on the Git hooks in [`.husky`](.husky), which run the CI checks locally:

| Hook | What it runs | Time |
|---|---|---|
| pre-commit | blocks private keys, coordinate key rings and `.env` files; ruff and ESLint on the staged files | seconds |
| pre-push | the CI checks for the parts the push changes ([`scripts/ci-local.sh`](scripts/ci-local.sh)) | about a minute for Python, seconds for the dashboard |

Run everything by hand with `pnpm check` (add `TT_CHECK_IMAGES=1` to build the Docker images too). Database
tests are skipped unless Postgres answers at `TT_TEST_PG` (default `localhost:5433`), so export it in your
shell profile if yours runs elsewhere. Skip a hook once with `--no-verify`.

## Run the tests

Everything at once, from the repository root. This is what CI runs:

```bash
uv run ruff check . && uv run ruff format --check .            # lint and formatting
uv run mypy packages/scoring/terratrix_scoring apps/api/app pipeline/terratrix_pipeline   # types
uv run lint-imports                                            # module boundaries
uv run pytest -q                                               # about 380 tests, under a minute
pnpm dashboard:check                                           # dashboard types and lint
pnpm dashboard:build                                           # dashboard production build
```

Or one part at a time:

| Command | What it covers | Needs |
|---|---|---|
| `uv run pytest packages/scoring -q` | The model: indicators, normalization, bands, composite, confidence, policy rules, reason texts, property tests, and 20 **golden reports** that must score identically on every run | nothing |
| `uv run pytest apps/api -q` | The API against a real database: sign-up and login, API keys, rate limits and quotas, reports, Row-Level Security isolation between organizations, role permissions, coordinate encryption and the purge job, error formats, log and Sentry scrubbing | Postgres, Redis |
| `uv run pytest pipeline -q` | The pipeline on small synthetic rasters and fake download clients: hydrology, flood layers, QA gates, publishing a data version | Postgres for the publish test |
| `pnpm dashboard:check` | Type check and lint of the dashboard | nothing |

Useful variations:

```bash
uv run pytest apps/api/tests/test_reports.py -q            # one file
uv run pytest -k "confidence" -q                           # by name
uv run pytest -x -q                                        # stop at the first failure
```

**The database tests skip, they do not fail, when Postgres is not reachable** (a message says why). A run that
shows many skipped tests did not test the API. In CI (`CI=1`) an unreachable database is a failure instead.

### What else CI checks

- **Migrations** go up, down and up again on an empty database.
- **Container images**: both Dockerfiles build, the API image boots with the production guards switched on
  (signing key, coordinate key ring, mail sender) against real Postgres and Redis, and `scripts/smoke.py`
  passes against it. To do the same by hand:

  ```bash
  docker build -f apps/api/Dockerfile -t terratrix/risk-api .
  docker build -f apps/dashboard/Dockerfile -t terratrix/dashboard .
  ```
- **Dependency audits** (`pip-audit`, `pnpm audit`).

## Try it by hand

The API needs a published data version before it can create a report. The real one takes the pipeline and days of
downloads, so a one-command seed loads a tiny made-up version instead (the same one the API tests use):

```bash
(cd apps/api && uv run alembic upgrade head)          # build the schema
uv run python scripts/seed_dev_data.py                # a few cells around Kano (invented scores) and two demo accounts
(cd apps/api && uv run uvicorn app.main:app --port 8000)          # terminal 1: the API
cp apps/dashboard/.env.example apps/dashboard/.env.local && pnpm dashboard   # terminal 2: http://localhost:3000
```

1. Open http://localhost:3000 and sign in with a **ready-made account** (the seed creates them, already verified):

   | Email | Password | Role |
   |---|---|---|
   | `owner@example.com` | `TerraTrix-Dev-2026` | owner: creates reports, manages API keys, sees usage |
   | `viewer@example.com` | `TerraTrix-Dev-2026` | viewer: can look at reports, gets "forbidden" on creating them or managing keys |

   Both belong to "Demo Microfinance Bank". These passwords are public, so the script only ever writes to a database on
   your own machine. To go through the real sign-up instead, create an account: the verification link is printed in
   the API terminal in local mode. Open it and press **Confirm email**.
   If your database already holds real published data, add the accounts without touching it:
   `uv run python scripts/seed_dev_data.py --users-only --url postgresql+asyncpg://terratrix:terratrix@localhost:5443/terratrix`.
2. Open **Risk explorer**, click the map near Kano (12.0 N, 8.52 E) or type those coordinates, and press
   **Score this location**. You get a composite score, confidence, a suggested next step and the three hazards.
   The seed has only these places; anywhere else answers "outside the current coverage area", which is correct for it:

   | Where | Latitude, longitude | What you see |
   |---|---|---|
   | Kano | 12.00, 8.52 | all three hazards, composite, confidence, recommendation |
   | Kaduna | 9.00, 7.50 | drought only; the report says flood and heat are not available |
   | Kaduna | 10.00, 8.00 | drought and flood, no heat, so no composite |
   | Niger (Mokwa) | 11.00, 6.00 | rainfall sources disagree: low confidence, manual review |
3. Open **Reports** for the list and a report's page for the evidence behind each score.
4. Open **Developers**, create a *test* key, and call the API yourself:

   ```bash
   curl -X POST http://localhost:8000/api/v1/risk-report \
     -H "Authorization: Bearer tt_test_…" -H "Content-Type: application/json" \
     -d '{"latitude": 12.0, "longitude": 8.52, "crop_type": "maize"}'
   ```
   Interactive API docs are at http://localhost:8000/docs.

Only maize has scores in the seed. For real data for all of Nigeria, follow [`pipeline/README.md`](pipeline/README.md).

### Scripted checks

| Script | What it does |
|---|---|
| `python scripts/smoke.py http://localhost:8000 [--api-key tt_test_…]` | Quick health check of a running API; with a test key it also creates a sandbox report and checks it. Standard library only. Use it after every deploy |
| `uv run python scripts/loadtest.py http://localhost:8000 --login EMAIL:PASSWORD --make-keys 24 --rate 20 --seconds 60` | Load check: reports at a steady rate, p95 and error rate against the M1 targets (500 ms, 0.1%). Each key is rate-limited by design, so it needs about one test key per request per second |
| `node scripts/e2e/dashboard.mjs ./shots` | A real browser walks through sign-up, the map, scoring, the report page and a phone width. Needs Playwright, and an API running in a Docker container (it reads the verification link from that container's log); the header of the file has the exact setup |

## Troubleshooting

- **Most API tests are skipped.** Postgres is not reachable. Run `docker compose up -d --wait`, or point the tests at
  your own server with `TT_TEST_PG=host:port` (default `localhost:5433`) and `TT_TEST_REDIS` (default `redis://localhost:6379/15`).
- **Port 5433 is in use.** Start the database on another port and tell the tests:
  `docker run -d --name terratrix-pg -p 5443:5432 -e POSTGRES_USER=terratrix -e POSTGRES_PASSWORD=terratrix -e POSTGRES_DB=terratrix -v "$PWD/infra/local/postgres-init.sql:/docker-entrypoint-initdb.d/00-init.sql:ro" postgis/postgis:16-3.4`
  then `TT_TEST_PG=localhost:5443 uv run pytest -q`.
- **`role "tt_app" does not exist` or a missing `terratrix_test` database.** `infra/local/postgres-init.sql` only runs when the
  database volume is first created. Recreate it (this deletes local data): `docker compose down -v && docker compose up -d --wait`.
- **Tests that passed now fail on login or permissions.** Something changed the `tt_app` password in the database
  (for example `python -m app.bootstrap` run against it). Reset it: `ALTER ROLE tt_app PASSWORD 'tt_app'`.
- **`uv run` seems to have removed packages.** `uv sync` inside a package folder prunes the shared environment. Run it from the
  root: `uv sync --all-packages --all-groups`.
- **mypy reports untyped imports from `terratrix_scoring`.** The same cause: sync from the root.
- **The explorer map is blank.** Open the browser console. The basemap comes from OpenFreeMap and needs internet access; you can
  still score by typing coordinates. Set `TT_MAP_STYLE_URL` to use another style.

## Deploy

Production runs on Render. Everything is described in [`render.yaml`](render.yaml); the steps, the secrets and the first
deploy are in [`docs/DEPLOY_RENDER.md`](docs/DEPLOY_RENDER.md).
