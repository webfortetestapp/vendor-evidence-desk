from types import SimpleNamespace as NS

from evidence_desk import BM25, load_chunks, load_pages
from evidence_desk.answer import build_documents, parse_response


def test_corpus_loads_all_pages_with_metadata():
    pages = load_pages()
    assert {p.doc_id for p in pages} == {
        "northwind-sign_pricing", "northwind-sign_terms", "papertrail-pro_pricing",
        "papertrail-pro_terms", "quillstack_pricing", "quillstack_terms",
    }
    for p in pages:
        assert p.vendor and p.captured and p.source_url.startswith("https://")
        assert all(not s.startswith("#") for s in p.sentences)


def test_bm25_ranks_the_matching_sentence_first():
    hits = BM25(load_chunks()).search("price increase at renewal", k=3)
    assert hits[0][0].doc_id == "quillstack_terms"
    assert "7 percent" in hits[0][0].text


def test_build_documents_groups_by_page_and_keeps_metadata():
    hits = BM25(load_chunks()).search("uptime SLA service credits", k=8)
    docs, meta = build_documents(hits)
    assert len(docs) == len(meta) == len({h[0].doc_id for h in hits})
    assert all(d["citations"] == {"enabled": True} for d in docs)
    assert meta[0]["captured"] and meta[0]["vendor"]


def _text(text, cites=None):
    return NS(type="text", text=text, citations=cites)


def _cite(idx, quote):
    return NS(document_index=idx, document_title=f"doc {idx}", cited_text=quote)


def test_parse_response_numbers_citations_and_flags_uncited_numbers():
    meta = [{"doc_id": "a", "vendor": "A"}, {"doc_id": "b", "vendor": "B"}]
    content = [
        _text("A costs USD 10.", [_cite(0, "A costs USD 10 per user.")]),
        _text(" Also, "),
        _text("B costs USD 99.", None),
        _text(" B has an SLA.", [_cite(1, "B SLA 99.9 percent.")]),
    ]
    r = parse_response(content, meta)
    assert [c["id"] for c in r["citations"]] == [1, 2]
    assert r["citations"][1]["vendor"] == "B"
    assert r["unverified"] == ["B costs USD 99."]
    assert r["segments"][2]["unverified"] is True
    assert r["segments"][1]["unverified"] is False  # connective text without numbers is fine
    assert r["answer"].startswith("A costs USD 10.[1]")


# ---------------------------------------------------------------- retrieval hardening

from evidence_desk.retrieval import query_terms


def test_questions_about_uncovered_topics_retrieve_nothing():
    index = BM25(load_chunks())
    for q in ["Which vendor is HIPAA compliant?", "Is there a SOC 2 report?", "Which vendor?"]:
        assert index.search(q) == [], q


def test_stopwords_dropped_and_synonyms_expanded():
    terms = query_terms("Which vendor is the cheapest?")
    assert "which" not in terms and "vendor" not in terms
    assert {"cheapest", "cost", "pricing", "usd"} <= set(terms)
    hits = BM25(load_chunks()).search("Which vendor is cheapest?", k=3)
    assert all(h[0].doc_type == "pricing" for h in hits)


def test_plural_forms_match():
    hits = BM25(load_chunks()).search("service credit", k=3)
    assert any("service credits" in h[0].text for h in hits)
