"""Retrieval: BM25 keyword search, optionally fused with local embeddings (hybrid).

No vector database needed at this corpus size: chunk vectors live in memory and in a
disk cache (see embeddings.py).
"""

from __future__ import annotations

import math
import os
from collections import Counter

import numpy as np

from .corpus import Chunk, normalize, tokenize

# Question words and filler that match almost every chunk and say nothing about the topic.
# Without this, "Which vendor is HIPAA compliant?" retrieves sentences just for "which"/"is".
STOPWORDS = {normalize(w) for w in """
    a an and any are as at be between by can could compare comparison do does each for from
    give has have how i in is it its list me much many my of on or our should show tell than
    that the their there these they this those to us vendor vendors versus vs was we what when
    where which who whose why will with would you your across all about offer offers provide
    provides support supports include includes
""".split()}

# Small domain synonym map, applied to the question only. Lexical search can't know that
# "cheapest" is about price, so expand a few common procurement words to corpus vocabulary.
SYNONYMS = {
    "cheap": ["cost", "pricing", "usd"], "cheapest": ["cost", "pricing", "usd"],
    "cheaper": ["cost", "pricing", "usd"], "expensive": ["cost", "pricing", "usd"],
    "price": ["cost", "pricing", "usd"], "pricing": ["cost", "usd"], "cost": ["usd", "pricing"],
    "fee": ["cost", "usd"], "cancel": ["cancellation", "cancelled", "notice"],
    "cancellation": ["cancel", "cancelled", "notice"], "terminate": ["termination"],
    "availability": ["uptime", "sla"], "uptime": ["sla"], "sla": ["uptime"],
    "location": ["residency", "hosted"], "hosting": ["hosted", "residency"],
    "refund": ["credit"], "discount": ["nonprofit"], "seat": ["user"],
}


def query_terms(query: str) -> list[str]:
    """Content words of the question plus synonym expansions (deduplicated, order kept)."""
    terms: list[str] = []
    for t in tokenize(query):
        if t in STOPWORDS:
            continue
        for x in [t, *(normalize(s) for s in SYNONYMS.get(t, []))]:
            if x not in terms:
                terms.append(x)
    return terms


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.4, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.avgdl = sum(len(c.tokens) for c in chunks) / max(len(chunks), 1)
        df: Counter[str] = Counter()
        for c in chunks:
            df.update(set(c.tokens))
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self._tf = [Counter(c.tokens) for c in chunks]

    def search(self, query: str, k: int = 8) -> list[tuple[Chunk, float]]:
        """Top-k chunks for the question's content words. Empty when none of them occur
        anywhere in the corpus, which callers treat as 'not covered'."""
        q = query_terms(query)
        scored = []
        for c, tf in zip(self.chunks, self._tf):
            dl = len(c.tokens)
            s = 0.0
            for t in q:
                f = tf.get(t)
                if not f:
                    continue
                s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            if s > 0:
                scored.append((c, s))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:k]


# ---------------------------------------------------------------- hybrid (keyword + meaning)

# Calibrated on bge-small against the golden set:
#  - COVERED: if keyword search finds nothing, the best meaning match must reach this for the
#    question to count as covered at all. Answerable questions score >= 0.60 against their
#    best sentence; questions the corpus can't answer (HIPAA, SOC 2, ISO, support hours)
#    top out around 0.59.
#  - FLOOR: once a question is covered, meaning matches above this add context (paraphrases
#    such as "get out of the agreement" -> "Cancellation requires notice ..." score ~0.6).
DENSE_COVERED_SIMILARITY = float(os.environ.get("EVIDENCE_DENSE_COVERED_SIMILARITY", "0.60"))
DENSE_FLOOR_SIMILARITY = float(os.environ.get("EVIDENCE_DENSE_FLOOR_SIMILARITY", "0.45"))
RRF_K = 60  # standard reciprocal-rank-fusion constant


class HybridIndex:
    """BM25 and embedding similarity, merged with reciprocal rank fusion.

    Paraphrases ("terminate the agreement" -> "cancel ... notice") are found by meaning;
    exact terms and numbers by keywords. A question is 'not covered' only when no content
    word matches and its best meaning match is below DENSE_COVERED_SIMILARITY.
    """

    def __init__(self, chunks: list[Chunk], embedder, cache=None):
        from .embeddings import EmbeddingCache

        self.chunks = chunks
        self.bm25 = BM25(chunks)
        self.embedder = embedder
        cache = cache or EmbeddingCache(embedder)
        self.matrix = cache.vectors([c.text for c in chunks]) if chunks else np.zeros((0, 0), np.float32)
        self._pos = {c.chunk_id: i for i, c in enumerate(chunks)}

    def dense(self, query: str, k: int) -> list[tuple[int, float]]:
        """Top-k chunks by cosine similarity (best first), above the context floor."""
        if not len(self.chunks):
            return []
        sims = self.matrix @ self.embedder.embed_query(query)
        order = np.argsort(-sims)[:k]
        return [(int(i), float(sims[i])) for i in order if sims[i] >= DENSE_FLOOR_SIMILARITY]

    def search(self, query: str, k: int = 8) -> list[tuple[Chunk, float]]:
        depth = max(k * 4, 30)
        lexical = [(self._pos[c.chunk_id], s) for c, s in self.bm25.search(query, k=depth)]
        semantic = self.dense(query, depth)
        covered = bool(lexical) or (bool(semantic) and semantic[0][1] >= DENSE_COVERED_SIMILARITY)
        if not covered:
            return []
        fused: dict[int, float] = {}
        for ranked in (lexical, semantic):
            for rank, (i, _) in enumerate(ranked):
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + rank + 1)
        top = sorted(fused.items(), key=lambda x: x[1], reverse=True)[:k]
        return [(self.chunks[i], score) for i, score in top]


def build_index(chunks: list[Chunk] | None = None):
    """Hybrid index when local embeddings are available, keyword-only BM25 otherwise."""
    from .corpus import load_chunks
    from .embeddings import get_embedder

    chunks = load_chunks() if chunks is None else chunks
    embedder = get_embedder()
    return HybridIndex(chunks, embedder) if embedder else BM25(chunks)


def index_mode(index) -> str:
    return f"hybrid ({index.embedder.name})" if isinstance(index, HybridIndex) else "keyword"
