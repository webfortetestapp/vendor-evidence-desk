import importlib
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from evidence_desk import api

answer_module = importlib.import_module("evidence_desk.answer")
OPS_LOGIN = {"email": "alex@example.com", "password": "ops-demo"}


class FakeClient:
    """Stands in for anthropic.Anthropic in tests: returns one cited and one uncited block."""

    def __init__(self):
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return NS(
            stop_reason="end_turn",
            model="claude-opus-5-5",
            usage=NS(input_tokens=100, output_tokens=20),
            content=[
                NS(type="text", text="Quillstack offers 99.5 percent uptime.",
                   citations=[NS(document_index=0, document_title="Quillstack terms",
                                 cited_text="Quillstack commits to 99.5 percent monthly uptime.")]),
                NS(type="text", text=" Others offer 100 percent.", citations=None),
            ],
        )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(answer_module, "TRACE_FILE", tmp_path / "traces.jsonl")
    fake = FakeClient()
    api.app.dependency_overrides[api.get_llm_client] = lambda: fake
    with TestClient(api.app) as c:
        c.fake = fake
        assert c.post("/api/auth/login", json=OPS_LOGIN).status_code == 200
        yield c
    api.app.dependency_overrides.clear()


def test_health(client):
    r = client.get("/api/health").json()
    assert r["status"] == "ok" and r["pages"] == 6


def test_vendors_grouped_with_staleness(client):
    r = client.get("/api/vendors").json()
    assert [v["vendor"] for v in r] == ["Northwind Sign", "PaperTrail Pro", "Quillstack"]
    page = r[0]["pages"][0]
    assert page["captured"] and isinstance(page["days_old"], int) and page["sentences"]


def test_search_is_retrieval_only(client):
    r = client.get("/api/search", params={"q": "uptime SLA", "k": 3}).json()
    assert len(r) == 3 and all("uptime" in h["text"].lower() or "sla" in h["text"].lower() for h in r)
    assert client.fake.calls == []


def test_ask_returns_citations_and_unverified(client, tmp_path):
    r = client.post("/api/ask", json={"question": "Compare uptime SLAs"}).json()
    assert r["no_evidence"] is False
    assert r["citations"][0]["id"] == 1 and r["citations"][0]["source_url"]
    assert r["unverified"] == ["Others offer 100 percent."]
    assert len(client.fake.calls) == 1
    assert (tmp_path / "traces.jsonl").exists()


def test_ask_with_no_retrieval_hits_skips_llm(client):
    r = client.post("/api/ask", json={"question": "zzqx qqzz"}).json()
    assert r["no_evidence"] is True and client.fake.calls == []


def test_ask_without_credentials_is_503(client):
    def no_creds(**_):
        raise TypeError('"Could not resolve authentication method. Expected one of api_key..."')

    client.fake.beta.messages.create = no_creds
    r = client.post("/api/ask", json={"question": "Compare uptime SLAs"})
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]


def test_ask_validates_input(client):
    assert client.post("/api/ask", json={"question": ""}).status_code == 422


def test_ask_uncovered_topic_skips_llm(client):
    r = client.post("/api/ask", json={"question": "Which vendor is HIPAA compliant?"}).json()
    assert r["no_evidence"] is True and r["warnings"] == [] and client.fake.calls == []


def test_ask_warns_when_sources_are_stale(client, monkeypatch):
    monkeypatch.setattr(answer_module, "STALE_AFTER_DAYS", -1)  # every capture counts as stale
    r = client.post("/api/ask", json={"question": "Compare uptime SLAs"}).json()
    assert r["citations"][0]["stale"] is True
    assert len(r["warnings"]) == 1 and "re-capture" in r["warnings"][0]
