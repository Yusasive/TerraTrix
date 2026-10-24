# TerraTrix dashboard

Next.js 16 (App Router) web app for MFI staff. Web only, responsive down to phone widths (ADR 017).

## Run locally

```bash
docker compose up -d --wait                                  # from the repo root
(cd apps/api && uv run uvicorn app.main:app --port 8000)    # risk API, in another terminal
cp apps/dashboard/.env.example apps/dashboard/.env.local
pnpm install
pnpm dashboard                                               # http://localhost:3000
```

`pnpm dashboard:check` runs the type check and lint; `pnpm dashboard:build` makes a production build.

## Layout

- `styles/tokens.css`: brand colours from the brand guide (ARCHITECTURE §14.6). `app/globals.css` maps them to Tailwind and shadcn/ui names (`bg-forest`, `text-risk-high-fg`, …).
- `components/ui/`: shadcn-style primitives. Risk bands always render as text + colour + icon (`RiskBandBadge`).
- `components/shell/`: sidebar (desktop), bottom nav with a "More" sheet (phones), top bar.
- `lib/api/server.ts`: server-only API access. The browser never calls the API directly (ADR-008).

The logo in `components/brand/logo.tsx` is an approximation; replace it with the official SVG when design exports one.
