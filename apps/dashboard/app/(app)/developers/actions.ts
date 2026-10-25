"use server";

import { revalidatePath } from "next/cache";

import { apiRequest } from "@/lib/api/server";
import { accessToken } from "@/lib/auth/session";

export type CreatedKey = { id: string; label: string; environment: "live" | "test"; prefix: string; key: string };
export type CreateKeyState = { created?: CreatedKey; error?: string };

export async function createKey(_: CreateKeyState, form: FormData): Promise<CreateKeyState> {
  const token = await accessToken();
  if (!token) return { error: "Your session has expired. Sign in again." };
  const result = await apiRequest<CreatedKey>("/api/v1/api-keys", {
    accessToken: token,
    body: {
      label: String(form.get("label") ?? "").trim(),
      environment: form.get("environment") === "live" ? "live" : "test",
    },
  });
  if (!result.ok) {
    const fieldError = result.problem.errors?.find((e) => e.field === "label");
    return { error: fieldError ? `Label: ${fieldError.message}` : result.problem.detail };
  }
  revalidatePath("/developers");
  return { created: result.data };
}

export async function revokeKey(form: FormData): Promise<void> {
  const token = await accessToken();
  const id = String(form.get("id") ?? "");
  if (!token || !/^key_[0-9A-Z]{26}$/.test(id)) return;
  await apiRequest(`/api/v1/api-keys/${id}`, { method: "DELETE", accessToken: token });
  revalidatePath("/developers");
}
