# Vendor Evidence Desk

**A cited RAG assistant for vendor research and procurement.** Demo / MVP.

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

## How it works

| Stage | What happens |
|---|---|
| Capture | Each vendor page is saved as Markdown with `vendor`, `doc_type`, `source_url` and `captured` date |
| Chunk | Sentence-level chunks, each keeping its vendor metadata |
| Retrieve | BM25 lexical search with stopword removal and a small synonym map; if no content word matches, the question is "not covered" and Claude is never called |
| Generate | Claude with **document citations enabled**, so each answer span links to the exact source sentence |
| Verify | Any uncited claim is flagged UNVERIFIED (numbers always; other sentences unless they only report a gap). Old captures trigger a staleness warning |
| Observe | Every call is traced to `traces.jsonl`: retrieved chunks, citation count, unverified count, tokens, latency |

## Forward deployed engineering notes

- **Discovery:** the real failure mode was not "AI can't compare vendors", it was "nobody trusts the comparison". The design goal became traceability, not fluency.
- **Scoping:** MVP covers pricing and terms pages only. Contracts, PDFs and live re-capture are the next increments.
- **Evals:** `backend/evals/golden.jsonl` holds expected source documents, must-contain facts and a deliberate gap question (HIPAA) that must be answered as a gap, not guessed.
- **Day 2:** traces make drift visible; a rising unverified rate means a vendor page needs re-capturing.

## Project layout

```
backend/              Python: core RAG package, FastAPI service, corpus, evals, tests
  evidence_desk/      corpus.py · retrieval.py · answer.py · api.py · cli.py
  corpus/             captured vendor pages (Markdown + front matter)
  evals/              golden.jsonl + run_evals.py
web/                  Next.js UI (Ask page with clickable citations, Vendors page)
docs/explainer.html   plain-language overview of the project
```

## Run it locally

**1. Backend** (Python 3.10+; port 8000)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && export ANTHROPIC_API_KEY=...   # or: ant auth login

uvicorn evidence_desk.api:app --reload --port 8000
```

**2. Web** (Node 20.9+; port 3000)

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000. Without an API key the Vendors page and search still work;
Ask returns a clear "Claude is not configured" error.

**CLI and evals** (from `backend/`)

```bash
python -m evidence_desk --retrieve-only "uptime SLA service credits"   # offline, no API call
python -m evidence_desk "Compare uptime SLAs and service credits across vendors."
pytest -q                            # unit + API tests (fake Claude client, no network)
python evals/run_evals.py            # offline retrieval recall@k
python evals/run_evals.py --live     # full answer evals against Claude
```

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/api/ask` | `{question, k?}` → answer, segments, numbered citations (vendor, URL, capture date), unverified claims |
| GET | `/api/search?q=&k=` | Retrieval only, no LLM call |
| GET | `/api/vendors` | Captured pages per vendor with days since capture |
| GET | `/api/health` | Status, page count, model |

Add your own vendors by dropping Markdown files into `backend/corpus/` with the same front matter, then restart the API.

## Roadmap

- **Milestone 1 (done):** FastAPI service + Next.js UI on the sample corpus, CI.
- **Milestone 2 (done):** harden the core: questions the corpus doesn't cover are answered as "not covered" without an LLM call, every uncited claim is flagged (not only numbers), answers warn when a cited page is older than `EVIDENCE_STALE_AFTER_DAYS` (default 90), and a larger eval set with gap questions.
- **Next:** automatic capture (web + PDF) into Postgres/pgvector with hybrid search, then team logins.
