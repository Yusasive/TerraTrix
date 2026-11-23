#!/bin/sh
# The CI checks (.github/workflows/ci.yml), run on this machine so day-to-day work does not need
# GitHub Actions minutes.
#
#   pnpm check                     everything: Python and dashboard
#   sh scripts/ci-local.sh --changed < paths
#                                  only the parts the listed paths touch (used by .husky/pre-push)
#   TT_CHECK_IMAGES=1 pnpm check   also build both Docker images (slow; CI's "images" job)
#
# Database tests need Postgres: set TT_TEST_PG (e.g. localhost:5443). Without one they are skipped.
set -eu
cd "$(git rev-parse --show-toplevel)"

python=0
dashboard=0
images=0
if [ "${1:-}" = "--changed" ]; then
  while IFS= read -r path; do
    case "$path" in
      packages/* | apps/api/* | pipeline/* | pyproject.toml | uv.lock | *.py) python=1 ;;
    esac
    case "$path" in
      apps/dashboard/* | package.json | pnpm-lock.yaml | pnpm-workspace.yaml) dashboard=1 ;;
    esac
    case "$path" in
      */Dockerfile | apps/api/docker-start.sh | render*.yaml) images=1 ;;
    esac
  done
else
  python=1
  dashboard=1
  images=1
fi

ran=0
step() {
  ran=1
  printf '\n\033[1m==> %s\033[0m\n' "$1"
}

if [ "$python" = 1 ]; then
  step "Python: lint and format"
  uv run ruff check .
  uv run ruff format --check .
  step "Python: type-check"
  uv run mypy packages/scoring/terratrix_scoring apps/api/app pipeline/terratrix_pipeline
  step "Python: module boundaries"
  uv run lint-imports
  step "Python: tests"
  if [ -z "${TT_TEST_PG:-}" ]; then
    echo "TT_TEST_PG is not set: database tests use localhost:5433 and are skipped if nothing answers there."
  fi
  uv run pytest -q
fi

if [ "$dashboard" = 1 ]; then
  step "Dashboard: type-check, lint and tests"
  pnpm dashboard:check
fi

if [ "$images" = 1 ]; then
  if [ "${TT_CHECK_IMAGES:-0}" = 1 ]; then
    step "Docker images"
    docker build -q -f apps/api/Dockerfile -t terratrix/risk-api:local .
    docker build -q -f apps/dashboard/Dockerfile -t terratrix/dashboard:local .
  else
    printf '\nDockerfiles or Render config changed: run TT_CHECK_IMAGES=1 pnpm check to build the images too.\n'
  fi
fi

if [ "$ran" = 0 ]; then
  echo "No code checks apply to these changes."
else
  printf '\n\033[1;32mAll checks passed.\033[0m\n'
fi
