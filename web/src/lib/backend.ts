// Server-side calls straight to the FastAPI backend (the browser uses the /api proxy instead).
// The visitor's session cookie is forwarded so the backend returns their team's data.
import { cookies } from "next/headers";
import type { PageChange, Vendor } from "./types";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

/** The session is missing or expired: the page should send the visitor to sign in. */
export class SignedOutError extends Error {}

async function get<T>(path: string): Promise<T> {
  const cookieHeader = (await cookies()).toString();
  const res = await fetch(`${BACKEND_URL}${path}`, { headers: cookieHeader ? { cookie: cookieHeader } : {} });
  if (res.status === 401) throw new SignedOutError();
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export const getVendors = () => get<Vendor[]>("/api/vendors");
export const getChanges = (limit = 10) => get<PageChange[]>(`/api/changes?limit=${limit}`);
