// Browser-side calls to the API (same origin, session cookie sent automatically).

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

/** POST/GET JSON; on 401 the visitor is sent to the sign-in page. */
export async function api<T>(path: string, init?: { method?: string; body?: unknown }): Promise<T> {
  const res = await fetch(path, {
    method: init?.method ?? (init?.body === undefined ? "GET" : "POST"),
    headers: init?.body === undefined ? undefined : { "content-type": "application/json" },
    body: init?.body === undefined ? undefined : JSON.stringify(init.body),
  });
  const body = await res.json().catch(() => null);
  if (res.status === 401 && !path.startsWith("/api/auth/login")) {
    // Full reload on purpose: the session (and the user shown in the header) must reset.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
  }
  if (!res.ok) {
    const detail = typeof body?.detail === "string" ? body.detail : null;
    throw new ApiError(detail ?? `The API returned ${res.status}. Is the backend running?`, res.status);
  }
  return body as T;
}
