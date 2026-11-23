import { type NextRequest, NextResponse } from "next/server";

import {
  ACCESS_COOKIE,
  clearedCookies,
  REFRESH_COOKIE,
  type SessionTokens,
  sessionCookies,
} from "@/lib/auth/cookies";

/*
 * Session gate for the dashboard (ADR-008).
 * - Signed-out visitors to app pages go to /login?next=<path>.
 * - When the short-lived access cookie has expired but the refresh cookie is still
 *   there, the session is refreshed here (Route Handlers and proxy can set cookies;
 *   Server Components cannot), and the new token is also put on the forwarded
 *   request so the page rendered in this same request sees it.
 * Pages still check the session themselves (requireUser): proxy is not the only guard.
 */

const API_URL = process.env.TT_API_URL ?? "http://localhost:8000";
const AUTH_PAGES = ["/login", "/signup", "/verify-email", "/forgot-password", "/reset-password"];

function toLogin(request: NextRequest): NextResponse {
  const url = new URL("/login", request.url);
  const next = request.nextUrl.pathname + request.nextUrl.search;
  if (next !== "/" && next !== "/overview") url.searchParams.set("next", next);
  const response = NextResponse.redirect(url);
  for (const [name, value, options] of clearedCookies()) response.cookies.set(name, value, options);
  return response;
}

async function refresh(refreshToken: string): Promise<SessionTokens | null> {
  try {
    const res = await fetch(`${API_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
      // Long enough for a sleeping Render free-plan API to wake; otherwise a returning user is signed out.
      signal: AbortSignal.timeout(75_000),
    });
    return res.ok ? ((await res.json()) as SessionTokens) : null;
  } catch {
    return null;
  }
}

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const hasAccess = request.cookies.has(ACCESS_COOKIE);
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;

  if (AUTH_PAGES.some((p) => pathname === p || pathname.startsWith(`${p}/`))) {
    // Already signed in: no need for the sign-in pages (password reset links still work).
    if (hasAccess && (pathname === "/login" || pathname === "/signup")) {
      return NextResponse.redirect(new URL("/overview", request.url));
    }
    return NextResponse.next();
  }

  if (hasAccess) return NextResponse.next();
  if (!refreshToken) return toLogin(request);

  const tokens = await refresh(refreshToken);
  if (!tokens) return toLogin(request);

  const cookies = sessionCookies(tokens);
  const forwarded = new Headers(request.headers);
  const others = request.cookies
    .getAll()
    .filter((c) => c.name !== ACCESS_COOKIE && c.name !== REFRESH_COOKIE)
    .map((c) => `${c.name}=${c.value}`);
  forwarded.set("cookie", [...others, ...cookies.map(([n, v]) => `${n}=${v}`)].join("; "));

  const response = NextResponse.next({ request: { headers: forwarded } });
  for (const [name, value, options] of cookies) response.cookies.set(name, value, options);
  return response;
}

export const config = {
  // Everything except Next internals, static files, and the public icon / link-preview images
  // (crawlers must be able to fetch those without a session).
  matcher: ["/((?!_next/static|_next/image|favicon.ico|apple-icon|opengraph-image|twitter-image|.*\\.(?:png|jpg|jpeg|svg|webp|ico|txt|mjs)$).*)"],
};
