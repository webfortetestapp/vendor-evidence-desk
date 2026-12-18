"""Generate the demo data: fictional vendor websites and the captured pages built from them.

    python scripts/make_demo_data.py

Writes, from the SPEC below:
  - web/public/demo-vendors/<vendor>/<doc_type>.html   mock vendor sites, served by the web app
  - backend/corpus/<team>/                              captured pages, change log, history

Captured pages are produced by the real capture pipeline (HTML -> sentences -> Markdown),
so a re-check of an unchanged mock page reports no change. Some mock pages are deliberately
different from what was captured ("live_changes"), so clicking Re-check in the demo finds a
real change. Every company here is fictional.
"""

from __future__ import annotations

import html
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from evidence_desk.capture import capture, slugify  # noqa: E402

CORPUS_ROOT = ROOT / "corpus"
SITE_DIR = ROOT.parent / "web" / "public" / "demo-vendors"
FETCH_BASE = "http://demo-site.local"

SPEC = [
    # ---------------------------------------------------------------- Operations: e-signature tools
    dict(team="ops", vendor="Northwind Sign", doc_type="pricing", title="Northwind Sign pricing", captured="2026-12-10",
         sentences=[
             "Starter plan costs USD 12 per user per month, billed annually. It includes 50 envelopes per user per month.",
             "Business plan costs USD 29 per user per month, billed annually, and adds templates, bulk send and an audit trail export.",
             "Monthly billing is available on both plans at a 20 percent premium.",
             "API access is only included on the Business plan, capped at 1,000 API calls per day.",
             "Data residency in Australia is available on Business for an extra USD 4 per user per month.",
         ]),
    dict(team="ops", vendor="Northwind Sign", doc_type="terms", title="Northwind Sign subscription terms", captured="2026-12-10",
         sentences=[
             "Annual subscriptions renew automatically unless cancelled 30 days before the renewal date.",
             "Customers may downgrade seats only at renewal. Seats can be added at any time and are prorated.",
             "Northwind Sign offers a 99.9 percent uptime SLA on the Business plan, with service credits of 10 percent of the monthly fee per breach.",
             "Customer data is deleted within 60 days of contract termination.",
         ]),
    dict(team="ops", vendor="PaperTrail Pro", doc_type="pricing", title="PaperTrail Pro pricing", captured="2026-12-12",
         sentences=[
             "Essentials costs USD 10 per user per month billed annually, with 25 envelopes per user per month.",
             "Professional costs USD 25 per user per month billed annually and includes API access with no daily cap, SSO and an audit log.",
             "Australian data residency is included on Professional at no extra cost.",
             "Nonprofits receive a 30 percent discount on any annual plan.",
         ],
         # An earlier capture had a smaller nonprofit discount: seeds the change history.
         # previous.replace maps today's wording -> the earlier wording.
         previous=dict(captured="2026-11-14", replace={"30 percent discount": "25 percent discount"})),
    dict(team="ops", vendor="PaperTrail Pro", doc_type="terms", title="PaperTrail Pro terms of service", captured="2026-12-12",
         sentences=[
             "Annual plans renew automatically. Cancellation requires notice 30 days before renewal.",
             "Professional plan includes a 99.95 percent uptime SLA with service credits up to 25 percent of the monthly fee.",
             "Seat reductions are allowed once per contract year, mid-term.",
             "Data is retained for 90 days after termination and then permanently deleted.",
         ]),
    dict(team="ops", vendor="Quillstack", doc_type="pricing", title="Quillstack pricing", captured="2026-12-11",
         sentences=[
             "Team plan costs USD 15 per user per month on annual billing, with unlimited envelopes.",
             "Scale plan costs USD 35 per user per month on annual billing and includes SSO, API access and custom branding.",
             "There is a minimum of 5 seats on the Scale plan.",
             "Quillstack does not currently offer Australian data residency; data is hosted in the US and EU.",
             "A 14-day free trial is available on the Team plan only.",
         ],
         # The live page has raised the Team price since it was captured: Re-check finds it.
         live_changes={"Team plan costs USD 15": "Team plan costs USD 17"}),
    dict(team="ops", vendor="Quillstack", doc_type="terms", title="Quillstack master subscription terms", captured="2026-12-11",
         sentences=[
             "Subscriptions renew for the same term unless either party gives 60 days written notice.",
             "Quillstack commits to 99.5 percent monthly uptime on all paid plans. No service credits are offered.",
             "Prices may increase by up to 7 percent at renewal with 45 days notice.",
             "Customer data is exported on request and deleted within 30 days of termination.",
         ]),

    # ---------------------------------------------------------------- Marketing: email marketing tools
    dict(team="marketing", vendor="Fernpost", doc_type="pricing", title="Fernpost pricing", captured="2026-12-09",
         sentences=[
             "Fernpost Starter costs USD 20 per month for up to 1,000 contacts, billed monthly.",
             "Fernpost Growth costs USD 60 per month for up to 10,000 contacts and adds automation workflows and A/B testing.",
             "Annual billing on any plan saves 15 percent.",
             "Additional contacts cost USD 8 per 1,000 per month above the plan limit.",
             "Dedicated sending IP addresses are available on Growth for USD 30 per month.",
         ],
         previous=dict(captured="2026-11-20", replace={"Growth costs USD 60": "Growth costs USD 55"})),
    dict(team="marketing", vendor="Fernpost", doc_type="terms", title="Fernpost terms of service", captured="2026-12-09",
         sentences=[
             "Monthly plans can be cancelled at any time and end at the close of the billing month.",
             "Annual plans renew automatically unless cancelled 30 days before renewal.",
             "Fernpost commits to 99.9 percent uptime for the campaign editor and sending API.",
             "Contact data is deleted within 30 days after an account is closed.",
         ]),
    dict(team="marketing", vendor="Fernpost", doc_type="security", title="Fernpost security and compliance", captured="2026-12-09",
         sentences=[
             "Fernpost holds a SOC 2 Type II report, available under NDA.",
             "All customer data is encrypted at rest with AES-256 and in transit with TLS 1.2 or higher.",
             "Data is hosted in the EU (Frankfurt) by default; US hosting is available on request.",
             "Single sign-on with SAML is available on the Growth plan.",
         ]),
    dict(team="marketing", vendor="Tidewell Mail", doc_type="pricing", title="Tidewell Mail pricing", captured="2026-12-14",
         sentences=[
             "Tidewell Essentials costs USD 15 per month for up to 500 contacts.",
             "Tidewell Pro costs USD 75 per month for up to 10,000 contacts, billed annually, and includes landing pages and SMS add-ons.",
             "Every plan includes unlimited email sends, capped at 12 times the contact limit per month.",
             "A free plan is available for up to 250 contacts with Tidewell branding on every email.",
         ]),
    dict(team="marketing", vendor="Tidewell Mail", doc_type="terms", title="Tidewell Mail subscription terms", captured="2026-12-14",
         sentences=[
             "Subscriptions renew automatically; cancellation requires 30 days notice before renewal.",
             "Tidewell may change prices with 30 days notice by email.",
             "No uptime SLA is offered on Essentials; Pro includes a 99.5 percent uptime commitment with service credits of 5 percent per breach.",
             "Data is retained for 60 days after cancellation to allow reactivation, then deleted.",
         ],
         live_changes={"cancellation requires 30 days notice": "cancellation requires 45 days notice"}),
    dict(team="marketing", vendor="Corvid Campaigns", doc_type="pricing", title="Corvid Campaigns pricing", captured="2026-12-15",
         sentences=[
             "Corvid Campaigns Team costs USD 49 per month for up to 5,000 contacts and three users.",
             "Corvid Campaigns Business costs USD 149 per month for up to 25,000 contacts, unlimited users and a dedicated account manager.",
             "Nonprofits receive a 20 percent discount on annual plans.",
             "A 30-day free trial is available on both plans without a credit card.",
         ]),
    # Captured long ago: answers that rely on it carry a "re-capture" warning.
    dict(team="marketing", vendor="Corvid Campaigns", doc_type="security", title="Corvid Campaigns security", captured="2026-07-20",
         sentences=[
             "Corvid Campaigns is ISO 27001 certified.",
             "Customer data is hosted in the US only.",
             "A data processing agreement is available on request for GDPR compliance.",
             "Two-factor authentication is available for all users and can be enforced on Business.",
         ]),
]

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{title}</title>
<style>
  body {{ font: 16px/1.6 system-ui, sans-serif; margin: 0; color: #1d2422; background: #fafaf7; }}
  header, footer {{ background: #fff; border-bottom: 1px solid #e5e5df; padding: 12px 24px; }}
  footer {{ border-top: 1px solid #e5e5df; border-bottom: 0; font-size: 13px; color: #6b716e; }}
  .demo {{ background: #fff6dc; color: #7a5b00; font-size: 13px; padding: 6px 24px; }}
  main {{ max-width: 720px; margin: 32px auto; padding: 0 24px; }}
  nav a {{ margin-right: 16px; color: #2f5d50; }}
</style>
</head>
<body>
<header>
  <div class="demo">Fictional vendor site used by the Vendor Evidence Desk demo. Not a real company.</div>
  <nav><strong>{vendor}</strong> &nbsp; {links}</nav>
</header>
<main>
  <h1>{title}</h1>
{body}
</main>
<footer>&copy; 2026 {vendor} (fictional). Demo content only.</footer>
</body>
</html>
"""


def apply(sentences: list[str], replace: dict[str, str]) -> list[str]:
    out = []
    for s in sentences:
        for old, new in replace.items():
            s = s.replace(old, new)
        out.append(s)
    return out


def render(page: dict, sentences: list[str], siblings: list[str]) -> str:
    slug = slugify(page["vendor"])
    links = " ".join(f'<a href="/demo-vendors/{slug}/{t}.html">{t.title()}</a>' for t in siblings)
    body = "\n".join(f"  <p>{html.escape(s)}</p>" for s in sentences)
    return PAGE_TEMPLATE.format(title=html.escape(page["title"]), vendor=html.escape(page["vendor"]),
                                links=links, body=body)


def main() -> None:
    for team in {p["team"] for p in SPEC}:
        shutil.rmtree(CORPUS_ROOT / team, ignore_errors=True)
    shutil.rmtree(SITE_DIR, ignore_errors=True)

    served: dict[str, str] = {}  # what the mock site returns right now, by path
    client = httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, text=served[req.url.path], headers={"content-type": "text/html"})))

    for page in SPEC:
        slug = slugify(page["vendor"])
        path = f"/demo-vendors/{slug}/{page['doc_type']}.html"
        siblings = [p["doc_type"] for p in SPEC if p["vendor"] == page["vendor"]]
        corpus_dir = CORPUS_ROOT / page["team"]
        kwargs = dict(corpus_dir=corpus_dir, client=client)

        if prev := page.get("previous"):
            # "replace" maps today's wording to the wording of the earlier capture.
            served[path] = render(page, apply(page["sentences"], prev["replace"]), siblings)
            capture(path, page["vendor"], page["doc_type"], today=date.fromisoformat(prev["captured"]), **kwargs)

        served[path] = render(page, page["sentences"], siblings)
        capture(path, page["vendor"], page["doc_type"], today=date.fromisoformat(page["captured"]), **kwargs)

        live = apply(page["sentences"], page.get("live_changes", {}))
        out = SITE_DIR / slug / f"{page['doc_type']}.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(page, live, siblings), encoding="utf-8")

    # Seeded changes happened on the capture date, not when this script ran.
    for team in {p["team"] for p in SPEC}:
        log = CORPUS_ROOT / team / "changes.jsonl"
        if log.exists():
            rows = [json.loads(l) for l in log.read_text().splitlines() if l.strip()]
            for r in rows:
                r["ts"] = f"{r['captured']}T09:00:00"
            log.write_text("".join(json.dumps(r) + "\n" for r in rows))

    print(f"{len(SPEC)} pages -> {CORPUS_ROOT.relative_to(ROOT.parent)} and {SITE_DIR.relative_to(ROOT.parent)}")


if __name__ == "__main__":
    main()
