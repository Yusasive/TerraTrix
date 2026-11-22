"use server";

/*
 * Sign-in Server Actions (ADR-008). Next.js only runs a Server Action when the
 * request's Origin matches the host, which is the CSRF protection for these forms.
 * Tokens from the API become httpOnly cookies here and never reach browser JavaScript.
 */

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { apiRequest, type Problem } from "@/lib/api/server";
import { collect, emailError, friendlyFieldError, newPasswordError, requiredError } from "@/lib/auth/validation";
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
    if (e.field) fieldErrors[e.field] = friendlyFieldError(e.message);
  }
  if (problem.error_code !== "validation_error") return { error: problem.detail, fieldErrors, values };
  // The fields explain themselves; a banner is only needed if the API gave no field to point at.
  return {
    error: Object.keys(fieldErrors).length > 0 ? undefined : "Check what you entered and try again.",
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
  const password = String(form.get("password") ?? "");
  const fieldErrors = collect([
    ["email", emailError(values.email)],
    ["password", requiredError(password, "Enter your password.")],
  ]);
  if (fieldErrors) return { fieldErrors, values };
  const result = await apiRequest<SessionTokens>("/api/v1/auth/login", {
    body: { email: values.email, password },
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
  const password = String(form.get("password") ?? "");
  const fieldErrors = collect([
    ["name", requiredError(values.name, "Enter your name.")],
    ["email", emailError(values.email)],
    ["organization_name", requiredError(values.organization_name, "Enter your organization's name.")],
    ["password", newPasswordError(password)],
  ]);
  if (fieldErrors) return { fieldErrors, values };
  const result = await apiRequest("/api/v1/auth/signup", { body: { ...values, password } });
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
  const fieldErrors = collect([["email", emailError(values.email)]]);
  if (fieldErrors) return { fieldErrors, values };
  const result = await apiRequest("/api/v1/auth/password-reset/request", { body: values });
  if (!result.ok && result.problem.error_code !== "rate_limited") {
    return fromProblem(result.problem, values);
  }
  return { ok: true, values };
}

export async function resetPassword(_: FormState, form: FormData): Promise<FormState> {
  const password = String(form.get("password") ?? "");
  const confirm = String(form.get("confirm") ?? "");
  const fieldErrors = collect([
    ["password", newPasswordError(password)],
    ["confirm", !confirm ? "Enter the new password again." : confirm !== password ? "The passwords do not match." : undefined],
  ]);
  if (fieldErrors) return { fieldErrors };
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
