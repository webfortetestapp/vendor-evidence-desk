"""BM25 lexical retrieval. No vector DB needed at this corpus size."""

from __future__ import annotations

import math
from collections import Counter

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
