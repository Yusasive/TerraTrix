/*
 * Session cookies (ARCHITECTURE §12.3, ADR-008). Shared by Server Actions and proxy.ts,
 * so this module must not import "server-only" or next/headers.
 *
 * tt_at: access JWT. Expires 30 s before the token does, so proxy.ts refreshes first.
 * tt_rt: refresh token. Path "/" (not /bff/auth/refresh as first drafted) because
 * proxy.ts refreshes on any page request; it is httpOnly and only ever sent to this
 * dashboard server, never to the API host or to JavaScript.
 */

import type { Route } from "next";

export const ACCESS_COOKIE = "tt_at";
export const REFRESH_COOKIE = "tt_rt";

export type SessionTokens = {
  access_token: string;
  expires_in: number;
  refresh_token: string;
  refresh_expires_in: number;
};

type CookieOptions = {
  httpOnly: true;
  secure: boolean;
  sameSite: "lax";
  path: string;
  maxAge: number;
};

const base = () => ({
  httpOnly: true as const,
  secure: process.env.NODE_ENV === "production",
  sameSite: "lax" as const,
  path: "/",
});

export function sessionCookies(tokens: SessionTokens): [string, string, CookieOptions][] {
  return [
    [ACCESS_COOKIE, tokens.access_token, { ...base(), maxAge: Math.max(tokens.expires_in - 30, 0) }],
    [REFRESH_COOKIE, tokens.refresh_token, { ...base(), maxAge: tokens.refresh_expires_in }],
  ];
}

export function clearedCookies(): [string, string, CookieOptions][] {
  return [
    [ACCESS_COOKIE, "", { ...base(), maxAge: 0 }],
    [REFRESH_COOKIE, "", { ...base(), maxAge: 0 }],
  ];
}

/** Only same-site relative paths, so ?next= cannot redirect to another site. */
export function safeNext(next: string | null | undefined): Route {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return "/overview";
  }
  // Checked above to be a path on this site; typed routes cannot know it statically.
  return next as Route;
}
