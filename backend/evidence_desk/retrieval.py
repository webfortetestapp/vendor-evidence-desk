"""BM25 lexical retrieval. No vector DB needed at this corpus size."""

from __future__ import annotations

import math
from collections import Counter

from .corpus import Chunk, tokenize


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
        q = tokenize(query)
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
