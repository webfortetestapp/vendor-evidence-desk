"""HTTP API for the Vendor Evidence Desk.

Run locally:
    uvicorn evidence_desk.api:app --reload --port 8000
"""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .answer import MODEL, STALE_AFTER_DAYS, NoEvidenceError, answer, days_since
from .capture import load_sources, read_changes
from .corpus import get_corpus_dir, load_chunks, load_pages
from .demo import DEMO_MODEL, DemoClient, demo_enabled
from .retrieval import BM25, HybridIndex, build_index, index_mode


@asynccontextmanager
async def lifespan(app: FastAPI):
    reload_corpus(app)
    yield


_reload_lock = threading.Lock()


def corpus_signature() -> tuple:
    """Cheap fingerprint of the corpus files; changes whenever a page is captured or edited."""
    return tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in get_corpus_dir().glob("*.md")))


def reload_corpus(app: FastAPI) -> None:
    app.state.signature = corpus_signature()
    app.state.pages = load_pages()
    app.state.index = build_index(load_chunks())


def ensure_fresh(app: FastAPI) -> None:
    """Rebuild the index if pages were captured since it was built (no restart needed)."""
    # getattr: serverless runtimes may not run the lifespan hook, so build on first use too.
    if corpus_signature() != getattr(app.state, "signature", None):
        with _reload_lock:
            if corpus_signature() != getattr(app.state, "signature", None):
                reload_corpus(app)


app = FastAPI(title="Vendor Evidence Desk API", version="0.3.0", lifespan=lifespan)

origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["*"])


# ---------------------------------------------------------------- dependencies

def get_index(request: Request) -> BM25 | HybridIndex:
    ensure_fresh(request.app)
    return request.app.state.index


def get_llm_client():
    """Anthropic client, or the quote-only demo client when no API key is set; overridden in tests."""
    if demo_enabled():
        return DemoClient()
    import anthropic
    return anthropic.Anthropic()


# ---------------------------------------------------------------- models

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    k: int = Field(default=8, ge=1, le=30)


NOT_CONFIGURED = "Claude is not configured: set ANTHROPIC_API_KEY on the API server."


# ---------------------------------------------------------------- routes

@app.get("/api/health")
def health(request: Request) -> dict:
    ensure_fresh(request.app)
    return {"status": "ok", "pages": len(request.app.state.pages),
            "model": DEMO_MODEL if demo_enabled() else MODEL, "demo": demo_enabled(),
            "stale_after_days": STALE_AFTER_DAYS, "retrieval": index_mode(request.app.state.index)}


@app.get("/api/vendors")
def vendors(request: Request) -> list[dict]:
    """Captured pages grouped by vendor, with how old each capture is."""
    ensure_fresh(request.app)
    by_vendor: dict[str, list[dict]] = {}
    for p in request.app.state.pages:
        by_vendor.setdefault(p.vendor, []).append({
            "doc_id": p.doc_id, "doc_type": p.doc_type, "title": p.title,
            "source_url": p.source_url, "captured": p.captured,
            "days_old": days_since(p.captured), "sentences": p.sentences,
        })
    return [{"vendor": v, "pages": pages} for v, pages in sorted(by_vendor.items())]


@app.get("/api/changes")
def changes(limit: int = Query(20, ge=1, le=200)) -> list[dict]:
    """Most recent page changes found by re-capturing (newest first)."""
    return read_changes(limit=limit)


@app.get("/api/sources")
def sources() -> list[dict]:
    """Pages registered for re-capture."""
    return load_sources()


@app.get("/api/search")
def search(q: str = Query(min_length=2, max_length=500), k: int = Query(8, ge=1, le=30),
           index: BM25 | HybridIndex = Depends(get_index)) -> list[dict]:
    """Retrieval only: no LLM call, free to run."""
    return [{
        "chunk_id": c.chunk_id, "doc_id": c.doc_id, "vendor": c.vendor, "doc_type": c.doc_type,
        "captured": c.captured, "source_url": c.source_url, "text": c.text, "score": round(s, 3),
    } for c, s in index.search(q, k=k)]


@app.post("/api/ask")
def ask(body: AskRequest, index: BM25 | HybridIndex = Depends(get_index), client=Depends(get_llm_client)) -> dict:
    import anthropic

    try:
        result = answer(body.question, k=body.k, index=index, client=client)
    except NoEvidenceError as e:
        return {"answer": str(e), "segments": [], "citations": [], "unverified": [],
                "warnings": [], "retrieved": [], "no_evidence": True}
    except anthropic.AuthenticationError:
        raise HTTPException(503, NOT_CONFIGURED)
    except TypeError as e:
        # The SDK raises TypeError when no credentials are configured at all.
        if "authentication" in str(e).lower():
            raise HTTPException(503, NOT_CONFIGURED)
        raise
    except anthropic.APIConnectionError:
        raise HTTPException(502, "Could not reach Claude. Try again.")
    except anthropic.APIStatusError as e:
        raise HTTPException(502, f"Claude returned an error ({e.status_code}). Try again.")
    except RuntimeError as e:
        raise HTTPException(422, str(e))
    result["no_evidence"] = False
    result["demo"] = isinstance(client, DemoClient)
    return result
