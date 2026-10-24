import "server-only";

/** Server-side API access. The browser never calls the API directly (ADR-008). */
const API_URL = process.env.TT_API_URL ?? "http://localhost:8000";

export type Health = { status: string; service: string; release: string; model_version: string };

export async function getHealth(): Promise<Health | null> {
  try {
    const res = await fetch(`${API_URL}/api/v1/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
    });
    return res.ok ? ((await res.json()) as Health) : null;
  } catch {
    return null;
  }
}
