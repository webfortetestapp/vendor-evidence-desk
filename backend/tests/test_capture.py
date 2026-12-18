import json
import shutil
from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from evidence_desk import corpus as corpus_mod
from evidence_desk.capture import (
    CaptureError, capture, capture_all, extract_html, load_sources, read_changes, split_sentences,
)
from evidence_desk.corpus import load_pages

PRICING_V1 = """<html><head><title>Acme | Pricing</title><script>var x = "Buy now for USD 1.";</script></head>
<body>
  <nav><a href="/">Home</a> <a href="/pricing">Pricing</a> Sign up today for free access.</nav>
  <main>
    <h1>Acme Sign pricing</h1>
    <p>Basic costs USD 9 per user per month. Billed annually.</p>
    <ul><li>Pro costs USD 19 per user per month and includes SSO.</li>
        <li>API access is included on Pro with 5,000 calls per day.</li></ul>
    <table><tr><td>Data is hosted in the EU only.</td></tr></table>
  </main>
  <footer>Copyright 2026 Acme Inc. All rights reserved.</footer>
</body></html>"""

PRICING_V2 = PRICING_V1.replace("USD 19", "USD 22").replace(
    "<li>API access is included on Pro with 5,000 calls per day.</li>", "")


def pdf_with_text(text: str) -> bytes:
    """Smallest valid one-page PDF showing `text` (enough for pypdf to extract)."""
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


class Site:
    """Fake web server: url -> (status, content_type, body)."""

    def __init__(self):
        self.pages: dict[str, tuple[int, str, bytes]] = {}

    def set(self, url, body, content_type="text/html; charset=utf-8", status=200):
        self.pages[url] = (status, content_type, body.encode() if isinstance(body, str) else body)

    def client(self):
        def handler(request: httpx.Request):
            status, ctype, body = self.pages.get(str(request.url), (404, "text/plain", b"not found"))
            return httpx.Response(status, headers={"content-type": ctype}, content=body)
        return httpx.Client(transport=httpx.MockTransport(handler))


URL = "https://acme.example/pricing"


@pytest.fixture
def site():
    return Site()


def test_split_sentences_attaches_short_fragments_to_previous_sentence():
    assert split_sentences("Basic costs USD 9. Billed annually. Pro costs USD 19 per user.") == [
        "Basic costs USD 9. Billed annually.", "Pro costs USD 19 per user."]
    assert split_sentences("Pricing") == []  # a lone fragment is not a sentence


def test_extract_html_keeps_content_and_drops_chrome():
    title, sentences = extract_html(PRICING_V1)
    assert title == "Acme Sign pricing"
    assert "Basic costs USD 9 per user per month. Billed annually." in sentences
    assert "Pro costs USD 19 per user per month and includes SSO." in sentences
    assert "Data is hosted in the EU only." in sentences
    joined = " ".join(sentences)
    assert "Sign up today" not in joined and "Copyright" not in joined and "Buy now" not in joined


def test_first_capture_writes_corpus_page_and_registers_source(tmp_path, site):
    site.set(URL, PRICING_V1)
    r = capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client(), today=date(2026, 12, 1))
    assert r.first_capture and not r.changed and r.doc_id == "acme-sign_pricing"
    page = load_pages(tmp_path)[0]
    assert (page.vendor, page.doc_type, page.captured, page.source_url) == ("Acme Sign", "pricing", "2026-12-01", URL)
    assert "API access is included on Pro with 5,000 calls per day." in page.sentences
    assert load_sources(tmp_path) == [{"vendor": "Acme Sign", "doc_type": "pricing", "url": URL}]


def test_recapture_detects_changes_and_archives_previous_version(tmp_path, site):
    site.set(URL, PRICING_V1)
    capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client(), today=date(2026, 12, 1))
    site.set(URL, PRICING_V2)
    r = capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client(), today=date(2026, 12, 8))

    assert r.added == ["Pro costs USD 22 per user per month and includes SSO."]
    assert set(r.removed) == {"Pro costs USD 19 per user per month and includes SSO.",
                              "API access is included on Pro with 5,000 calls per day."}
    assert (tmp_path / "_history" / "acme-sign_pricing" / "2026-12-01.md").exists()
    assert load_pages(tmp_path)[0].captured == "2026-12-08"   # history isn't loaded as a page
    change = read_changes(tmp_path)[0]
    assert change["doc_id"] == "acme-sign_pricing" and change["captured"] == "2026-12-08"


def test_recapture_without_changes_refreshes_date_only(tmp_path, site):
    site.set(URL, PRICING_V1)
    capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client(), today=date(2026, 12, 1))
    r = capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client(), today=date(2026, 12, 8))
    assert not r.changed and load_pages(tmp_path)[0].captured == "2026-12-08"
    assert read_changes(tmp_path) == [] and not (tmp_path / "_history").exists()


def test_pdf_capture(tmp_path, site):
    site.set("https://acme.example/terms.pdf",
             pdf_with_text("Customers may cancel with 45 days written notice before renewal."),
             content_type="application/pdf")
    r = capture("https://acme.example/terms.pdf", "Acme Sign", "terms", corpus_dir=tmp_path, client=site.client())
    assert r.sentences == 1
    assert load_pages(tmp_path)[0].sentences == ["Customers may cancel with 45 days written notice before renewal."]


@pytest.mark.parametrize("setup,message", [
    (lambda s: s.set(URL, "<html><body><div id='app'></div></body></html>"), "No readable text"),
    (lambda s: s.set(URL, "blocked", status=403), "HTTP 403"),
])
def test_failed_capture_writes_nothing(tmp_path, site, setup, message):
    setup(site)
    with pytest.raises(CaptureError, match=message):
        capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client())
    assert list(tmp_path.iterdir()) == []


def test_rejects_non_http_urls_and_unknown_types(tmp_path):
    with pytest.raises(CaptureError, match="http"):
        capture("file:///etc/passwd", "Acme", "pricing", corpus_dir=tmp_path)
    with pytest.raises(CaptureError, match="doc_type"):
        capture(URL, "Acme", "brochure", corpus_dir=tmp_path)


def test_capture_all_continues_after_a_failure(tmp_path, site):
    site.set(URL, PRICING_V1)
    capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client())
    (tmp_path / "sources.json").write_text(json.dumps(
        load_sources(tmp_path) + [{"vendor": "Gone", "doc_type": "terms", "url": "https://gone.example/terms"}]))
    results = capture_all(tmp_path, client=site.client())
    assert [type(r).__name__ for _, r in results] == ["CaptureResult", "CaptureError"]


def test_api_picks_up_new_captures_without_restart(tmp_path, site, monkeypatch):
    from evidence_desk import api

    shutil.copytree(Path(corpus_mod.__file__).resolve().parent.parent / "corpus" / "ops", tmp_path, dirs_exist_ok=True)
    monkeypatch.setattr(corpus_mod, "CORPUS_DIR", tmp_path)
    with TestClient(api.app) as c:
        c.post("/api/auth/login", json={"email": "alex@example.com", "password": "ops-demo"})
        assert c.get("/api/health").json()["pages"] == 6
        assert c.get("/api/search", params={"q": "Acme"}).json() == []

        site.set(URL, PRICING_V1)
        capture(URL, "Acme Sign", "pricing", client=site.client(), today=date(2026, 12, 1))
        site.set(URL, PRICING_V2)
        capture(URL, "Acme Sign", "pricing", client=site.client(), today=date(2026, 12, 8))

        assert c.get("/api/health").json()["pages"] == 7
        hits = c.get("/api/search", params={"q": "Acme SSO"}).json()
        assert hits[0]["vendor"] == "Acme Sign" and "USD 22" in hits[0]["text"]
        changes = c.get("/api/changes").json()
        assert changes[0]["doc_id"] == "acme-sign_pricing" and changes[0]["added"]
        assert c.get("/api/sources").json()[0]["url"] == URL


def test_same_day_changes_keep_every_previous_version(tmp_path, site):
    day = date(2026, 12, 1)
    for body in (PRICING_V1, PRICING_V2, PRICING_V1):
        site.set(URL, body)
        capture(URL, "Acme Sign", "pricing", corpus_dir=tmp_path, client=site.client(), today=day)
    history = sorted(p.name for p in (tmp_path / "_history" / "acme-sign_pricing").iterdir())
    assert history == ["2026-12-01-2.md", "2026-12-01.md"]
    assert len(read_changes(tmp_path)) == 2


def test_demo_vendor_sites_match_captures_except_deliberate_changes(tmp_path):
    """Re-checking the bundled demo sites reports exactly the two changes built into them."""
    from evidence_desk.capture import capture_all

    repo = Path(corpus_mod.__file__).resolve().parent.parent.parent
    public = repo / "web" / "public"
    client = httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, text=(public / req.url.path.lstrip("/")).read_text(),
                                   headers={"content-type": "text/html"})))
    changed = set()
    for team in ("ops", "marketing"):
        shutil.copytree(repo / "backend" / "corpus" / team, tmp_path / team)
        for source, result in capture_all(tmp_path / team, client=client):
            assert not isinstance(result, Exception), result
            if result.changed:
                changed.add(result.doc_id)
    assert changed == {"quillstack_pricing", "tidewell-mail_terms"}
