"use server";

/*
 * Sign-in Server Actions (ADR-008). Next.js only runs a Server Action when the
 * request's Origin matches the host, which is the CSRF protection for these forms.
 * Tokens from the API become httpOnly cookies here and never reach browser JavaScript.
 */

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { apiRequest, type Problem } from "@/lib/api/server";
import {
  clearedCookies,
  REFRESH_COOKIE,
  safeNext,
  type SessionTokens,
  sessionCookies,
} from "@/lib/auth/cookies";

export type FormState = {
  ok?: boolean;
  message?: string;
  error?: string;
  fieldErrors?: Record<string, string>;
  values?: Record<string, string>;
};

const field = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

function fromProblem(problem: Problem, values: Record<string, string>): FormState {
  const fieldErrors: Record<string, string> = {};
  for (const e of problem.errors ?? []) {
    if (e.field) fieldErrors[e.field] = e.message;
  }
  return {
    error: problem.error_code === "validation_error" ? "Check the highlighted fields." : problem.detail,
    fieldErrors,
    values,
  };
}

async function storeSession(tokens: SessionTokens) {
  const jar = await cookies();
  for (const [name, value, options] of sessionCookies(tokens)) jar.set(name, value, options);
}

export async function login(_: FormState, form: FormData): Promise<FormState> {
  const values = { email: field(form, "email") };
  const result = await apiRequest<SessionTokens>("/api/v1/auth/login", {
    body: { email: values.email, password: String(form.get("password") ?? "") },
  });
  if (!result.ok) return fromProblem(result.problem, values);
  await storeSession(result.data);
  redirect(safeNext(field(form, "next")));
}

export async function signup(_: FormState, form: FormData): Promise<FormState> {
  const values = {
    name: field(form, "name"),
    email: field(form, "email"),
    organization_name: field(form, "organization_name"),
    organization_type: field(form, "organization_type"),
  };
  const result = await apiRequest("/api/v1/auth/signup", {
    body: { ...values, password: String(form.get("password") ?? "") },
  });
  if (!result.ok) return fromProblem(result.problem, values);
  return { ok: true, message: values.email, values };
}

export async function verifyEmail(_: FormState, form: FormData): Promise<FormState> {
  const result = await apiRequest("/api/v1/auth/verify-email", { body: { token: field(form, "token") } });
  if (!result.ok) return { error: result.problem.detail };
  return { ok: true };
}

export async function requestPasswordReset(_: FormState, form: FormData): Promise<FormState> {
  const values = { email: field(form, "email") };
  const result = await apiRequest("/api/v1/auth/password-reset/request", { body: values });
  if (!result.ok && result.problem.error_code !== "rate_limited") {
    return fromProblem(result.problem, values);
  }
  return { ok: true, values };
}

export async function resetPassword(_: FormState, form: FormData): Promise<FormState> {
  const password = String(form.get("password") ?? "");
  if (password !== String(form.get("confirm") ?? "")) {
    return { fieldErrors: { confirm: "The passwords do not match." } };
  }
  const result = await apiRequest("/api/v1/auth/password-reset/confirm", {
    body: { token: field(form, "token"), password },
  });
  if (!result.ok) return fromProblem(result.problem, {});
  redirect("/login?reset=1");
}

export async function logout(): Promise<void> {
  const jar = await cookies();
  const refreshToken = jar.get(REFRESH_COOKIE)?.value;
  if (refreshToken) {
    await apiRequest("/api/v1/auth/logout", { body: { refresh_token: refreshToken } });
  }
  for (const [name, value, options] of clearedCookies()) jar.set(name, value, options);
  redirect("/login");
}
