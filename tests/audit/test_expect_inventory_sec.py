"""src/audit/expect.py, inventory.py and sec.py. Offline: the bucket and SEC are replaced by fakes."""
import hashlib

import pytest
import yaml

from src.audit import expect, inventory, sec
from src.audit.common import EXPECTATIONS_TEMPLATE

TEMPLATE = EXPECTATIONS_TEMPLATE.read_text()


def test_render_with_the_template_values_reproduces_the_template():
    old = yaml.safe_load(TEMPLATE)
    keys = ["filings_total", "filings_by_form", "periodic_total", "n_companies", "sgml_shell_docs", "source_used",
            "mdna_regression_total", "mdna_regression_by_ticker"]
    text, changed = expect.render(TEMPLATE, {k: old[k] for k in keys})
    assert text == TEMPLATE and changed == {}


def test_render_changes_only_the_derived_lines():
    old = yaml.safe_load(TEMPLATE)
    new = {"filings_total": old["filings_total"] + 64, "filings_by_form": {"10-K": 499, "10-Q": 1470, "8-K": 2154},
           "mdna_regression_by_ticker": {**old["mdna_regression_by_ticker"], "BRK.B": 1}}
    text, changed = expect.render(TEMPLATE, new)
    assert set(changed) == set(new)
    y = yaml.safe_load(text)
    assert {k: y[k] for k in new} == new and all(y[k] == v for k, v in old.items() if k not in new)
    diff = [(a, b) for a, b in zip(TEMPLATE.splitlines(), text.splitlines()) if a != b]
    assert len(diff) == 3 and len(text.splitlines()) == len(TEMPLATE.splitlines())
    assert 'filings_by_form: {"10-K": 499, "10-Q": 1470, "8-K": 2154}' in text and '"BRK.B": 1' in text
    with pytest.raises(KeyError):
        expect.render(TEMPLATE, {"not_a_key": 1})


def _rec(name, st=None, cik="0000000001", gen=1, **md):
    meta = {"cik": cik, "source_type": st, "ticker": "AAA", **md} if st else {"cik": cik, **md}
    return {"name": name, "size": 3, "generation": gen, "sha256": "s" + name[-1], "metadata": meta}


def test_select_filings_facts_and_problems():
    good = dict(accession="A-1", filing_date="2026-01-02", published_at="2026-01-02T12:00:00.000Z")
    recs = [
        _rec("raw/edgar/0000000001/A-2/x.htm", "10-Q", **{**good, "accession": "A-2"}),
        _rec("raw/edgar/0000000001/A-1/A-1.txt", "8-K-earnings", **good),
        _rec("raw/edgar/0000000001/A-3/x.htm", "10-K/A", **good),
        _rec("raw/edgar/0000000001/A-4/x.htm", "10-K", accession="A-4", filing_date="2026-01-02"),
        _rec("raw/edgar/0000000009/Z-1/z.txt", "8-K-2.02", cik="0000000009", **good),
        _rec("raw/edgar-xbrl/companyfacts/0000000001/2026-09-29.json", "companyfacts"),
        _rec("raw/edgar-xbrl/companyfacts/0000000001/2026-11-16.json", "companyfacts"),
        _rec("raw/edgar-index/submissions/0000000001/2026-09-29/CIK0000000001.json", "submissions"),
    ]
    filings, facts, problems = inventory.select(recs, ["0000000001"])
    assert [f["accession"] for f in filings] == ["A-1", "A-2"]          # object-name order, other CIKs left out
    assert filings[0]["form"] == "8-K" and filings[1]["form"] == "10-Q"
    assert facts["0000000001"]["name"].endswith("2026-11-16.json")     # the latest snapshot
    assert sorted(p["reason"] for p in problems) == ["missing_metadata:published_at", "unsupported_source_type:10-K/A"]


def test_select_index_pages():
    recs = [
        _rec("raw/edgar-index/filing-index/0000000001/A-2-index.htm", "filing-index", accession="A-2", filing_date="2026-01-02"),
        _rec("raw/edgar-index/filing-index/0000000001/A-3-index.htm", "submissions", accession="A-3"),
        _rec("raw/edgar-index/filing-index/0000000001/A-4-index.htm", "filing-index"),
        _rec("raw/edgar-index/filing-index/0000000001/A-2x-index.htm", "filing-index", accession="A-2"),
        _rec("raw/edgar-index/filing-index/0000000009/Z-1-index.htm", "filing-index", cik="0000000009", accession="Z-1"),
        _rec("raw/edgar/0000000001/A-2/x.htm", "10-Q", accession="A-2", filing_date="2026-01-02", published_at="x"),
    ]
    pages, problems = inventory.select_index_pages(recs, ["0000000001"])
    assert list(pages) == ["A-2"] and pages["A-2"]["name"].endswith("A-2-index.htm") and pages["A-2"]["filing_date"] == "2026-01-02"
    assert sorted((p["object"].rsplit("/", 1)[1], p["reason"]) for p in problems) == [
        ("A-2x-index.htm", "second_filing_index_page"), ("A-3-index.htm", "unusable_filing_index_page"),
        ("A-4-index.htm", "unusable_filing_index_page")]


def test_resolve_ciks_and_raw_digest(tmp_path):
    recs = [_rec("raw/edgar/0000000002/B/b"), _rec("raw/edgar/0000000001/A/a"), _rec("raw/kenfrench/x/y")]
    assert inventory.resolve_ciks("all", recs, tmp_path / "none.csv") == ["0000000001", "0000000002"]
    assert inventory.resolve_ciks("320193, 1", recs, tmp_path / "none.csv") == ["0000000001", "0000320193"]
    (tmp_path / "c.txt").write_text("# list\n320193\n")
    assert inventory.resolve_ciks(str(tmp_path / "c.txt"), recs, tmp_path / "none.csv") == ["0000320193"]
    (tmp_path / "u.csv").write_text("cik,included\n0000000005,true\n0000000006,false\n")
    assert inventory.resolve_ciks("universe", recs, tmp_path / "u.csv") == ["0000000005"]
    d = inventory.raw_digest(recs)
    want = hashlib.sha256(b"raw/edgar/0000000001/A/a|1|sa|3\nraw/edgar/0000000002/B/b|1|sb|3\n").hexdigest()
    assert d["digest_sha256_of_name_generation_sha256_size"] == want and d["objects"] == 2   # scripts/raw_digest.py formula


def test_raw_reader_uses_the_first_cache_with_the_right_size(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    (a / "raw").mkdir(parents=True)
    (b / "raw").mkdir(parents=True)
    (a / "raw" / "o").write_bytes(b"12")       # wrong size
    (b / "raw" / "o").write_bytes(b"123")
    r = inventory.RawReader([a, b], None)
    rec = {"name": "raw/o", "size": 3}
    assert r.local_path(rec) == b / "raw" / "o"
    assert r.missing([rec, {"name": "raw/p", "size": 1}]) == [{"name": "raw/p", "size": 1}]
    with pytest.raises(SystemExit):
        r.download([{"name": "raw/p", "size": 1}])   # offline: stop, never a silent skip


INDEX_HTML = """<div class="formGrouping"><div class="infoHead">Filing Date</div>
<div class="info">2026-10-07</div><div class="infoHead">Accepted</div>
<div class="info">2026-10-06 21:13:15</div></div>"""


class FakeClient:
    def __init__(self, pages):
        self.pages, self.n_requests = pages, 0

    def get(self, url):
        self.n_requests += 1
        if url not in self.pages:
            raise FileNotFoundError(url)
        return self.pages[url].encode()


def test_referee_parse_cache_and_fill(tmp_path):
    assert sec.parse_index(INDEX_HTML) == ("2026-10-06 21:13:15", "2026-10-07")
    assert sec.index_url("0000909832", "0000909832-26-000093") == \
        "https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/0000909832-26-000093-index.htm"
    cache = sec.RefereeCache(tmp_path / "c.csv")
    cache.put("B-1", "0000000002", "2020-01-01 08:00:00", "2020-01-01", "seed")
    fs = [{"cik": "0000909832", "accession": "0000909832-26-000093"}, {"cik": "0000000002", "accession": "B-1"},
          {"cik": "0000000003", "accession": "C-1"}]
    assert cache.fill(fs, None, "r") == ["0000909832-26-000093", "C-1"]      # offline: report, do not fetch
    client = FakeClient({sec.index_url("0000909832", "0000909832-26-000093"): INDEX_HTML})
    assert cache.fill(fs, client, "run1", log=lambda s: None) == ["C-1"] and client.n_requests == 2
    cache.save()
    again = sec.RefereeCache(tmp_path / "c.csv")
    assert list(again.rows) == ["0000909832-26-000093", "B-1"]              # saved sorted by accession
    assert again.get("0000909832-26-000093")["index_accepted_et"] == "2026-10-06 21:13:15" and again.get("C-1") is None


def test_sec_client_requires_a_contact():
    with pytest.raises(SystemExit):
        sec.SecClient("ClaimLedger")


def test_seed_from_audit_results(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("ticker,accession,source_type,filing_date,published_at,hdr_acceptance,index_accepted_ET,index_filing_date,url,error\n"
                 "AAL,A-1,10-K,2018-02-21,x,,2018-02-21 08:02:40,2018-02-21,https://www.sec.gov/Archives/edgar/data/6201/1/A-1-index.htm,\n"
                 "AAL,A-2,10-K,2018-02-21,x,,,,https://www.sec.gov/Archives/edgar/data/6201/2/A-2-index.htm,timeout\n")
    cache = sec.RefereeCache(tmp_path / "c.csv")
    assert sec.seed_from_audit(p, cache, "seed") == 1 and cache.get("A-1")["cik"] == "0000006201"
