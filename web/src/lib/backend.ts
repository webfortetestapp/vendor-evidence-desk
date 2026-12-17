// Server-side calls straight to the FastAPI backend (the browser uses the /api proxy instead).
import type { Vendor } from "./types";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function getVendors(): Promise<Vendor[]> {
  const res = await fetch(`${BACKEND_URL}/api/vendors`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}
