import { type NextRequest, NextResponse } from "next/server";

import { ACCESS_COOKIE, clearedCookies } from "@/lib/auth/cookies";

/*
 * The API rejected an access token the dashboard still had (the API restarted with a new signing
 * key, or the key was rotated). Server Components cannot change cookies, so requireUser sends the
 * browser here. Drop the access token and go back to the overview: proxy.ts then sees no access
 * token, uses the refresh token, and the user carries on without signing in again.
 *
 * Tried once per minute. If the fresh token is rejected too, clear the session and sign in, so a
 * misconfigured API can never cause a redirect loop.
 */
const RETRIED = "tt_reauth";

export function GET(request: NextRequest) {
  const secure = process.env.NODE_ENV === "production";
  if (request.cookies.has(RETRIED)) {
    const response = NextResponse.redirect(new URL("/login", request.url));
    for (const [name, value, options] of clearedCookies()) response.cookies.set(name, value, options);
    response.cookies.set(RETRIED, "", { httpOnly: true, secure, sameSite: "lax", path: "/", maxAge: 0 });
    return response;
  }
  const response = NextResponse.redirect(new URL("/overview", request.url));
  response.cookies.set(ACCESS_COOKIE, "", { httpOnly: true, secure, sameSite: "lax", path: "/", maxAge: 0 });
  response.cookies.set(RETRIED, "1", { httpOnly: true, secure, sameSite: "lax", path: "/", maxAge: 60 });
  return response;
}
