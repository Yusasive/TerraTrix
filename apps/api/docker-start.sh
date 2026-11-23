#!/bin/sh
# Starts the risk API in the container. A script, not an inline `sh -c "..."`, because hosting
# platforms do not all pass quoted commands through the same way (Render kept the quotes).
#
# TT_MIGRATE_ON_START=true  bootstrap the roles and migrate before serving. For hosts without a
#                           pre-deploy step (Render's free plan). Both steps are idempotent.
# TT_WORKERS                uvicorn worker processes (default 2; ARCHITECTURE section 19.2).
set -eu

if [ "${TT_MIGRATE_ON_START:-false}" = "true" ]; then
  python -m app.bootstrap
  alembic upgrade head
fi

# The platform terminates TLS and sets PORT (Render uses 10000); locally it defaults to 8000.
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --workers "${TT_WORKERS:-2}" \
  --proxy-headers \
  --forwarded-allow-ips '*' \
  --no-server-header \
  --no-access-log
