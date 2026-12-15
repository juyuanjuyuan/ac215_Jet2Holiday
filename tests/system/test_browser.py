"""M4-07.3 system test, second part: the React frontend (M4-06) in a real browser on the running sample stack (`make run`), with
Playwright driving headless Chromium. CI's `system` job installs Playwright, starts the stack and runs this file with SYSTEM_STACK=1.

The primary user flow as a visitor clicks through it: `/` is the home page (the ledger's size, a company search, a link per screen);
`/companies` opens a company's ledger (track record next to the peer base rate, never one company score), another company from the
picker, the metric filter, one claim, its detail page and the link back; the footer's disclaimer and versions match the API; the error
state and "Try again" when the API does not answer; an unknown claim and an unknown page. What the page shows is checked against the
API's own answer for the same request.

Selectors are the hooks the frontend keeps across its redesign (headings, the claim links `a.chip` and their accessible names,
`role="alert"`, `data-testid="versions"`; docs/worklog/emilyyyliuu/1129.md, Handoff), never layout classes or the ledger table.

Without SYSTEM_STACK=1 every test is skipped with that reason. Locally: `make run`, once
`uv run --no-project --with playwright==1.65.2 python -m playwright install chromium`, then `make system-test`. A failing test saves a
screenshot of the page to `reports/browser-<test>.png` (CI keeps `reports/` as an artifact).
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # only an error with SYSTEM_STACK=1, where the `browser` fixture says so
    sync_playwright = None

REPO = Path(__file__).resolve().parents[2]
API = os.environ.get("SYSTEM_API_URL", "http://localhost:9000").rstrip("/")
WEB = os.environ.get("SYSTEM_WEB_URL", "http://localhost:3000").rstrip("/")
TIMEOUT_MS = 15_000
OPEN_LABEL = "open · not yet reported"   # an open claim (indeterminate, not_yet_reported; the sample data: not_resolved), src/frontend/src/lib/format.ts
VERDICTS = ("fulfilled", "not fulfilled", "withdrawn", "indeterminate", "not scored", "not resolved", OPEN_LABEL)
CHIP_NAME = re.compile(r": (" + "|".join(VERDICTS) + r"), made public ")

pytestmark = pytest.mark.skipif(os.environ.get("SYSTEM_STACK") != "1",
                                reason="no running stack: start it with `make run`, then set SYSTEM_STACK=1 (CI's system job does both)")


def api(path: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(API + path, headers={"Accept": "application/json"}), timeout=30) as r:
        return json.loads(r.read())


@pytest.fixture(scope="module")
def browser():
    assert sync_playwright is not None, (
        "Playwright is not installed: run with `uv run --no-project --with pytest --with playwright==1.65.2 ...` (make system-test)")
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, request):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    context.set_default_timeout(TIMEOUT_MS)
    pg = context.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    yield pg
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.failed:
        out = REPO / "reports" / f"browser-{request.node.name}.png"
        out.parent.mkdir(exist_ok=True)
        pg.screenshot(path=str(out), full_page=True)
    context.close()
    assert not errors, f"uncaught errors in the page: {errors}"


@pytest.fixture(scope="module")
def companies() -> list[dict]:
    items = api("/v1/companies")["items"]
    assert len(items) >= 2, "the sample stack serves fewer than two companies"
    return items


def ledger_cik(page) -> str:
    m = re.search(r"/companies/(\d{10})$", page.url)
    assert m, f"not on a company ledger: {page.url}"
    return m.group(1)


def chips(page):
    return page.locator("a.chip")


def test_the_home_page_searches_companies_and_links_every_screen(page, companies):
    page.goto(WEB + "/")
    expect(page.get_by_role("heading", level=1)).to_contain_text("Did companies deliver on their guidance?")
    expect(page.get_by_role("list", name="The ledger")).to_contain_text(f"{len(companies):,}companies")
    explore = page.get_by_role("navigation", name="Explore")
    for name in ("Companies", "Live claim", "Calibration", "Ladder"):
        expect(explore.get_by_role("link", name=re.compile(name))).to_be_visible()
    one = next((c for c in companies if c["ticker"] == "AAPL"), None) or next(c for c in companies if c["ticker"])
    page.get_by_role("searchbox").fill(one["ticker"])
    cik = one["cik"]
    page.locator(f'a[href="/companies/{cik}"]').first.click()
    page.wait_for_url(re.compile(rf"/companies/{cik}$"))


def test_companies_opens_a_company_ledger_with_the_track_record_next_to_the_peer_rate(page, companies):
    page.goto(WEB + "/companies")
    page.wait_for_url(re.compile(r"/companies/\d{10}$"))
    cik = ledger_cik(page)
    served = {c["cik"]: c for c in companies}
    assert cik in served
    if any(c["ticker"] == "AAPL" for c in companies):                        # the default company when it is served
        assert served[cik]["ticker"] == "AAPL"
    expect(page.get_by_role("heading", level=1)).to_contain_text(served[cik]["ticker"] or cik)

    expect(page.get_by_role("heading", name="Track record by metric family and horizon")).to_have_count(1)   # for screen readers
    expect(page.get_by_text(re.compile(r"trust score|company score:|overall score", re.I))).to_have_count(0)
    ledger = api(f"/v1/companies/{cik}/ledger")
    if any(r["n_scored"] > 0 for r in ledger["rows"]):
        expect(page.get_by_text("Peer base rate").first).to_be_visible()
        top = max(ledger["rows"], key=lambda r: r["n_scored"])
        expect(page.get_by_text(f"n = {top['n_scored']}", exact=True).first).to_be_visible()

    expect(page.get_by_role("heading", name="Claims, newest first")).to_be_visible()
    expect(chips(page).first).to_be_visible()
    shown = api(f"/v1/companies/{cik}/claims?limit=500&scored=true")["n"]   # the page's default filter: scored claims only
    expect(chips(page)).to_have_count(shown)


def test_the_picker_and_the_metric_filter_load_what_the_api_serves(page, companies):
    page.goto(WEB + "/companies")
    page.wait_for_url(re.compile(r"/companies/\d{10}$"))
    first = ledger_cik(page)
    other = max((c for c in companies if c["cik"] != first), key=lambda c: c["n_claims"])

    page.locator("label", has_text="Company").locator("select").select_option(other["cik"])
    page.wait_for_url(re.compile(rf"/companies/{other['cik']}$"))
    expect(page.get_by_role("heading", level=1)).to_contain_text(other["ticker"] or other["cik"])

    page.locator("label", has_text="Scored claims only").locator("input").uncheck()
    page.locator("label", has_text="Metric family").locator("select").select_option("revenue")
    want = api(f"/v1/companies/{other['cik']}/claims?limit=500&metric=revenue")["n"]
    expect(chips(page)).to_have_count(want)
    if want:
        names = [n or "" for n in chips(page).evaluate_all("els => els.map(e => e.getAttribute('aria-label'))")]
        assert all(n.startswith("Revenue") and CHIP_NAME.search(n) for n in names), names[:5]


def test_a_claim_opens_its_detail_page_with_the_verdict_the_api_gives(page):
    page.goto(WEB + "/companies")
    page.wait_for_url(re.compile(r"/companies/\d{10}$"))
    cik = ledger_cik(page)
    chip = page.get_by_role("link", name=CHIP_NAME).first
    expect(chip).to_be_visible()
    label = chip.get_attribute("aria-label") or ""
    chip.click()
    page.wait_for_url(re.compile(r"/claims/[^/]+$"))
    claim_id = urllib.parse.unquote(page.url.rsplit("/claims/", 1)[1])
    item = api("/v1/claims/" + urllib.parse.quote(claim_id, safe=""))["item"]

    assert item["cik"] == cik
    v = item["verdict"]
    is_open = v["status"] == "not_resolved" or (v["status"] == "indeterminate" and v.get("reason") == "not_yet_reported")
    verdict = OPEN_LABEL if is_open else v["status"].replace("_", " ")
    assert f": {verdict}, made public " in label                             # the chip said the same verdict
    expect(page.get_by_role("heading", level=1)).to_contain_text(item["ticker"] or cik)
    expect(page.get_by_text(verdict, exact=True).first).to_be_visible()
    expect(page.get_by_role("heading", name="What was said")).to_be_visible()
    expect(page.get_by_role("heading", name="The claim, as extracted")).to_be_visible()
    if item["source"]["text"]:
        expect(page.locator("blockquote")).to_contain_text(item["source"]["text"][:40])
    if item["source"]["filing_url"]:
        expect(page.get_by_role("link", name="Open the filing on sec.gov")).to_have_attribute("href", item["source"]["filing_url"])
    expect(page.get_by_text(f"Claim id {claim_id}")).to_be_visible()

    page.get_by_role("link", name=re.compile(r"ledger$")).click()
    page.wait_for_url(re.compile(rf"/companies/{cik}$"))
    expect(page.get_by_role("heading", name="Claims, newest first")).to_be_visible()


def test_the_footer_shows_the_disclaimer_and_the_apis_versions(page):
    version = api("/v1/version")
    page.goto(WEB + "/")
    versions = page.get_by_test_id("versions")
    expect(versions).to_contain_text(f"code {version['code_commit']}")
    expect(versions).to_contain_text(f"data {version['data_version']}")
    expect(versions).to_contain_text(f"contract {version['contract_version']}")
    expect(page.get_by_text("Not investment advice").first).to_be_visible()
    expect(page.get_by_text("not an accusation of bad faith").first).to_be_visible()


def test_the_error_state_and_try_again_when_the_api_does_not_answer(page):
    failing = {"on": True}

    def ledger_route(route):
        if failing["on"]:
            route.fulfill(status=502, content_type="text/html", body="<html><body>502 Bad Gateway</body></html>")
        else:
            route.continue_()

    page.route(re.compile(r"/api/v1/companies/\d{10}/ledger$"), ledger_route)
    page.goto(WEB + "/companies")
    page.wait_for_url(re.compile(r"/companies/\d{10}$"))
    alert = page.get_by_role("alert").filter(has_text="the track record")
    expect(alert).to_contain_text("The API is not reachable.")
    expect(page.get_by_role("heading", name="Claims, newest first")).to_be_visible()   # the other views still load

    failing["on"] = False
    alert.get_by_role("button", name="Try again").click()
    expect(alert).to_have_count(0)
    expect(page.get_by_role("heading", name="Track record by metric family and horizon")).to_have_count(1)


def test_an_unknown_claim_and_an_unknown_page(page):
    page.goto(WEB + "/claims/" + urllib.parse.quote("no-such-claim#0", safe=""))
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("Could not load this claim")
    expect(alert.get_by_role("button", name="Try again")).to_be_visible()

    page.goto(WEB + "/no/such/page")
    expect(page.get_by_role("heading", name="Page not found")).to_be_visible()
    page.get_by_role("link", name="Go to the company ledger").click()
    page.wait_for_url(re.compile(r"/companies/\d{10}$"))
