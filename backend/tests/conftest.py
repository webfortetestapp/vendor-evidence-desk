import os
import sys
from pathlib import Path

# Unit tests are deterministic and offline: keyword retrieval only. Hybrid retrieval is
# tested with a fake embedder in test_hybrid.py; the real model is exercised by the evals.
os.environ.setdefault("EVIDENCE_EMBEDDINGS", "off")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
