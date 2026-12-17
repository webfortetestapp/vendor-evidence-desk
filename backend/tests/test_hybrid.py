import numpy as np
import pytest

from evidence_desk import load_chunks
from evidence_desk import retrieval
from evidence_desk.embeddings import EmbeddingCache
from evidence_desk.retrieval import BM25, HybridIndex

# Each "concept" is one vector dimension; a text's vector is the sum of the concepts it mentions.
CONCEPTS = {
    "exit": ["cancel", "cancellation", "get out", "walk away", "terminat"],
    "uptime": ["uptime", "goes down", "outage", "availability"],
    "data": ["data", "information"],
}


class FakeEmbedder:
    name = "fake-concepts"

    def __init__(self):
        self.calls = 0

    def _vec(self, text, bias):
        t = text.lower()
        v = np.array([sum(w in t for w in words) for words in CONCEPTS.values()] + [bias], dtype=np.float32)
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_documents(self, texts):
        self.calls += len(texts)
        return np.stack([self._vec(t, bias=0.3) for t in texts])  # bias keeps concept-free docs non-zero

    def embed_query(self, text):
        return self._vec(text, bias=0.0)                         # a query with no concepts matches nothing


@pytest.fixture
def index(tmp_path):
    emb = FakeEmbedder()
    return HybridIndex(load_chunks(), emb, cache=EmbeddingCache(emb, cache_dir=tmp_path))


def test_paraphrase_found_by_meaning_when_no_keyword_matches(index):
    q = "How can we walk away early?"
    assert BM25(load_chunks()).search(q) == []           # keywords alone find nothing
    hits = index.search(q, k=5)
    assert hits and any("Cancellation" in c.text or "cancelled" in c.text for c, _ in hits)


def test_uncovered_question_still_returns_nothing(index):
    assert index.search("Which vendor is HIPAA compliant?") == []


def test_keyword_and_meaning_results_are_fused(index):
    hits = index.search("uptime when the service goes down", k=5)
    assert all("uptime" in c.text.lower() for c, _ in hits[:3])


def test_coverage_threshold_controls_meaning_only_answers(index, monkeypatch):
    monkeypatch.setattr(retrieval, "DENSE_COVERED_SIMILARITY", 1.01)  # nothing is similar enough
    assert index.search("How can we walk away early?") == []


def test_embedding_cache_only_embeds_new_text(tmp_path):
    emb = FakeEmbedder()
    first = EmbeddingCache(emb, cache_dir=tmp_path).vectors(["cancel now", "uptime is 99.9"])
    assert emb.calls == 2
    again = EmbeddingCache(emb, cache_dir=tmp_path).vectors(["uptime is 99.9", "cancel now", "new data line"])
    assert emb.calls == 3                                 # only the new sentence was embedded
    assert np.allclose(again[1], first[0])


def test_build_index_falls_back_to_keywords_when_embeddings_off(monkeypatch):
    from evidence_desk import embeddings
    monkeypatch.setattr(embeddings, "_embedder_loaded", False)
    monkeypatch.setenv("EVIDENCE_EMBEDDINGS", "off")
    idx = retrieval.build_index()
    assert isinstance(idx, BM25) and retrieval.index_mode(idx) == "keyword"
    monkeypatch.setattr(embeddings, "_embedder_loaded", False)
