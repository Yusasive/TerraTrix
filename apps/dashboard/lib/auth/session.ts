import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { apiRequest } from "@/lib/api/server";
import { ACCESS_COOKIE } from "@/lib/auth/cookies";

export type Membership = { organization_id: string; organization_name: string; role: string };
export type Me = {
  user: { id: string; email: string; name: string };
  organization: Membership;
  memberships: Membership[];
};

export async function accessToken(): Promise<string | undefined> {
  return (await cookies()).get(ACCESS_COOKIE)?.value;
}

/** The signed-in user, once per request. Redirects to /login when there is no valid session. */
export const requireUser = cache(async (): Promise<Me> => {
  const token = await accessToken();
  if (!token) redirect("/login");
  const result = await apiRequest<Me>("/api/v1/me", { accessToken: token });
  if (!result.ok) {
    // A token the API no longer accepts: refresh it once instead of bouncing between /login
    // (which sends signed-in users away) and this page (app/session/expired/route.ts).
    if (result.problem.status === 401) redirect("/session/expired");
    throw new Error(result.problem.detail);
  }
  return result.data;
});
