"""Offline tests for scripts/d25_size_probe.py (D25 probe). No network: SEC and Wayback responses are inline fixtures."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("d25_size_probe", REPO / "scripts" / "d25_size_probe.py")
p = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p)


# ----------------------------------------------------------------------------------------------------------------------- parsing

@pytest.mark.parametrize("s,v", [("$659.17B", 659.17e9), ("$85.3M", 85.3e6), ("$1.5K", 1500.0), ("659170000000", 659170000000.0),
                                 ("n/a", None), ("", None), ("$0", None), ("garbage", None)])
def test_parse_market_cap(s, v):
    assert p.parse_market_cap(s) == (pytest.approx(v) if v else None)


def test_parse_nasdaq_list_2015_format():
    raw = ('﻿"Symbol","Name","LastSale","MarketCap","IPOyear","Sector","industry","Summary Quote",\n'
           '"AAPL","Apple Inc.","118.88","$659.17B","1980","Technology","Computer Manufacturing","http://x",\n'
           '"DKS","Dick&#39;s Sporting Goods Inc","35.1","$4.1B","n/a","Consumer Services","Retail","http://x",\n'
           '"QQQ","PowerShares QQQ Trust, Series 1","113.2","n/a","n/a","n/a","n/a","http://x",\n').encode()
    rows = p.parse_nasdaq_list(raw)
    assert [r["symbol"] for r in rows] == ["AAPL", "DKS", "QQQ"]
    assert rows[0]["market_cap_usd"] == pytest.approx(659.17e9)
    assert rows[1]["name"] == "Dick's Sporting Goods Inc"
    assert rows[2]["market_cap_usd"] is None


@pytest.mark.parametrize("symbol,name,dropped", [
    ("GOOGL", "Alphabet Inc.", False),            # 5th letter L is a real class share
    ("LBTYK", "Liberty Global plc", False),
    ("ZIONW", "Zions Bancorporation", True),      # warrant
    ("AGNCP", "American Capital Agency Corp", True),  # preferred
    ("ABCDU", "Some Acquisition Corp", True),     # unit
    ("BRK.B", "Berkshire", True),
    ("IBB", "iShares Nasdaq Biotechnology Index Fund", True),
    ("VNR", "Vanguard Natural Resources LLC", False),  # an operating company, not a Vanguard fund
    ("UTHR", "United Therapeutics Corporation", False),  # "United" is not "Units"
])
def test_security_exclusion(symbol, name, dropped):
    assert (p.security_exclusion(symbol, name) is not None) is dropped


def test_norm_name():
    assert p.norm_name("Comcast Corporation") == p.norm_name("COMCAST CORP") == "COMCAST"
    assert p.norm_name("Priceline Group Inc. (The)") == p.norm_name("PRICELINE GROUP INC.")
    assert p.norm_name("Express Scripts Holding Company") == "EXPRESS SCRIPTS HOLDING"
    assert p.norm_name("APPLE INC /CA/") == "APPLE"
    assert p.norm_name("Johnson & Johnson") == "JOHNSON AND JOHNSON"


def test_parse_name_file_and_ticker_map():
    names = p.parse_name_file(b"APPLE INC:0000320193:\nAPPLE INC /CA/:0000320193:\nACME CORP:0000000001:\nACME CORPORATION:0000000002:\nbad line\n")
    assert names["APPLE"] == {"0000320193"}
    assert names["ACME"] == {"0000000001", "0000000002"}
    tickers = p.parse_ticker_map(json.dumps({"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}}).encode())
    assert tickers == {"AAPL": "0000320193"}


def test_names_match_exact_fuzzy_and_ticker_reuse():
    sub = {"name": "Meta Platforms, Inc.", "former_names": ["FACEBOOK INC"]}
    assert p.names_match("Facebook, Inc.", sub) == "exact"
    assert p.names_match("Twenty-First Century Fox, Inc.", {"name": "Twenty First Century Fox Inc", "former_names": []}) == "exact"
    assert p.names_match("Wal-Mart Stores Inc", {"name": "Walmart Stores Inc", "former_names": []}) == "fuzzy"
    # ticker reuse: FOX now belongs to Fox Corp; the 2015 row is 21st Century Fox and must not match
    assert p.names_match("Twenty-First Century Fox, Inc.", {"name": "Fox Corp", "former_names": []}) is None


# --------------------------------------------------------------------------------------------------------------------- revenue

def fact(start, end, val, filed, accn="a"):
    return {"start": start, "end": end, "val": val, "filed": filed, "accn": accn}


def facts_doc(concept_facts):
    return {"facts": {"us-gaap": {c: {"units": {"USD": fs}} for c, fs in concept_facts.items()}}}


def test_first_reported_uses_earliest_filing_and_the_2015_cutoff():
    doc = facts_doc({"SalesRevenueNet": [
        fact("2014-01-01", "2014-03-31", 100, "2014-05-01", "x1"),
        fact("2014-01-01", "2014-03-31", 105, "2015-05-01", "x2"),   # restated later: ignored
        fact("2015-07-01", "2015-09-30", 130, "2015-11-01", "x3"),
        fact("2015-10-01", "2015-12-31", 140, "2016-02-20", "x4"),   # filed after 2015-12-31: not used
        fact("2014-01-01", "2014-12-31", 400, "2015-02-15", "x5"),
    ]})
    fr = p.first_reported(doc)["SalesRevenueNet"]
    assert fr[("Q", "2014-01-01", "2014-03-31")] == 100
    assert ("Q", "2015-10-01", "2015-12-31") not in fr
    assert fr[("FY", "2014-01-01", "2014-12-31")] == 400


def test_quarterly_series_derives_q4_and_keeps_one_concept():
    fr = {
        "Revenues": {("Q", "2014-01-01", "2014-03-31"): 1.0},
        "SalesRevenueNet": {
            ("Q", "2014-01-01", "2014-03-31"): 100, ("Q", "2014-04-01", "2014-06-30"): 110, ("Q", "2014-07-01", "2014-09-30"): 120,
            ("M9_YTD", "2014-01-01", "2014-09-30"): 330, ("FY", "2014-01-01", "2014-12-31"): 460,
        },
    }
    concept, series, n_derived = p.quarterly_series(fr)
    assert concept == "SalesRevenueNet"           # most quarterly periods wins over the higher-priority concept
    assert n_derived == 1 and series["2014-12-31"] == 130
    assert list(series) == sorted(series)


def test_quarterly_series_no_q4_when_quarter_fact_exists():
    fr = {"Revenues": {("Q", "2014-10-01", "2014-12-31"): 50, ("M9_YTD", "2014-01-01", "2014-09-30"): 150,
                       ("FY", "2014-01-01", "2014-12-31"): 200}}
    _, series, n_derived = p.quarterly_series(fr)
    assert n_derived == 0 and series == {"2014-12-31": 50}


def quarter_ends(y0, y1):
    return [f"{y}-{md}" for y in range(y0, y1 + 1) for md in ("03-31", "06-30", "09-30", "12-31")]


def test_growth_metrics_constant_growth():
    ends = quarter_ends(2011, 2015)
    series = {e: 100 * 1.1 ** (i / 4) for i, e in enumerate(ends)}   # 10 % a year, every quarter
    g = p.growth_metrics(series)
    assert g["n_yoy"] == 16                         # quarters ending 2012-03-31 .. 2015-12-31
    assert g["sd_yoy_pp"] == pytest.approx(0, abs=1e-9)
    assert g["persist_err_pp"] == pytest.approx(0, abs=1e-9)
    assert g["share_decline"] == 0


def test_growth_metrics_volatile_and_minimums():
    ends = quarter_ends(2014, 2015)
    series = dict(zip(ends, [100, 100, 100, 100, 120, 80, 120, 80]))  # 2015 growth +20, -20, +20, -20
    g = p.growth_metrics(series)
    assert g["n_yoy"] == 4
    assert g["share_decline"] == 0.5
    assert g["persist_err_pp"] == pytest.approx(40)
    assert g["sd_yoy_pp"] == pytest.approx(23.094, rel=1e-3)
    assert p.growth_metrics(dict(list(series.items())[:6]))["sd_yoy_pp"] is None   # 2 growth values < minimum 4


# ------------------------------------------------------------------------------------------------------------------ aggregation

def test_assign_quantiles_and_quantile_of():
    cs = [{"cik": f"{i:010d}", "market_cap_usd": float(m)} for i, m in enumerate([5, 1, 3, 2, 4, 6, 8, 7, 10, 9])]
    uppers = p.assign_quantiles(cs, 5)
    assert uppers == [2, 4, 6, 8, 10]
    assert {c["market_cap_usd"]: c["quantile"] for c in cs}[1.0] == 1
    assert {c["market_cap_usd"]: c["quantile"] for c in cs}[10.0] == 5
    assert p.quantile_of(2.5, uppers) == 2 and p.quantile_of(99, uppers) == 5


def test_spearman():
    assert p.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1)
    assert p.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1)
    assert p.spearman([1, 2], [1, 2]) is None


def test_submissions_paging_and_2016_counts():
    recent = {"filingDate": ["2017-02-01", "2016-11-01"], "form": ["10-K", "8-K"], "items": ["", "2.02,9.01"]}
    page = {"filingDate": ["2016-08-01", "2016-05-01", "2016-04-01", "2015-02-01"], "form": ["10-Q", "8-K", "8-K/A", "8-K"],
            "items": ["", "2.02", "2.02", "2.02"]}
    old = {"filingDate": ["2010-01-01"], "form": ["8-K"], "items": ["2.02"]}
    f = DictFetcher({
        p.SUBMISSIONS_URL.format(name="CIK0000000001.json"): {"name": "X", "stateOfIncorporation": "DE", "formerNames": [],
            "filings": {"recent": recent, "files": [
                {"name": "CIK0000000001-submissions-001.json", "filingFrom": "2015-01-01", "filingTo": "2016-10-01"},
                {"name": "CIK0000000001-submissions-002.json", "filingFrom": "2005-01-01", "filingTo": "2014-12-31"}]}},
        p.SUBMISSIONS_URL.format(name="CIK0000000001-submissions-001.json"): page,
        p.SUBMISSIONS_URL.format(name="CIK0000000001-submissions-002.json"): old,
    })
    s = p.load_submissions(f, "0000000001")
    assert p.filing_stats(s) == {"periodic_2016": True, "n_202_2016": 2}   # 8-K/A and the 2015 8-K do not count
    assert p.SUBMISSIONS_URL.format(name="CIK0000000001-submissions-002.json") not in f.calls   # page outside 2016 not fetched


# --------------------------------------------------------------------------------------------------------------------- end to end

def read_csv(path, key):
    with open(path, newline="") as f:
        return {r[key]: r for r in csv.DictReader(f)}


class DictFetcher:
    def __init__(self, docs):
        self.docs = {k: (v if isinstance(v, bytes) else json.dumps(v).encode()) for k, v in docs.items()}
        self.calls = []
        self.n_requests = 0
        self.n_cache = 0

    def get(self, url, user_agent=None):
        self.calls.append(url)
        if url not in self.docs:
            raise p.NotFound(url)
        return self.docs[url]


def company_docs(cik, name, state, growth_pattern, n202=4, periodic=True):
    recent = {"filingDate": [], "form": [], "items": []}
    if periodic:
        recent["filingDate"].append("2016-05-01"); recent["form"].append("10-Q"); recent["items"].append("")
    for i in range(n202):
        recent["filingDate"].append(f"2016-0{i + 1}-15"); recent["form"].append("8-K"); recent["items"].append("2.02")
    ends = quarter_ends(2011, 2015)
    qs = []
    v = 100.0
    for i, e in enumerate(ends):
        y, m, _ = map(int, e.split("-"))
        start = f"{y}-{m - 2:02d}-01"
        if i >= 4:
            v = qs[i - 4]["val"] * (1 + growth_pattern[i % len(growth_pattern)])
        qs.append(fact(start, e, v, f"{y}-{m + 1:02d}-15" if m < 12 else f"{y + 1}-02-15"))   # filed after the quarter ends
    return {
        p.SUBMISSIONS_URL.format(name=f"CIK{cik}.json"): {"name": name, "stateOfIncorporation": state, "formerNames": [],
                                                           "filings": {"recent": recent, "files": []}},
        p.FACTS_URL.format(cik=cik): facts_doc({"Revenues": qs}),
    }


@pytest.fixture
def fake_sec():
    rows = [("BIG", "Big Corp", "$500B"), ("BIGK", "Big Corp", "$480B"), ("MID", "Mid Inc", "$5B"), ("SMA", "Small Co", "$500M"),
            ("TIN", "Tiny Corp", "$80M"), ("FRN", "Foreign Ltd", "$2B"), ("GON", "Gone Inc", "$1B"), ("NOX", "Nobody Inc", "$3B"),
            ("ETFX", "PowerShares Something ETF", "$9B"), ("NAC", "No Cap Inc", "n/a")]
    csv_text = '"Symbol","Name","LastSale","MarketCap","IPOyear","Sector","industry","Summary Quote",\n' + "".join(
        f'"{s}","{n}","1","{m}","n/a","x","y","z",\n' for s, n, m in rows)
    docs = {p.NASDAQ_URLS[0]: csv_text.encode(),
            p.TICKERS_URL: {str(i): {"cik_str": c, "ticker": t, "title": ""} for i, (t, c) in enumerate(
                [("BIG", 1), ("BIGK", 1), ("MID", 2), ("SMA", 3), ("FRN", 5), ("GON", 6)])},
            p.NAMES_URL: b"TINY CORP:0000000004:\n"}
    docs.update(company_docs("0000000001", "BIG CORP", "DE", [0.05]))
    docs.update(company_docs("0000000002", "MID INC", "CA", [0.10, -0.05]))
    docs.update(company_docs("0000000003", "SMALL CO", "NY", [0.30, -0.20, 0.25, -0.15]))
    docs.update(company_docs("0000000004", "TINY CORP", "NV", [0.50, -0.40], n202=0))
    docs.update(company_docs("0000000005", "FOREIGN LTD", "E9", [0.05]))
    docs.update(company_docs("0000000006", "GONE INC", "DE", [0.05], periodic=False))
    return docs


def test_end_to_end_statuses_quantiles_and_determinism(fake_sec, tmp_path):
    meta = p.run(DictFetcher(fake_sec), tmp_path / "a", 2, {"0000000001", "0000000099"}, log=lambda m: None)
    assert meta["row_status_counts"] == {"eligible": 4, "no_10k_10q_in_2016": 1, "no_market_cap": 1, "not_us_incorporated": 1,
                                         "other_class": 1, "security_type": 1, "unmapped": 1}
    assert meta["eligible_companies"] == 4
    assert meta["current_50_eligible"] == 1 and meta["current_50_missing"] == ["0000000099"]
    comp = read_csv(tmp_path / "a" / "companies.csv", "cik")
    assert comp["0000000001"]["symbols"] == "BIG;BIGK"                # two classes, one company
    assert comp["0000000004"]["map_method"] == "name_match"
    assert {c["group"] for c in comp.values()} == {"sample_frame"}    # no certainty list, no floor
    summary = (tmp_path / "a" / "quantile_summary.csv").read_text().splitlines()
    assert len(summary) == 3                                          # header + 2 quantiles
    assert meta["spearman_log_mcap"]["sd_yoy_pp"] < 0                 # smaller companies are more volatile in this fixture
    # a second run over the same inputs writes byte-identical outputs
    p.run(DictFetcher(fake_sec), tmp_path / "b", 2, {"0000000001", "0000000099"}, log=lambda m: None)
    for name in ["frame_rows.csv", "companies.csv", "quantile_summary.csv", "band_summary.csv", "quantile_summary.md", "meta.json"]:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes(), name


def test_no_outcome_inputs_are_read(fake_sec, tmp_path):
    f = DictFetcher(fake_sec)
    p.run(f, tmp_path, 2, set(), log=lambda m: None)
    assert all(u.startswith(("https://www.sec.gov/", "https://data.sec.gov/", "https://web.archive.org/")) for u in f.calls)
    assert not any("labels" in u or "extractions" in u or "claimledger" in u for u in f.calls)


# -------------------------------------------------------------------------------------------------------------------- the fetcher

def test_fetcher_cache_404_marker_and_offline(tmp_path):
    f = p.Fetcher(tmp_path, user_agent=None, offline=True)
    url = "https://data.sec.gov/x.json"
    path = f._path(url)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{}")
    assert f.get(url) == b"{}" and f.n_requests == 0 and f.n_cache == 1
    missing = "https://data.sec.gov/missing.json"
    f._path(missing).parent.mkdir(parents=True, exist_ok=True)
    f._path(missing).with_suffix(".404").write_bytes(b"")
    with pytest.raises(p.NotFound):
        f.get(missing)
    with pytest.raises(SystemExit, match="--offline"):
        f.get("https://data.sec.gov/never.json")


def test_fetcher_refuses_without_contact_user_agent(tmp_path):
    with pytest.raises(SystemExit, match="SEC_USER_AGENT"):
        p.Fetcher(tmp_path, user_agent=None).get("https://data.sec.gov/y.json")


def test_cli_refuses_more_than_10_rps():
    with pytest.raises(SystemExit):
        p.main(["--max-rps", "11", "--offline"])


# ------------------------------------------------------------------------------------------- draft rule: frame CSV, R3 floor, R4 certainty

def test_band_labels_and_band_of():
    edges = [50e6, 300e6, 2e9]
    assert p.band_labels(edges) == ["< $50M", "$50M - $300M", "$300M - $2B", ">= $2B"]
    assert p.band_of(49e6, edges) == "< $50M"
    assert p.band_of(300e6, edges) == "$300M - $2B"      # lower edge is inclusive
    assert p.band_of(5e9, edges) == ">= $2B"


def test_load_frame_csv_checks_columns_and_ids(tmp_path):
    good = tmp_path / "f.csv"
    good.write_text("id,name,market_cap_usd,cik,ticker\n10107,Big Corp,5e11,1,big\n20001,Mid Inc,5000000000,,\n")
    rows, sha = p.load_frame_csv(good)
    assert rows[0] == {"id": "10107", "symbol": "BIG", "name": "Big Corp", "market_cap_usd": 5e11, "frame_cik": "0000000001"}
    assert rows[1]["frame_cik"] == "" and rows[1]["market_cap_usd"] == 5e9 and len(sha) == 64
    assert [p._frame_number(x) for x in ["5.0E+11", "$1.5B", "0", "-3", "", "nan", "inf"]] == [5e11, 1.5e9, None, None, None, None, None]
    bad = tmp_path / "b.csv"
    bad.write_text("id,name\n1,x\n")
    with pytest.raises(SystemExit, match="lacks columns"):
        p.load_frame_csv(bad)
    dup = tmp_path / "d.csv"
    dup.write_text("id,name,market_cap_usd\n1,x,5e9\n1,y,6e9\n")
    with pytest.raises(SystemExit, match="unique"):
        p.load_frame_csv(dup)


def test_frame_csv_with_certainty_floor_and_bands(fake_sec, tmp_path):
    frame = tmp_path / "frame.csv"
    frame.write_text("id,name,market_cap_usd,cik\n"
                     "1,Big Corp,500000000000,1\n2,Mid Inc,5000000000,2\n3,Small Co,500000000,3\n4,Tiny Corp,80000000,4\n"
                     "5,Foreign Ltd,2000000000,5\n6,Gone Inc,1000000000,6\n")
    docs = {k: v for k, v in fake_sec.items() if k not in {p.NASDAQ_URLS[0], p.TICKERS_URL, p.NAMES_URL}}
    f = DictFetcher(docs)
    meta = p.run(f, tmp_path / "out", 2, {"0000000001"}, log=lambda m: None, frame_csv=frame, certainty={"0000000001"},
                 min_mcap=3e8, bands=[50e6, 300e6, 2e9, 10e9])
    assert p.TICKERS_URL not in f.calls and p.NAMES_URL not in f.calls and not any("web.archive.org" in u for u in f.calls)
    assert meta["frame_source"] == "frame_csv"
    assert meta["eligible_by_group"] == {"below_floor": 1, "certainty": 1, "sample_frame": 2}
    comp = read_csv(tmp_path / "out" / "companies.csv", "cik")
    assert comp["0000000001"]["group"] == "certainty" and comp["0000000001"]["quantile"] == ""
    assert comp["0000000004"]["group"] == "below_floor" and comp["0000000004"]["quantile"] == ""
    assert (comp["0000000003"]["quantile"], comp["0000000002"]["quantile"]) == ("1", "2")
    assert all(c["map_method"] == "frame_cik" for c in comp.values())
    bands = read_csv(tmp_path / "out" / "band_summary.csv", "group")
    assert bands["$50M - $300M"]["eligible"] == "1"                 # the company below the floor is still reported
    assert bands["certainty stratum"]["eligible"] == "1"
    assert bands[">= $10B"]["eligible"] == "0"                      # the 500B company is in the certainty row, not in a band
    md = (tmp_path / "out" / "quantile_summary.md").read_text()
    assert "certainty stratum of 1 companies excluded" in md and "Fixed market-cap bands" in md
