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
        assert p.vendor and p.captured and p.source_url.startswith("/demo-vendors/")
        assert all(not s.startswith("#") for s in p.sentences)


def test_each_team_has_its_own_pages():
    from evidence_desk.corpus import get_corpus_dir
    ops = {p.vendor for p in load_pages(get_corpus_dir("ops"))}
    marketing = {p.vendor for p in load_pages(get_corpus_dir("marketing"))}
    assert ops == {"Northwind Sign", "PaperTrail Pro", "Quillstack"}
    assert marketing == {"Fernpost", "Tidewell Mail", "Corvid Campaigns"}


def test_team_ids_cannot_escape_the_corpus_folder():
    import pytest
    from evidence_desk.corpus import get_corpus_dir
    with pytest.raises(ValueError):
        get_corpus_dir("../etc")


def test_relative_source_urls_resolve_against_the_site(monkeypatch):
    from evidence_desk.capture import resolve_url
    monkeypatch.setenv("EVIDENCE_SITE_URL", "https://desk.example")
    assert resolve_url("/demo-vendors/a/pricing.html") == "https://desk.example/demo-vendors/a/pricing.html"
    assert resolve_url("https://vendor.example/p") == "https://vendor.example/p"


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
    assert r["segments"][1]["unverified"] is False  # short connective text is fine
    assert r["warnings"] == []
    assert r["answer"].startswith("A costs USD 10.[1]")


# ---------------------------------------------------------------- hardening

from datetime import date

from evidence_desk.answer import days_since, is_unverified_claim, stale_warnings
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


def test_unverified_claim_rules():
    assert is_unverified_claim("Others offer 100 percent.")                          # number
    assert is_unverified_claim("Quillstack is the best choice for most small teams.")  # long claim
    assert not is_unverified_claim(" and ")                                          # connective
    assert not is_unverified_claim("Here is how they compare:")                      # lead-in
    assert not is_unverified_claim("## Summary")                                     # heading
    assert not is_unverified_claim("HIPAA compliance is not covered in the provided documents.")
    assert not is_unverified_claim("The captured pages do not mention SOC 2, so check each vendor's security page.")


def test_days_since_and_stale_warnings():
    assert days_since("2026-01-01", today=date(2026, 1, 31)) == 30
    assert days_since("not-a-date") is None
    cites = [
        {"id": 1, "doc": "A terms", "doc_id": "a_terms", "vendor": "A", "doc_type": "terms",
         "captured": "2026-01-01", "days_old": 200, "stale": True},
        {"id": 2, "doc": "A terms", "doc_id": "a_terms", "vendor": "A", "doc_type": "terms",
         "captured": "2026-01-01", "days_old": 200, "stale": True},
        {"id": 3, "doc": "B pricing", "doc_id": "b_pricing", "days_old": 3, "stale": False},
    ]
    warnings = stale_warnings(cites)
    assert len(warnings) == 1 and "A terms was captured 200 days ago" in warnings[0]
