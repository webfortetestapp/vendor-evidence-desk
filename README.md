# Proofline

**Vendor answers, with proof.** A cited RAG assistant for vendor research and procurement. Demo / MVP.

**Live demo:** https://vendor-evidence-desk-vert.vercel.app (sign in with one of the demo
accounts shown on the sign-in page). All vendors are fictional; their "websites" are mock
pages served by the app itself under `/demo-vendors/`.

Ops teams lose hours comparing vendors, and AI chat tools make it worse: they quote prices
and contract terms that are out of date or simply wrong. This desk answers procurement
questions only from captured vendor pages, cites the exact sentence behind every number,
and flags anything it can't source as **UNVERIFIED** before it reaches a founder.

```
$ python -m evidence_desk "Which vendors offer Australian data residency and what does it cost?"

PaperTrail Pro includes Australian data residency on Professional at no extra cost.[1]
Northwind Sign offers it on Business for an extra USD 4 per user per month.[2]
Quillstack does not offer it; data is hosted in the US and EU.[3]

Sources
  [1] PaperTrail Pro pricing (captured 2026-12-12): "Australian data residency is included on Professional at no extra cost."
  [2] Northwind Sign pricing (captured 2026-12-10): "Data residency in Australia is available on Business for an extra USD 4 per user per month."
  [3] Quillstack pricing (captured 2026-12-11): "Quillstack does not currently offer Australian data residency; data is hosted in the US and EU."
```
*(Illustrative output. Vendors in the sample corpus are fictional.)*

## What you can do in the demo

- **Ask** a question and get an answer where every fact links to the exact sentence on a
  captured vendor page. Questions the pages don't cover (try the HIPAA example) are answered
  as "not covered" instead of guessed. Answers relying on an old capture carry a warning.
- **Switch teams**: Operations (e-signature tools) and Marketing (email marketing tools) each
  have their own vendors, answers and change history.
- **Re-check** a vendor page: two mock vendor sites have changed since they were captured
  (Quillstack's Team price, Tidewell Mail's notice period), so a re-check finds a real change
  and adds it to *Recent changes*.
- **Add a vendor page** by URL. The public demo only captures its own mock sites; run the
  app yourself to capture any public page.

Without `ANTHROPIC_API_KEY` the app runs in **demo mode**: answers are the most relevant
sentences quoted with citations, and no AI model is called. With a key, Claude writes the
answer from the same sources.

## How it works

| Stage | What happens |
|---|---|
| Capture | **Add a vendor page** on the Vendors page (or `python -m evidence_desk capture URL`) fetches a vendor page (HTML or PDF) and saves it as Markdown with `vendor`, `doc_type`, `source_url` and `captured` date. Re-captures archive the old version and log added/removed sentences |
| Chunk | Sentence-level chunks, each keeping its vendor metadata |
| Retrieve | Hybrid: BM25 keyword search (stopwords, plurals, synonyms) fused with local embeddings (bge-small via fastembed, no API key) using reciprocal rank fusion. Paraphrases like "get out of the agreement" find cancellation terms. If no content word matches and nothing is semantically close (similarity < 0.60), the question is "not covered" and Claude is never called. Without fastembed (`requirements-embeddings.txt`) it falls back to keyword-only, as on the Vercel deployment |
| Generate | Claude with **document citations enabled**, so each answer span links to the exact source sentence |
| Verify | Any uncited claim is flagged UNVERIFIED (numbers always; other sentences unless they only report a gap). Old captures trigger a staleness warning |
| Observe | Every call is traced to `traces.jsonl`: retrieved chunks, citation count, unverified count, tokens, latency |

## Forward deployed engineering notes

- **Discovery:** the real failure mode was not "AI can't compare vendors", it was "nobody trusts the comparison". The design goal became traceability, not fluency.
- **Scoping:** MVP covers public pricing, terms and security pages (HTML or PDF). Signed contracts are a later increment.
- **Evals:** `backend/evals/golden.jsonl` holds expected source documents, must-contain facts and a deliberate gap question (HIPAA) that must be answered as a gap, not guessed.
- **Day 2:** traces make drift visible; a rising unverified rate means a vendor page needs re-capturing.

## Project layout

```
backend/              Python: core RAG package, FastAPI service, corpus, evals, tests
  evidence_desk/      corpus · retrieval · embeddings · answer · demo · capture · auth · api · cli
  corpus/<team>/      each team's captured pages, sources.json, changes.jsonl, _history/
  scripts/            make_demo_data.py: regenerates the mock vendor sites and captures
  evals/              golden.jsonl + run_evals.py
web/                  Next.js UI: sign-in, Ask (clickable citations), Vendors (capture, re-check)
  public/demo-vendors/  fictional vendor websites used by the demo
docs/explainer.html   plain-language overview of the project
```

## Run it locally

**1. Backend** (Python 3.10+; port 8000)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-embeddings.txt   # or requirements.txt for keyword-only search
cp .env.example .env && export ANTHROPIC_API_KEY=...   # or: ant auth login
# Without a key the app runs in demo mode: answers are the retrieved sentences, quoted
# with citations, and no AI model is called. EVIDENCE_DEMO=1 forces it, =0 disables it.

uvicorn evidence_desk.api:app --reload --port 8000
```

**2. Web** (Node 20.9+; port 3000)

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

The first start downloads the local embedding model (~70 MB, once, into `backend/.cache/`).
Set `EVIDENCE_EMBEDDINGS=off` for keyword-only search.

Open http://localhost:3000 and sign in with a demo account (`alex@example.com` / `ops-demo`
or `sam@example.com` / `marketing-demo`).

**CLI and evals** (from `backend/`)

```bash
python -m evidence_desk --retrieve-only "uptime SLA service credits"   # offline, no API call
python -m evidence_desk --team marketing --retrieve-only "SOC 2"        # another team's pages
python -m evidence_desk "Compare uptime SLAs and service credits across vendors."
pytest -q                            # unit + API tests (fake Claude client, no network)
python evals/run_evals.py            # offline retrieval recall@k
python evals/run_evals.py --live     # full answer evals against Claude
```

## Capturing vendor pages

```bash
# from backend/
python -m evidence_desk capture https://vendor.com/pricing --vendor "Vendor" --type pricing
python -m evidence_desk capture --all      # re-check every page in the team's sources.json
python -m evidence_desk changes            # what changed (e.g. a price rise) since the last capture
# all three take --team (default: ops)
```

- Saves `corpus/<team>/<vendor>_<type>.md`; navigation, headers, footers and scripts are stripped.
- Re-capturing refreshes the capture date; if any sentence changed, the old version goes to
  `corpus/<team>/_history/` and the diff to `changes.jsonl` (shown on the Vendors page).
- The running API picks up new captures automatically, no restart.
- Pages that need JavaScript to render (or block bots) fail with a clear error and nothing is
  overwritten; save those manually as Markdown.
- On Vercel a daily cron (`vercel.json`) calls `/api/cron/recheck` to re-check every team's
  pages. Set `CRON_SECRET` in the project for it to run.
- **Safety:** captures only fetch http(s) pages and refuse private-network addresses (also on
  redirects). On Vercel only the app's own site is allowed unless `EVIDENCE_CAPTURE_HOSTS` is
  set (`*` or a comma-separated host list).
- **Shared storage:** on Vercel each server instance has its own temporary disk, so captures are
  saved to a connected **Vercel Blob** store and every instance pulls them in before answering
  (`backend/evidence_desk/store.py`). Without a Blob store, added or re-checked pages only live on
  the instance that made them and reset on restart. Locally, captures are plain files.
- `python scripts/make_demo_data.py` rebuilds the mock vendor sites and the demo captures.

## API

Every endpoint except health, sign-in and cron needs a signed-in session and works on that
user's team.

| Method | Path | What it does |
|---|---|---|
| GET | `/api/auth/demo-accounts` | Demo sign-ins shown on the sign-in page |
| POST | `/api/auth/login` · `/api/auth/logout` | Sets / clears the session cookie |
| GET | `/api/auth/me` | Signed-in user and team |
| POST | `/api/capture` | `{url, vendor, doc_type}` → capture a page (URL may be site-relative) |
| POST | `/api/capture/recheck` · `/api/capture/recheck-all` | Re-check one page (`{doc_id}`) or all; returns what changed |
| GET | `/api/cron/recheck` | Scheduled re-check of every team (needs `Authorization: Bearer $CRON_SECRET`) |
| POST | `/api/ask` | `{question, k?}` → answer, segments, numbered citations (vendor, URL, capture date), unverified claims |
| GET | `/api/search?q=&k=` | Retrieval only, no LLM call |
| GET | `/api/vendors` | Captured pages per vendor with days since capture |
| GET | `/api/changes?limit=` | Recent page changes found by re-capturing (added/removed sentences) |
| GET | `/api/sources` | Pages registered for re-capture |
| GET | `/api/health` | Status, model, demo mode, retrieval mode (public) |

**Demo sign-in, not real security:** the accounts are public on purpose and sessions are signed
with a demo secret unless `EVIDENCE_SESSION_SECRET` is set. Replace `DEMO_USERS` in `auth.py`
with an identity provider before real use.

## Roadmap

- **Milestone 1 (done):** FastAPI service + Next.js UI on the sample corpus, CI.
- **Milestone 2 (done):** harden the core: questions the corpus doesn't cover are answered as "not covered" without an LLM call, every uncited claim is flagged (not only numbers), answers warn when a cited page is older than `EVIDENCE_STALE_AFTER_DAYS` (default 90), and a larger eval set with gap questions.
- **Milestone 3a (done):** capture from URL (HTML + PDF), re-capture with history and change log, live index reload, Recent changes on the Vendors page.
- **Milestone 3b, part 1 (done):** hybrid keyword + meaning search with a local embedding model and on-disk vector cache; paraphrase and gap cases in the eval set; CI evaluates hybrid and keyword-only.
- **Milestone 4 (done):** deployed on Vercel (web + API as one project), demo mode without an API key, team workspaces with demo sign-in, add/re-check pages from the UI with URL safety checks, daily scheduled re-check, mock vendor sites with real changes to find.
- **Milestone 4b (done):** captures shared across server instances through Vercel Blob.
- **Next:** a database (e.g. Neon Postgres) when concurrent edits matter, a real identity provider, and real vendor pages.
