"""Demo mode: answer without an LLM by quoting the retrieved sentences, each cited.

Used when no ANTHROPIC_API_KEY is configured (or EVIDENCE_DEMO=1), so the app can be shown
without an API key. It speaks the same interface as the Anthropic client, so the rest of the
pipeline (citations, source cards, stale warnings, gap handling) runs unchanged. Nothing is
invented: every sentence in a demo answer is a verbatim quote from a captured page.
"""

from __future__ import annotations

import os
from types import SimpleNamespace as NS

DEMO_MODEL = "demo (no AI model; quotes only)"
MAX_QUOTES = 6
MAX_PER_PAGE = 2


def demo_enabled() -> bool:
    flag = os.environ.get("EVIDENCE_DEMO", "auto").lower()
    if flag in ("1", "true", "on"):
        return True
    if flag in ("0", "false", "off"):
        return False
    return not os.environ.get("ANTHROPIC_API_KEY")


class DemoClient:
    """Drop-in for anthropic.Anthropic() in answer(): client.beta.messages.create(...)."""

    def __init__(self):
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, *, messages, **_):
        docs = [b for b in messages[0]["content"] if b.get("type") == "document"]
        blocks = [NS(type="text", citations=None,
                     text="What the captured pages say, most relevant first:")]
        quoted = 0
        # Documents and the sentences within them arrive ordered by retrieval rank.
        for i, doc in enumerate(docs):
            if quoted >= MAX_QUOTES:
                break
            sentences = [s for s in doc["source"]["data"].split("\n") if s.strip()][:MAX_PER_PAGE]
            sentences = sentences[:MAX_QUOTES - quoted]
            title = doc["title"].split(" (captured")[0]
            blocks.append(NS(type="text", citations=None, text=f"\n\n{title}:"))
            for s in sentences:
                blocks.append(NS(type="text", text=f"\n{s}", citations=[
                    NS(document_index=i, document_title=doc["title"], cited_text=s)]))
                quoted += 1
        return NS(content=blocks, stop_reason="end_turn", model=DEMO_MODEL,
                  usage=NS(input_tokens=0, output_tokens=0))
