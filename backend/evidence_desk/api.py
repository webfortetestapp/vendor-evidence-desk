"""HTTP API for the Vendor Evidence Desk.

Run locally:
    uvicorn evidence_desk.api:app --reload --port 8000

Every data endpoint is scoped to the signed-in user's team: each team has its own captured
pages, search index, change log and sources (corpus/<team>/).
"""

from __future__ import annotations

import hmac
import os
import threading
from dataclasses import dataclass

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .answer import MODEL, STALE_AFTER_DAYS, NoEvidenceError, answer, days_since
from .auth import COOKIE_NAME, SESSION_TTL_S, TEAMS, User, authenticate, current_user, demo_accounts, issue_token
from .capture import (DOC_TYPES, CaptureError, capture, capture_all, capture_policy, load_sources,
                      read_changes, result_dict, safe_client, slugify)
from .corpus import DEFAULT_TEAM, ON_SERVERLESS, get_corpus_dir, load_chunks, load_pages
from .demo import DEMO_MODEL, DemoClient, demo_enabled
from .retrieval import BM25, HybridIndex, build_index, index_mode


# ---------------------------------------------------------------- per-team workspaces

@dataclass
class Workspace:
    signature: tuple
    pages: list
    index: BM25 | HybridIndex


_workspaces: dict[str, Workspace] = {}
_lock = threading.Lock()


def corpus_signature(team: str) -> tuple:
    """Cheap fingerprint of a team's pages; changes whenever a page is captured or edited."""
    folder = get_corpus_dir(team)
    return (str(folder),) + tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size)
                                         for p in folder.glob("*.md")))


def workspace(team: str) -> Workspace:
    """A team's pages and index, rebuilt when its pages change (no restart needed)."""
    sig = corpus_signature(team)
    ws = _workspaces.get(team)
    if ws is None or ws.signature != sig:
        with _lock:
            ws = _workspaces.get(team)
            if ws is None or ws.signature != sig:
                folder = get_corpus_dir(team)
                ws = Workspace(sig, load_pages(folder), build_index(load_chunks(folder)))
                _workspaces[team] = ws
    return ws


app = FastAPI(title="Vendor Evidence Desk API", version="0.4.0")

origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                   allow_methods=["GET", "POST"], allow_headers=["*"])


# ---------------------------------------------------------------- dependencies

def get_workspace(user: User = Depends(current_user)) -> Workspace:
    return workspace(user.team)


def get_index(ws: Workspace = Depends(get_workspace)) -> BM25 | HybridIndex:
    return ws.index


def get_llm_client():
    """Anthropic client, or the quote-only demo client when no API key is set; overridden in tests."""
    if demo_enabled():
        return DemoClient()
    import anthropic
    return anthropic.Anthropic()


def get_capture_client():
    """HTTP client used for captures (policy-checked); overridden in tests."""
    return safe_client()


# ---------------------------------------------------------------- models

class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    k: int = Field(default=8, ge=1, le=30)


class CaptureRequest(BaseModel):
    url: str = Field(min_length=2, max_length=2000)
    vendor: str = Field(min_length=1, max_length=100)
    doc_type: str = Field(pattern="^(" + "|".join(DOC_TYPES) + ")$")


class RecheckRequest(BaseModel):
    doc_id: str = Field(min_length=1, max_length=200)


NOT_CONFIGURED = "Claude is not configured: set ANTHROPIC_API_KEY on the API server."


# ---------------------------------------------------------------- auth

@app.get("/api/auth/demo-accounts")
def auth_demo_accounts() -> list[dict]:
    """Demo sign-ins, shown on the sign-in page on purpose (see auth.py)."""
    return demo_accounts()


@app.post("/api/auth/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    user = authenticate(body.email, body.password)
    if user is None:
        raise HTTPException(401, "Email or password is incorrect.")
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE_NAME, issue_token(user), max_age=SESSION_TTL_S, httponly=True,
                        samesite="lax", secure=secure, path="/")
    return user.public()


@app.post("/api/auth/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)) -> dict:
    return user.public()


# ---------------------------------------------------------------- read

@app.get("/api/health")
def health() -> dict:
    """Public: no team data."""
    ws = workspace(DEFAULT_TEAM)
    return {"status": "ok", "teams": len(TEAMS), "pages": len(ws.pages),
            "model": DEMO_MODEL if demo_enabled() else MODEL, "demo": demo_enabled(),
            "stale_after_days": STALE_AFTER_DAYS, "retrieval": index_mode(ws.index)}


@app.get("/api/vendors")
def vendors(ws: Workspace = Depends(get_workspace)) -> list[dict]:
    """The team's captured pages grouped by vendor, with how old each capture is."""
    by_vendor: dict[str, list[dict]] = {}
    for p in ws.pages:
        by_vendor.setdefault(p.vendor, []).append({
            "doc_id": p.doc_id, "doc_type": p.doc_type, "title": p.title,
            "source_url": p.source_url, "captured": p.captured,
            "days_old": days_since(p.captured), "sentences": p.sentences,
        })
    return [{"vendor": v, "pages": pages} for v, pages in sorted(by_vendor.items())]


@app.get("/api/changes")
def changes(limit: int = Query(20, ge=1, le=200), user: User = Depends(current_user)) -> list[dict]:
    """Most recent page changes found by re-capturing (newest first)."""
    return read_changes(get_corpus_dir(user.team), limit=limit)


@app.get("/api/sources")
def sources(user: User = Depends(current_user)) -> list[dict]:
    """Pages registered for re-capture."""
    return load_sources(get_corpus_dir(user.team))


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


# ---------------------------------------------------------------- capture

@app.get("/api/capture/policy")
def policy(user: User = Depends(current_user)) -> dict:
    """What the Add-page form may capture here, and whether captures persist."""
    mode, hosts = capture_policy()
    return {"mode": mode, "hosts": sorted(hosts), "doc_types": list(DOC_TYPES), "ephemeral": ON_SERVERLESS,
            "examples": ["/demo-vendors/quillstack/pricing.html", "/demo-vendors/tidewell-mail/terms.html"]}


@app.post("/api/capture")
def capture_page(body: CaptureRequest, user: User = Depends(current_user),
                 http=Depends(get_capture_client)) -> dict:
    """Capture (or re-capture) one page into the team's pages."""
    try:
        r = capture(body.url, body.vendor, body.doc_type, corpus_dir=get_corpus_dir(user.team), client=http)
    except CaptureError as e:
        raise HTTPException(422, str(e))
    return result_dict(r)


@app.post("/api/capture/recheck")
def recheck(body: RecheckRequest, user: User = Depends(current_user), http=Depends(get_capture_client)) -> dict:
    """Re-capture one registered page and report what changed."""
    folder = get_corpus_dir(user.team)
    source = next((s for s in load_sources(folder) if f"{slugify(s['vendor'])}_{s['doc_type']}" == body.doc_id), None)
    if source is None:
        raise HTTPException(404, "That page isn't registered for re-capture.")
    try:
        r = capture(source["url"], source["vendor"], source["doc_type"], corpus_dir=folder, client=http)
    except CaptureError as e:
        raise HTTPException(422, str(e))
    return result_dict(r)


def _summarize(results) -> dict:
    out = {"checked": len(results), "changed": [], "failed": []}
    for source, r in results:
        if isinstance(r, CaptureError):
            out["failed"].append({**source, "error": str(r)})
        elif r.changed:
            out["changed"].append(result_dict(r))
    return out


@app.post("/api/capture/recheck-all")
def recheck_all(user: User = Depends(current_user), http=Depends(get_capture_client)) -> dict:
    """Re-capture every registered page of the team."""
    return _summarize(capture_all(get_corpus_dir(user.team), client=http))


@app.get("/api/cron/recheck")
def cron_recheck(request: Request, http=Depends(get_capture_client)) -> dict:
    """Scheduled re-check of every team's pages (Vercel Cron). Needs CRON_SECRET."""
    secret = os.environ.get("CRON_SECRET", "")
    supplied = request.headers.get("authorization", "")
    if not secret or not hmac.compare_digest(supplied, f"Bearer {secret}"):
        raise HTTPException(401, "Unauthorized")
    return {team: _summarize(capture_all(get_corpus_dir(team), client=http)) for team in TEAMS}
