# ADR 017: Web first, no mobile app in MVP

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-10-24 |
| Decided by | Product owner |

## Context

The PRD (§3, non-goals) already rules out a mobile app for farmers. The brand guide also shows a
"Mobile preview" of the dashboard, which could be read as a native app for MFI staff. Building a
native or installable app alongside the dashboard would add a second codebase, store releases and
a second auth flow, with a small team and an M2 sandbox date of 18 Dec 2026.

## Decision

- Build the **web dashboard first and only**: `apps/dashboard` (Next.js) serves every user.
- The dashboard is responsive. On phone widths the sidebar becomes a bottom nav
  (Overview, Reports, Explorer, More), matching the brand guide's mobile preview.
- No native iOS/Android app and no PWA install in the MVP.
- Low-end Android Chrome stays a supported target (TRD browser support, ARCHITECTURE §14.4).

## Consequences

- One UI codebase; all frontend effort goes into the dashboard.
- Field officers use the dashboard in a mobile browser; there is no offline mode.
- Revisit after M5 if pilot MFIs ask for offline capture or push notifications.

## Alternatives rejected

- Native app (React Native or Flutter): second codebase and release process, no MVP need.
- PWA with offline support: adds service worker and sync complexity for a need nobody has yet.
