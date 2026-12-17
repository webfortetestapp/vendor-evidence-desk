"""Local sentence embeddings for meaning-based search (no API key, nothing leaves the machine).

Uses fastembed's ONNX build of BAAI/bge-small-en-v1.5 (~70 MB, downloaded once into
.cache/models). Chunk vectors are cached on disk by text hash, so restarts and re-captures
only embed new sentences.

EVIDENCE_EMBEDDINGS=auto (default) uses the model when fastembed is installed and falls
back to keyword-only search otherwise; "off" disables it; "fastembed" requires it.
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Protocol

import numpy as np

from .corpus import WRITABLE_DIR

DEFAULT_MODEL = os.environ.get("EVIDENCE_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
CACHE_DIR = Path(os.environ.get("EVIDENCE_CACHE_DIR", WRITABLE_DIR / ".cache"))


class Embedder(Protocol):
    name: str

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


def _normalize(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


class FastEmbedder:
    def __init__(self, model: str = DEFAULT_MODEL, cache_dir: Path = CACHE_DIR):
        from fastembed import TextEmbedding

        self.name = model
        self._model = TextEmbedding(model, cache_dir=str(cache_dir / "models"))

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        return _normalize(np.array(list(self._model.embed(texts))))

    def embed_query(self, text: str) -> np.ndarray:
        # bge models expect a retrieval instruction on queries; query_embed adds it.
        return _normalize(np.array(list(self._model.query_embed([text])))[0])


class EmbeddingCache:
    """Disk cache of document vectors keyed by (model, text) hash."""

    def __init__(self, embedder: Embedder, cache_dir: Path = CACHE_DIR):
        self.embedder = embedder
        slug = "".join(ch if ch.isalnum() else "-" for ch in embedder.name)
        self.path = cache_dir / f"embeddings-{slug}.npz"
        self._vectors: dict[str, np.ndarray] = {}
        if self.path.exists():
            with np.load(self.path) as data:
                self._vectors = {k: data[k] for k in data.files}

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def vectors(self, texts: list[str]) -> np.ndarray:
        keys = [self.key(t) for t in texts]
        missing = [(k, t) for k, t in dict(zip(keys, texts)).items() if k not in self._vectors]
        if missing:
            new = self.embedder.embed_documents([t for _, t in missing])
            for (k, _), v in zip(missing, new):
                self._vectors[k] = v
            self._save()
        if not keys:
            return np.zeros((0, 0), dtype=np.float32)
        return np.stack([self._vectors[k] for k in keys])

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.stem + ".tmp.npz")
            np.savez(tmp, **self._vectors)
            tmp.replace(self.path)
        except OSError:
            pass  # the cache is an optimisation; vectors stay in memory


_embedder: Embedder | None = None
_embedder_loaded = False


def get_embedder() -> Embedder | None:
    """Shared embedder per process, or None when meaning-based search is unavailable/off."""
    global _embedder, _embedder_loaded
    if _embedder_loaded:
        return _embedder
    mode = os.environ.get("EVIDENCE_EMBEDDINGS", "auto").lower()
    if mode == "off":
        _embedder = None
    else:
        try:
            _embedder = FastEmbedder()
        except Exception as e:  # not installed, model download failed, runtime unsupported...
            if mode == "fastembed":
                raise
            if not isinstance(e, ImportError):
                logging.getLogger(__name__).warning("embeddings unavailable, using keyword search: %s", e)
            _embedder = None
    _embedder_loaded = True
    return _embedder
