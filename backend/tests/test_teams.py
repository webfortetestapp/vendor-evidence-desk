"""Demo sign-in, team workspaces, capture endpoints, capture URL policy and the cron re-check."""

import importlib
import shutil
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from evidence_desk import api, auth
from evidence_desk import corpus as corpus_mod
from evidence_desk.capture import CaptureError, check_capture_url

REPO = Path(corpus_mod.__file__).resolve().parent.parent.parent
OPS = {"email": "alex@example.com", "password": "ops-demo"}
MARKETING = {"email": "sam@example.com", "password": "marketing-demo"}


def demo_site_client():
    """Serves the bundled mock vendor sites (web/public/demo-vendors) like the real web app."""
    public = REPO / "web" / "public"

    def handler(req):
        f = public / req.url.path.lstrip("/")
        if not f.is_file():
            return httpx.Response(404)
        return httpx.Response(200, text=f.read_text(), headers={"content-type": "text/html"})

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def app_client(tmp_path, monkeypatch):
    """API on a private copy of every team's pages, so captures don't touch the repo."""
    shutil.copytree(REPO / "backend" / "corpus", tmp_path / "corpus")
    monkeypatch.setattr(corpus_mod, "CORPUS_ROOT", tmp_path / "corpus")
    monkeypatch.setattr(corpus_mod, "CORPUS_DIR", None)
    monkeypatch.setattr(importlib.import_module("evidence_desk.answer"), "TRACE_FILE", tmp_path / "t.jsonl")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    api.app.dependency_overrides[api.get_capture_client] = demo_site_client
    with TestClient(api.app) as c:
        yield c
    api.app.dependency_overrides.clear()


def login(c, creds):
    r = c.post("/api/auth/login", json=creds)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- sign-in

def test_data_needs_sign_in_but_health_is_public(app_client):
    assert app_client.get("/api/health").status_code == 200
    for path in ("/api/vendors", "/api/changes", "/api/sources", "/api/search?q=price", "/api/auth/me"):
        assert app_client.get(path).status_code == 401, path
    assert app_client.post("/api/ask", json={"question": "What does it cost?"}).status_code == 401


def test_wrong_password_is_rejected(app_client):
    r = app_client.post("/api/auth/login", json={**OPS, "password": "nope"})
    assert r.status_code == 401 and "ved_session" not in r.cookies


def test_demo_accounts_are_listed_for_the_sign_in_page(app_client):
    accounts = app_client.get("/api/auth/demo-accounts").json()
    assert {a["team"] for a in accounts} == {"ops", "marketing"} and all(a["password"] for a in accounts)


def test_me_and_logout(app_client):
    assert login(app_client, OPS)["team_name"] == "Operations"
    assert app_client.get("/api/auth/me").json()["email"] == OPS["email"]
    app_client.post("/api/auth/logout")
    assert app_client.get("/api/auth/me").status_code == 401


def test_tampered_or_expired_session_is_rejected():
    user = auth.DEMO_USERS[OPS["email"]][1]
    token = auth.issue_token(user, now=1_000_000)
    assert auth.read_token(token, now=1_000_001) == user
    assert auth.read_token(token, now=1_000_000 + auth.SESSION_TTL_S + 1) is None
    payload, sig = token.split(".")
    forged = auth._b64(b'{"sub": "sam@example.com", "exp": 9999999999}')
    assert auth.read_token(f"{forged}.{sig}") is None
    assert auth.read_token("garbage") is None


# ---------------------------------------------------------------- team isolation

def test_each_team_sees_only_its_own_vendors(app_client):
    login(app_client, OPS)
    ops = {v["vendor"] for v in app_client.get("/api/vendors").json()}
    login(app_client, MARKETING)
    marketing = {v["vendor"] for v in app_client.get("/api/vendors").json()}
    assert ops == {"Northwind Sign", "PaperTrail Pro", "Quillstack"}
    assert marketing == {"Corvid Campaigns", "Fernpost", "Tidewell Mail"}


def test_answers_come_only_from_the_team_pages(app_client):
    q = {"question": "Which vendor has a SOC 2 report?"}
    login(app_client, OPS)
    assert app_client.post("/api/ask", json=q).json()["no_evidence"] is True
    login(app_client, MARKETING)
    body = app_client.post("/api/ask", json=q).json()
    assert body["no_evidence"] is False
    assert any("SOC 2" in c["quote"] for c in body["citations"])
    assert {c["vendor"] for c in body["citations"]} <= {"Corvid Campaigns", "Fernpost", "Tidewell Mail"}


def test_stale_demo_page_produces_a_warning(app_client):
    login(app_client, MARKETING)
    body = app_client.post("/api/ask", json={"question": "Is Corvid Campaigns ISO 27001 certified?"}).json()
    assert any("Corvid Campaigns security" in w for w in body["warnings"])


def test_seeded_change_history_is_per_team(app_client):
    login(app_client, OPS)
    assert [c["doc_id"] for c in app_client.get("/api/changes").json()] == ["papertrail-pro_pricing"]
    login(app_client, MARKETING)
    assert [c["doc_id"] for c in app_client.get("/api/changes").json()] == ["fernpost_pricing"]


# ---------------------------------------------------------------- capture endpoints

def test_recheck_finds_the_change_on_the_live_demo_page(app_client):
    login(app_client, OPS)
    r = app_client.post("/api/capture/recheck", json={"doc_id": "quillstack_pricing"}).json()
    assert r["changed"] and any("USD 17" in s for s in r["added"]) and any("USD 15" in s for s in r["removed"])
    hits = app_client.get("/api/search", params={"q": "Quillstack Team plan cost"}).json()
    assert any("USD 17" in h["text"] for h in hits)                      # index refreshed
    assert app_client.get("/api/changes").json()[0]["doc_id"] == "quillstack_pricing"


def test_recheck_unchanged_page_reports_no_change(app_client):
    login(app_client, OPS)
    r = app_client.post("/api/capture/recheck", json={"doc_id": "northwind-sign_terms"}).json()
    assert r["changed"] is False


def test_recheck_all_reports_changes_for_the_team_only(app_client):
    login(app_client, MARKETING)
    r = app_client.post("/api/capture/recheck-all").json()
    assert r["checked"] == 7 and not r["failed"]
    assert [c["doc_id"] for c in r["changed"]] == ["tidewell-mail_terms"]


def test_capture_new_page_adds_it_to_the_team(app_client):
    login(app_client, MARKETING)
    r = app_client.post("/api/capture", json={"url": "/demo-vendors/quillstack/terms.html",
                                              "vendor": "Quillstack", "doc_type": "terms"})
    assert r.status_code == 200 and r.json()["first_capture"]
    assert "Quillstack" in {v["vendor"] for v in app_client.get("/api/vendors").json()}
    login(app_client, OPS)  # the ops team's pages are untouched
    assert len(app_client.get("/api/vendors").json()) == 3


def test_capture_errors_are_reported_not_raised(app_client):
    login(app_client, OPS)
    r = app_client.post("/api/capture", json={"url": "/demo-vendors/nope.html", "vendor": "X", "doc_type": "pricing"})
    assert r.status_code == 422 and "404" in r.json()["detail"]
    assert app_client.post("/api/capture", json={"url": "/x", "vendor": "X", "doc_type": "brochure"}).status_code == 422
    assert app_client.post("/api/capture/recheck", json={"doc_id": "missing"}).status_code == 404


# ---------------------------------------------------------------- capture URL policy

def test_public_deploy_only_captures_its_own_demo_pages(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "desk.example")
    monkeypatch.delenv("EVIDENCE_SITE_URL", raising=False)
    monkeypatch.delenv("EVIDENCE_CAPTURE_HOSTS", raising=False)
    check_capture_url("https://desk.example/demo-vendors/fernpost/pricing.html")
    with pytest.raises(CaptureError, match="only captures pages from"):
        check_capture_url("https://vendor.example/pricing")


def test_local_capture_blocks_private_network_addresses(monkeypatch):
    for var in ("VERCEL", "EVIDENCE_CAPTURE_HOSTS", "EVIDENCE_SITE_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
        monkeypatch.delenv(var, raising=False)
    check_capture_url("http://localhost:3000/demo-vendors/a.html")    # this app's own site
    for url in ("http://127.0.0.1:8000/api/health", "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data"):
        with pytest.raises(CaptureError):
            check_capture_url(url)
    with pytest.raises(CaptureError):
        check_capture_url("file:///etc/passwd")


def test_redirects_are_checked_too(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "desk.example")
    from evidence_desk.capture import safe_client
    client = safe_client()
    client._transport = httpx.MockTransport(
        lambda req: httpx.Response(302, headers={"location": "https://evil.example/"})
        if req.url.host == "desk.example" else httpx.Response(200, text="secret"))
    with pytest.raises(CaptureError):
        client.get("https://desk.example/demo-vendors/a.html")


# ---------------------------------------------------------------- scheduled re-check

def test_cron_needs_the_secret(app_client, monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert app_client.get("/api/cron/recheck").status_code == 401
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    assert app_client.get("/api/cron/recheck", headers={"authorization": "Bearer wrong"}).status_code == 401
    r = app_client.get("/api/cron/recheck", headers={"authorization": "Bearer s3cret"}).json()
    assert [c["doc_id"] for c in r["ops"]["changed"]] == ["quillstack_pricing"]
    assert [c["doc_id"] for c in r["marketing"]["changed"]] == ["tidewell-mail_terms"]
