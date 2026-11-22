# syntax=docker/dockerfile:1.7
# Dashboard image (Next.js standalone output). Build from the repository root:
#   docker build -f apps/dashboard/Dockerfile -t terratrix/dashboard .

FROM node:24-slim AS build
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH NEXT_TELEMETRY_DISABLED=1
RUN corepack enable
WORKDIR /srv
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/dashboard/package.json apps/dashboard/package.json
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile
COPY apps/dashboard apps/dashboard
RUN pnpm --filter @terratrix/dashboard build


FROM node:24-slim AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /srv --shell /usr/sbin/nologin app
WORKDIR /srv
# The standalone tree mirrors the workspace layout, so the server sits under apps/dashboard.
COPY --from=build --chown=app:app /srv/apps/dashboard/.next/standalone ./
COPY --from=build --chown=app:app /srv/apps/dashboard/.next/static ./apps/dashboard/.next/static
# Static files served as-is (the MapLibre worker, copied there by the build).
COPY --from=build --chown=app:app /srv/apps/dashboard/public ./apps/dashboard/public
USER app
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["node", "-e", "fetch('http://127.0.0.1:'+(process.env.PORT||3000)+'/login').then(r=>process.exit(r.status<500?0:1)).catch(()=>process.exit(1))"]
CMD ["node", "apps/dashboard/server.js"]
