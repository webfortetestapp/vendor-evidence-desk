"""Proofline (evidence_desk): cited RAG over captured vendor pricing and terms pages."""

from .answer import NoEvidenceError, answer
from .corpus import Chunk, Page, load_chunks, load_pages
from .retrieval import BM25

__all__ = ["BM25", "Chunk", "NoEvidenceError", "Page", "answer", "load_chunks", "load_pages"]
