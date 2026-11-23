import "server-only";

/** Server-side API access. The browser never calls the API directly (ADR-008). */
export const API_URL = process.env.TT_API_URL ?? "http://localhost:8000";

export type Health = { status: string; service: string; release: string; model_version: string };

/** RFC 9457 problem body returned by the API on every error. */
export type Problem = {
  status: number;
  title: string;
  detail: string;
  error_code: string;
  errors?: { field: string | null; message: string }[];
};

export type ApiResult<T> = { ok: true; data: T } | { ok: false; problem: Problem };

const REQUEST_TIMEOUT_MS = 75_000;

let lastWake = 0;

/**
 * Start waking the API without waiting for it. Called when a sign-in, sign-up or password page
 * renders, so a free-plan API that was asleep is usually up by the time the form is sent.
 * At most once a minute per dashboard process; errors are ignored.
 */
export function wakeApi(): void {
  const now = Date.now();
  if (now - lastWake < 60_000) return;
  lastWake = now;
  void fetch(`${API_URL}/api/v1/health`, { cache: "no-store", signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) }).catch(
    () => undefined,
  );
}

const UNREACHABLE: Problem = {
  status: 503,
  title: "Service unavailable",
  detail: "TerraTrix is not reachable right now. Try again in a moment.",
  error_code: "service_unavailable",
};

/** JSON request to the API. Never throws: network failures become a 503 problem. */
export async function apiRequest<T>(
  path: string,
  init: { method?: string; body?: unknown; accessToken?: string } = {},
): Promise<ApiResult<T>> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (init.accessToken) headers.Authorization = `Bearer ${init.accessToken}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: init.method ?? (init.body === undefined ? "GET" : "POST"),
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      cache: "no-store",
      // A sleeping Render free service takes up to about a minute to wake; wait that long.
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch {
    return { ok: false, problem: UNREACHABLE };
  }
  if (res.status === 204) return { ok: true, data: undefined as T };
  const body: unknown = await res.json().catch(() => null);
  if (res.ok) return { ok: true, data: body as T };
  const problem = body && typeof body === "object" && "error_code" in body ? (body as Problem) : null;
  return {
    ok: false,
    problem: problem ?? { ...UNREACHABLE, status: res.status, detail: "Something went wrong. Try again." },
  };
}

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
