// Server-side calls straight to the FastAPI backend (the browser uses the /api proxy instead).
import type { PageChange, Vendor } from "./types";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BACKEND_URL}${path}`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export const getVendors = () => get<Vendor[]>("/api/vendors");
export const getChanges = (limit = 10) => get<PageChange[]>(`/api/changes?limit=${limit}`);
