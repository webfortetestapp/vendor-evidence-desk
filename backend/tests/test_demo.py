import importlib

from fastapi.testclient import TestClient

from evidence_desk import api, demo
from evidence_desk.answer import answer
from evidence_desk.corpus import load_chunks
from evidence_desk.retrieval import BM25


def test_demo_answer_is_only_cited_quotes():
    res = answer("What is the SLA uptime?", index=BM25(load_chunks()), client=demo.DemoClient())
    assert res["citations"] and res["unverified"] == []
    for c in res["citations"]:
        assert c["quote"] in {ch.text for ch in load_chunks()}   # verbatim from a page
    assert any("uptime" in c["quote"].lower() for c in res["citations"])
    assert len(res["citations"]) <= demo.MAX_QUOTES


def test_demo_enabled_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("EVIDENCE_DEMO", raising=False)
    assert demo.demo_enabled()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert not demo.demo_enabled()
    monkeypatch.setenv("EVIDENCE_DEMO", "1")
    assert demo.demo_enabled()


def test_api_ask_in_demo_mode(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("EVIDENCE_DEMO", raising=False)
    monkeypatch.setattr(importlib.import_module("evidence_desk.answer"), "TRACE_FILE", tmp_path / "t.jsonl")
    with TestClient(api.app) as client:
        client.post("/api/auth/login", json={"email": "alex@example.com", "password": "ops-demo"})
        assert client.get("/api/health").json()["demo"] is True
        body = client.post("/api/ask", json={"question": "How much notice to cancel?"}).json()
        assert body["demo"] is True and body["citations"] and body["no_evidence"] is False
        gap = client.post("/api/ask", json={"question": "Which vendor is HIPAA compliant?"}).json()
        assert gap["no_evidence"] is True
