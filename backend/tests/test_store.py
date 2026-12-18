"""Shared page storage (Vercel Blob): captures made on one server instance show up on the others."""

import importlib
import json
import shutil
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient

from evidence_desk import api
from evidence_desk import corpus as corpus_mod
from evidence_desk import store as store_mod
from evidence_desk.store import BlobStore

from .test_teams import MARKETING, OPS, REPO, demo_site_client, login


class FakeBlob:
    """In-memory Vercel Blob API: list, put, delete, and blob downloads."""

    def __init__(self, access="private"):
        self.access = access
        self.files: dict[str, bytes] = {}
        self.puts = 0

    def url(self, pathname):
        return f"https://store1.{self.access}.blob.vercel-storage.com/{pathname}"

    def handler(self, req: httpx.Request) -> httpx.Response:
        if req.url.host.endswith("blob.vercel-storage.com"):
            body = self.files.get(req.url.path.lstrip("/"))
            return httpx.Response(200, content=body) if body is not None else httpx.Response(404)
        assert req.headers["authorization"].startswith("Bearer ")
        q = parse_qs(req.url.query.decode())
        if req.method == "GET":
            prefix = q.get("prefix", [""])[0]
            return httpx.Response(200, json={"hasMore": False, "blobs": [
                {"pathname": p, "url": self.url(p), "size": len(b)}
                for p, b in sorted(self.files.items()) if p.startswith(prefix)]})
        if req.method == "PUT":
            if req.headers["x-vercel-blob-access"] != self.access:
                return httpx.Response(400, json={"error": {"code": "bad_request"}})
            pathname = q["pathname"][0]
            self.files[pathname] = req.content
            self.puts += 1
            return httpx.Response(200, json={"pathname": pathname, "url": self.url(pathname)})
        if req.url.path.endswith("/delete"):
            for u in json.loads(req.content)["urls"]:
                self.files.pop(httpx.URL(u).path.lstrip("/"), None)
            return httpx.Response(200, json={})
        return httpx.Response(405)


@pytest.fixture
def two_instances(tmp_path, monkeypatch):
    """Two API instances, each with its own /tmp copy of the pages, sharing one Blob store."""
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "vercel_blob_rw_store1_secret")
    monkeypatch.delenv("BLOB_STORE_ID", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(corpus_mod, "CORPUS_DIR", None)
    monkeypatch.setattr(importlib.import_module("evidence_desk.answer"), "TRACE_FILE", tmp_path / "t.jsonl")
    blob = FakeBlob()
    instances = {}
    for name in ("a", "b"):
        shutil.copytree(REPO / "backend" / "corpus", tmp_path / name)
        instances[name] = (tmp_path / name, BlobStore(transport=httpx.MockTransport(blob.handler)))

    def use(name):
        root, s = instances[name]
        monkeypatch.setattr(corpus_mod, "CORPUS_ROOT", root)
        monkeypatch.setattr(api, "store", s)
        monkeypatch.setattr(store_mod, "store", s)

    api.app.dependency_overrides[api.get_capture_client] = demo_site_client
    with TestClient(api.app) as c:
        yield c, use, blob
    api.app.dependency_overrides.clear()


def vendor_docs(c):
    return {p["doc_id"] for v in c.get("/api/vendors").json() for p in v["pages"]}


def test_page_added_on_one_instance_appears_on_the_other(two_instances):
    c, use, blob = two_instances
    login(c, MARKETING)
    use("a")
    r = c.post("/api/capture", json={"url": "/demo-vendors/quillstack/terms.html",
                                     "vendor": "Quillstack", "doc_type": "terms"})
    assert r.status_code == 200, r.text
    assert any(p.startswith("vendor-evidence-desk/marketing/quillstack_terms.md~") for p in blob.files)

    use("b")
    assert "quillstack_terms" in vendor_docs(c)
    assert any(s["vendor"] == "Quillstack" for s in c.get("/api/sources").json())
    assert c.get("/api/capture/policy").json()["ephemeral"] is False


def test_recheck_change_is_shared_and_old_versions_are_removed(two_instances):
    c, use, blob = two_instances
    login(c, OPS)
    use("a")
    r = c.post("/api/capture/recheck", json={"doc_id": "quillstack_pricing"})
    assert r.json()["changed"] is True

    use("b")
    changes = c.get("/api/changes").json()
    assert changes[0]["doc_id"] == "quillstack_pricing"
    page = next(p for v in c.get("/api/vendors").json() for p in v["pages"] if p["doc_id"] == "quillstack_pricing")
    assert any("USD 17" in s for s in page["sentences"])

    # B re-checks again: no change now, and each file still has one version in the store.
    assert c.post("/api/capture/recheck", json={"doc_id": "quillstack_pricing"}).json()["changed"] is False
    names = [p.rsplit("~", 1)[0] for p in blob.files]
    assert len(names) == len(set(names))


def test_store_access_type_is_detected(two_instances):
    c, use, blob = two_instances
    blob.access = "public"
    login(c, OPS)
    use("a")
    assert c.post("/api/capture/recheck", json={"doc_id": "quillstack_pricing"}).status_code == 200
    use("b")
    assert c.get("/api/changes").json()[0]["doc_id"] == "quillstack_pricing"


def test_store_failure_on_save_is_reported(two_instances, monkeypatch):
    c, use, blob = two_instances
    login(c, OPS)
    use("a")
    broken = BlobStore(transport=httpx.MockTransport(lambda req: httpx.Response(500)))
    monkeypatch.setattr(api, "store", broken)
    monkeypatch.setattr(store_mod, "store", broken)
    r = c.post("/api/capture/recheck", json={"doc_id": "quillstack_pricing"})
    assert r.status_code == 503
    # Reads still work from the local copy when the store is down.
    assert c.get("/api/vendors").status_code == 200


def test_no_store_means_no_network_calls(monkeypatch, tmp_path):
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    monkeypatch.delenv("BLOB_STORE_ID", raising=False)
    s = BlobStore(transport=httpx.MockTransport(lambda req: pytest.fail("no calls expected")))
    assert not s.enabled()
    s.pull("ops")
    s.push("ops", [tmp_path / "x"])


def test_oidc_token_with_store_id_is_used(monkeypatch):
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    monkeypatch.setenv("BLOB_STORE_ID", "store_abc")
    s = BlobStore()
    assert not s.enabled()
    tok = store_mod.oidc_token.set("oidc-123")
    try:
        assert s._auth() == ("oidc-123", "abc")
    finally:
        store_mod.oidc_token.reset(tok)
