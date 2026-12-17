# Vendor Evidence Desk: web

Next.js (App Router) UI for the desk. It talks to the FastAPI backend through a `/api/*` rewrite
(see `next.config.ts`), so set `BACKEND_URL` if the backend isn't on `http://localhost:8000`.

```bash
cp .env.example .env.local
npm install
npm run dev        # http://localhost:3000
```

- `src/app/page.tsx`: Ask page (`src/components/ask-desk.tsx`)
- `src/app/vendors/page.tsx`: captured pages and staleness
- `src/lib/types.ts`: API response types (mirror `backend/evidence_desk/api.py`)
