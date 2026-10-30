"""Offline tests for src/ingest/ingest_market.py (ADR-0003). No network, no GCS, no WRDS: fakes stand in for all three."""
import csv
import datetime as dt
import decimal
import io
import json
import zipfile
from types import SimpleNamespace

import pytest

import ingest_market as im
from ingest_edgar import FETCHER_VERSION, RawStore

D = dt.date


def make_zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


# --------------------------------------------------------------------------- config and universe
def test_config_identifiers_and_files():
    cfg = im.load_config()
    c = cfg["crsp"]
    for name in [c["schema"], c["link"]["schema"], c["link"]["table"], c["link"]["company_schema"], c["link"]["company_table"],
                 *c["daily"].values(), *c["secinfo"].values(), *c["delist"].values(), *c["probe_schemas"]]:
        assert im.ident(name) == name
    files = [f["file"] for f in cfg["kenfrench"]["files"]]
    assert len(files) == 6 and len(set(files)) == 6
    assert {f["dataset"] for f in cfg["kenfrench"]["files"]} == {"siccodes", "factors-daily"}
    assert cfg["window_start"] < cfg["claim_window_start"]


@pytest.mark.parametrize("bad", ["dsf; drop table x", "Crsp", "a.b", "", "1abc"])
def test_ident_rejects_non_identifiers(bad):
    with pytest.raises(ValueError):
        im.ident(bad)


def test_load_universe_is_the_50_included_companies():
    u = im.load_universe()
    assert len(u) == 50 and len({x["cik10"] for x in u}) == 50
    assert all(len(x["cik10"]) == 10 and x["cik10"].isdigit() for x in u)
    by = {x["ticker_2015"]: x for x in u}
    assert by["GOOG"]["tickers_2015"] == {"GOOG", "GOOGL"}
    assert by["FOXA"]["tickers_2015"] == {"FOXA", "FOX"}
    assert by["AAPL"]["tickers_2015"] == {"AAPL"}


def test_load_universe_reads_the_d25_list(tmp_path):
    # data/universe/d25/added.csv has no `included` or `other_classes`: every row is included, with its one 2015 ticker
    p = tmp_path / "added.csv"
    p.write_text("cik,ticker_2015,name,ff12,primary_exchange,permno,inclusion_prob\n"
                 "0001327811,WDAY,WORKDAY INC,BusEq,NYSE,13628,0.0756\n0000000042,XYZ,X CORP,Money,Nasdaq,11111,0.1050\n")
    u = im.load_universe(p)
    assert [x["cik10"] for x in u] == ["0001327811", "0000000042"]
    assert u[0]["tickers_2015"] == {"WDAY"} and u[1]["ticker_2015"] == "XYZ"


def test_crsp_fetch_names_the_links_snapshot_after_the_links_file(tmp_path, fake_client, monkeypatch):
    monkeypatch.chdir(tmp_path)
    universe = tmp_path / "added.csv"
    universe.write_text("cik,ticker_2015\n0000320193,AAPL\n")
    links_path = tmp_path / "crsp_links_d25.csv"
    links_path.write_bytes(im.links_csv([{"cik10": "0000320193", "ticker_2015": "AAPL", "permno": "14593", "status": "ok", "reviewed": "yes"}]))
    monkeypatch.setattr(im, "RawStore", lambda *a, **k: RawStore(*a, client=fake_client, **k))
    monkeypatch.setattr(im, "utc_today", lambda: "2026-10-30")
    monkeypatch.setattr(im, "wrds_connect", lambda cfg, user: FakeConn())
    args = SimpleNamespace(bucket="claimledger", dry_run=False, wrds_user="u", universe=str(universe), links=str(links_path), func=None)
    im.cmd_crsp_fetch(args, im.load_config())
    objs = fake_client.the_bucket.objects
    assert "raw/crsp/_links/2026-10-30/crsp_links_d25.csv" in objs
    assert not any(k.endswith("/crsp_links.csv") for k in objs)


# --------------------------------------------------------------------------- serialisation
def test_rows_to_csv_formats_values_deterministically():
    cols = ["permno", "dlycaldt", "dlyprc", "dlyret", "flag", "note"]
    rows = [(14593, D(2016, 1, 4), decimal.Decimal("105.35"), 0.1 + 0.2, None, "a,b"),
            (14593, D(2016, 1, 5), decimal.Decimal("1E+2"), -0.025, True, "")]
    out = im.rows_to_csv(cols, rows)
    assert out == im.rows_to_csv(cols, list(rows))
    assert out.decode().splitlines() == [
        "permno,dlycaldt,dlyprc,dlyret,flag,note",
        '14593,2016-01-04,105.35,0.30000000000000004,,"a,b"',
        "14593,2016-01-05,100,-0.025,True,",
    ]


def test_zip_members_validates():
    assert im.zip_members(make_zip({"Siccodes12.txt": b"1 NoDur"})) == ["Siccodes12.txt"]
    with pytest.raises(ValueError):
        im.zip_members(b"<html>rate limited</html>")
    with pytest.raises(ValueError):
        im.zip_members(make_zip({}))


# --------------------------------------------------------------------------- raw store and snapshots
def test_rawstore_create_only_and_fetcher_label(fake_client):
    st = RawStore("gs://claimledger", client=fake_client, fetcher="market-v0.1")
    assert st.put("x/a.csv", b"1", "text/csv", {"source_type": "t"}) == "created"
    assert st.put("x/a.csv", b"1", "text/csv", {"source_type": "t"}) == "exists"
    assert st.put("x/a.csv", b"2", "text/csv", {"source_type": "t"}) == "conflict"
    assert st.put("x/a.csv", b"2", "text/csv", {"source_type": "t"}, snapshot=True) == "snapshot_kept_first"
    blob = fake_client.the_bucket.objects["raw/x/a.csv"]
    assert blob.data == b"1" and blob.metadata["fetcher"] == "market-v0.1" and blob.metadata["sha256"]
    assert RawStore("claimledger", client=fake_client).fetcher == FETCHER_VERSION  # ingest_edgar default unchanged


def test_put_snapshot_skips_unchanged_and_dates_new_content(fake_client):
    st = RawStore("claimledger", client=fake_client, fetcher="market-v0.1")
    put = lambda day, data: im.put_snapshot(st, "kenfrench/siccodes", "S12.zip", day, data, "application/zip", {"source_type": "k"})
    assert put("2026-10-09", b"A") == "created"
    assert put("2026-10-09", b"A") == "exists"
    assert put("2026-10-10", b"A") == "unchanged:kenfrench/siccodes/2026-10-09/S12.zip"
    assert put("2026-10-11", b"B") == "created"
    assert put("2026-10-12", b"A") == "created"  # compared with the latest snapshot (B), not any earlier one
    assert sorted(fake_client.the_bucket.objects) == [f"raw/kenfrench/siccodes/{d}/S12.zip" for d in ("2026-10-09", "2026-10-11", "2026-10-12")]


def test_cmd_kenfrench_end_to_end(fake_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(im, "RawStore", lambda *a, **k: RawStore(*a, client=fake_client, **k))
    monkeypatch.setattr(im, "utc_today", lambda: "2026-10-09")
    bodies = {}

    def fake_get(url):
        name = url.rsplit("/", 1)[1]
        bodies[name] = make_zip({name.replace(".zip", ".txt"): name.encode()})
        return SimpleNamespace(content=bodies[name], headers={"Last-Modified": "Fri, 25 Sep 2026 21:55:02 GMT"})

    monkeypatch.setattr(im, "http_get", fake_get)
    cfg = im.load_config()
    args = SimpleNamespace(bucket="claimledger", dry_run=False, func=None)
    assert im.cmd_kenfrench(args, cfg) == 0
    objs = fake_client.the_bucket.objects
    raw = sorted(n for n in objs if n.startswith("raw/"))
    assert raw == sorted(f"raw/kenfrench/{f['dataset']}/2026-10-09/{f['file']}" for f in cfg["kenfrench"]["files"])
    md = objs["raw/kenfrench/siccodes/2026-10-09/Siccodes12.zip"].metadata
    for k in ("source_type", "source_url", "license", "sha256", "retrieved_at", "fetcher", "http_last_modified", "zip_members"):
        assert md[k], k
    assert md["source_type"] == "kenfrench-siccodes" and md["fetcher"] == im.FETCHER_VERSION
    runs = [n for n in objs if n.startswith("runs/run_report_market_")]
    assert len(runs) == 1 and json.loads(objs[runs[0]].data)["stats"] == {"created": 6}
    # rerun on the same day: nothing new is written
    assert im.cmd_kenfrench(args, cfg) == 0
    assert sorted(n for n in objs if n.startswith("raw/")) == raw


def test_cmd_kenfrench_dry_run_writes_nothing(fake_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(im, "RawStore", lambda *a, **k: RawStore(*a, client=fake_client, **k))
    monkeypatch.setattr(im, "http_get", lambda url: SimpleNamespace(content=make_zip({"a.txt": b"x"}), headers={}))
    assert im.cmd_kenfrench(SimpleNamespace(bucket="claimledger", dry_run=True, func=None), im.load_config()) == 0
    assert fake_client.the_bucket.objects == {}


# --------------------------------------------------------------------------- CIK -> PERMNO links
GOOG = {"cik10": "0001652044", "ticker_2015": "GOOG", "tickers_2015": {"GOOG", "GOOGL"}}


def link(permno, start, end, prim="P", gvkey="160329", permco=45483):
    return {"gvkey": gvkey, "lpermno": permno, "lpermco": permco, "linkprim": prim, "linkdt": start, "linkenddt": end}


def sec(start, end, ticker, name="X", sic=7370):
    return {"start": start, "end": end, "ticker": ticker, "name": name, "sic": sic}


def test_select_links_keeps_all_share_classes_and_merges_link_periods():
    links = [link(90319, D(2004, 8, 19), D(2015, 10, 1)), link(90319, D(2015, 10, 2), None),
             link(14542, D(2014, 4, 3), None, prim="J"),
             link(11111, D(2001, 1, 1), D(2010, 12, 31))]  # ended before the claim window: dropped
    secinfo = {90319: [sec(D(2004, 8, 19), D(2015, 10, 1), "GOOG"), sec(D(2015, 10, 2), None, "GOOGL", "ALPHABET INC")],
               14542: [sec(D(2014, 4, 3), None, "GOOG", "ALPHABET INC")]}
    rows = im.select_links(GOOG, links, secinfo, D(2016, 1, 1))
    assert [r["permno"] for r in rows] == ["14542", "90319"]
    r = {x["permno"]: x for x in rows}
    assert r["90319"]["link_start"] == "2004-08-19" and r["90319"]["link_end"] == ""
    assert r["90319"]["crsp_ticker_2015_12_31"] == "GOOGL" and r["90319"]["status"] == "ok"
    assert r["14542"]["primary"] == "false" and r["90319"]["primary"] == "true"
    assert all(x["reviewed"] == "" for x in rows) and set(rows[0]) == set(im.LINK_COLUMNS)


def test_select_links_flags_what_needs_review():
    fox = {"cik10": "0001308161", "ticker_2015": "FOXA", "tickers_2015": {"FOXA", "FOX"}}
    rows = im.select_links(fox, [link(1, D(2013, 1, 1), D(2019, 3, 19)), link(2, D(2017, 1, 1), None)],
                           {1: [sec(D(2013, 1, 1), D(2019, 3, 19), "TFCF")], 2: [sec(D(2017, 1, 1), None, "FOXA")]}, D(2016, 1, 1))
    assert {r["permno"]: r["status"] for r in rows} == {"1": "ticker_mismatch", "2": "no_secinfo_at_asof"}
    assert {r["permno"]: r["link_end"] for r in rows} == {"1": "2019-03-19", "2": ""}
    none = im.select_links(fox, [], {}, D(2016, 1, 1))
    assert len(none) == 1 and none[0]["status"] == "no_link" and none[0]["permno"] == ""


def test_select_links_preserves_gaps_and_segment_metadata():
    links = [link(90319, D(2004, 8, 19), D(2014, 12, 31)),
             link(90319, D(2020, 1, 1), None, prim="J", gvkey="999999")]
    secinfo = {90319: [sec(D(2004, 8, 19), None, "GOOGL")]}
    rows = im.select_links(GOOG, links, secinfo, D(2016, 1, 1))
    assert [(r["link_start"], r["link_end"], r["gvkey"], r["primary"]) for r in rows] == [
        ("2004-08-19", "2014-12-31", "160329", "true"),
        ("2020-01-01", "", "999999", "false"),
    ]
    assert rows == im.select_links(GOOG, list(reversed(links)), secinfo, D(2016, 1, 1))


@pytest.mark.parametrize("periods,expected", [
    ([(D(2015, 1, 1), D(2017, 1, 1)), (D(2016, 1, 1), D(2019, 1, 1))], [("2015-01-01", "2019-01-01")]),
    ([(D(2015, 1, 1), D(2019, 1, 1)), (D(2016, 1, 1), D(2017, 1, 1))], [("2015-01-01", "2019-01-01")]),
    ([(D(2015, 1, 1), D(2016, 12, 31)), (D(2017, 1, 1), None)], [("2015-01-01", "")]),
    ([(D(2015, 1, 1), D(2016, 12, 31)), (D(2017, 1, 2), None)], [("2015-01-01", "2016-12-31"), ("2017-01-02", "")]),
    ([(None, D(2016, 12, 31)), (D(2016, 1, 1), None)], [("", "")]),
    ([(D(2015, 1, 1), D.max), (D.max, D.max)], [("2015-01-01", "9999-12-31")]),
])
def test_select_links_interval_boundaries(periods, expected):
    links = [link(90319, start, end) for start, end in periods]
    rows = im.select_links(GOOG, list(reversed(links)), {90319: [sec(None, None, "GOOGL")]}, D(2016, 1, 1))
    assert [(r["link_start"], r["link_end"]) for r in rows] == expected


def interval_rows():
    base = im._blank_link(GOOG) | {"permno": "90319", "status": "ok"}
    return [base | {"link_start": "2004-08-19", "link_end": "2016-12-31"},
            base | {"link_start": "2020-01-01", "link_end": ""}]


def test_merge_reviews_keeps_each_interval_review_separately():
    new = interval_rows()
    old = [new[0] | {"reviewed": "yes", "review_note": "first interval checked"},
           new[1] | {"reviewed": "no", "review_note": "later interval excluded"}]
    merged = im.merge_reviews(new, list(reversed(old)))
    assert [(r["reviewed"], r["review_note"]) for r in merged] == [
        ("yes", "first interval checked"), ("no", "later interval excluded")]
    changed = [new[0] | {"link_end": "2017-01-01"}, new[1]]
    merged = im.merge_reviews(changed, old)
    assert [r["reviewed"] for r in merged] == ["", "no"]
    broad_old = [new[0] | {"link_end": "", "reviewed": "yes", "review_note": "old collapsed interval"}]
    assert all(r["reviewed"] == "" for r in im.merge_reviews(new, broad_old))


def test_links_csv_orders_and_round_trips_disjoint_intervals(tmp_path):
    rows = interval_rows()
    assert im.links_csv(rows) == im.links_csv(list(reversed(rows)))
    path = tmp_path / "links.csv"
    path.write_bytes(im.links_csv(rows))
    assert im.read_links(path) == rows


def test_merge_reviews_keeps_review_only_for_unchanged_links():
    new = im.select_links(GOOG, [link(90319, D(2004, 8, 19), None)], {90319: [sec(D(2004, 8, 19), None, "GOOGL")]}, D(2016, 1, 1))
    old = [dict(new[0], reviewed="yes", review_note="checked")]
    assert im.merge_reviews(new, old)[0]["reviewed"] == "yes"
    changed = [dict(new[0], link_end="2020-01-01")]
    assert im.merge_reviews(changed, old)[0]["reviewed"] == ""


def test_review_problems_gate():
    u = [GOOG, {"cik10": "0000320193", "ticker_2015": "AAPL", "tickers_2015": {"AAPL"}}]
    rows = [{"cik10": GOOG["cik10"], "permno": "90319", "status": "ok", "reviewed": "yes", "review_note": ""},
            {"cik10": GOOG["cik10"], "permno": "14542", "status": "ticker_mismatch", "reviewed": "yes", "review_note": ""},
            {"cik10": "0000320193", "permno": "14593", "status": "ok", "reviewed": "", "review_note": ""}]
    probs = im.review_problems(rows, u)
    assert any("14542" in p and "review_note" in p for p in probs)
    assert any("AAPL" in p for p in probs)
    rows[1]["review_note"] = "class C, ticker GOOG since 2015-10"
    rows[2]["reviewed"] = "yes"
    assert im.review_problems(rows, u) == []
    rows[2]["reviewed"] = "Y"
    assert im.review_problems(rows, u)


def test_links_csv_round_trip(tmp_path):
    rows = im.select_links(GOOG, [link(90319, D(2004, 8, 19), None), link(14542, D(2014, 4, 3), None)],
                           {90319: [sec(D(2004, 8, 19), None, "GOOGL")], 14542: [sec(D(2014, 4, 3), None, "GOOG")]}, D(2016, 1, 1))
    p = tmp_path / "links.csv"
    p.write_bytes(im.links_csv(rows))
    back = im.read_links(p)
    assert [r["permno"] for r in back] == ["14542", "90319"] and im.links_csv(back) == p.read_bytes()


# --------------------------------------------------------------------------- crsp-fetch against a fake WRDS
class FakeCursor:
    def __init__(self, conn):
        self.conn, self.description, self._rows = conn, None, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        self.conn.sql.append(sql)
        if "max(" in sql:
            cols, rows = ["max"], [(D(2026, 9, 30),)]
        elif ".dsf_v2" in sql:
            cols = ["permno", "dlycaldt", "dlyprc", "dlyret"]
            rows = [(p, D(2016, 1, 4) + dt.timedelta(days=i), decimal.Decimal("10.5"), 0.01) for p in params[0] for i in range(3)]
        elif ".stksecurityinfohist" in sql:
            cols, rows = ["permno", "secinfostartdt", "ticker"], [(p, D(2004, 1, 1), "T") for p in params[0]]
        elif ".stkdelists" in sql:
            cols, rows = ["permno", "delactiontype"], []
        else:
            raise AssertionError(sql)
        self.description = [SimpleNamespace(name=c) for c in cols]
        self._rows = rows

    def fetchall(self):
        return self._rows


class FakeConn:
    def __init__(self):
        self.sql = []

    def cursor(self):
        return FakeCursor(self)

    def rollback(self):
        pass

    def close(self):
        pass


def test_cmd_crsp_fetch_refuses_unreviewed_links(tmp_path, fake_client, monkeypatch):
    links = tmp_path / "links.csv"
    links.write_bytes(im.links_csv([]))
    monkeypatch.setattr(im, "wrds_connect", lambda *a: pytest.fail("must not connect before the review gate"))
    args = SimpleNamespace(bucket="claimledger", dry_run=False, wrds_user="u", universe=str(im.DEFAULT_UNIVERSE), links=str(links), func=None)
    assert im.cmd_crsp_fetch(args, im.load_config()) == 2
    assert fake_client.the_bucket.objects == {}


def test_cmd_crsp_fetch_end_to_end_with_fake_wrds(tmp_path, fake_client, monkeypatch):
    monkeypatch.chdir(tmp_path)
    universe = tmp_path / "universe.csv"
    universe.write_text("rank,ticker_2015,other_classes,cik,included\n1,AAPL,NA,0000320193,true\n2,GOOG,GOOGL,0001652044,true\n3,XX,NA,0000000001,false\n")
    links_path = tmp_path / "crsp_links.csv"  # the snapshot is named after the links file
    rows = [{"cik10": "0000320193", "ticker_2015": "AAPL", "permno": "14593", "status": "ok", "reviewed": "yes"},
            {"cik10": "0001652044", "ticker_2015": "GOOG", "permno": "90319", "status": "ok", "reviewed": "yes"},
            {"cik10": "0001652044", "ticker_2015": "GOOG", "permno": "14542", "status": "ok", "reviewed": "yes"},
            {"cik10": "0001652044", "ticker_2015": "GOOG", "permno": "99999", "status": "ticker_mismatch", "reviewed": "no"}]
    rows[1] |= {"link_start": "2004-08-19", "link_end": "2016-12-31"}
    rows.append(rows[1] | {"link_start": "2020-01-01", "link_end": ""})
    links_path.write_bytes(im.links_csv(rows))
    conn = FakeConn()
    monkeypatch.setattr(im, "wrds_connect", lambda *a: conn)
    monkeypatch.setattr(im, "RawStore", lambda *a, **k: RawStore(*a, client=fake_client, **k))
    monkeypatch.setattr(im, "utc_today", lambda: "2026-10-09")
    args = SimpleNamespace(bucket="claimledger", dry_run=False, wrds_user="u", universe=str(universe), links=str(links_path), func=None)
    assert im.cmd_crsp_fetch(args, im.load_config()) == 0
    objs = fake_client.the_bucket.objects
    raw = sorted(n for n in objs if n.startswith("raw/"))
    assert raw == ["raw/crsp/0000320193/2026-10-09/daily.csv", "raw/crsp/0000320193/2026-10-09/delist.csv",
                   "raw/crsp/0000320193/2026-10-09/secinfo.csv", "raw/crsp/0001652044/2026-10-09/daily.csv",
                   "raw/crsp/0001652044/2026-10-09/delist.csv", "raw/crsp/0001652044/2026-10-09/secinfo.csv",
                   "raw/crsp/_links/2026-10-09/crsp_links.csv"]
    md = objs["raw/crsp/0001652044/2026-10-09/daily.csv"].metadata
    assert md["permnos"] == "14542;90319" and md["rows"] == "6" and md["cik"] == "0001652044"
    assert md["source_type"] == "crsp-daily" and md["date_min"] == "2016-01-04" and md["crsp_daily_max_date"] == "2026-09-30"
    assert "99999" not in objs["raw/crsp/0001652044/2026-10-09/daily.csv"].data.decode()  # reviewed=no is not fetched
    assert objs["raw/crsp/0000320193/2026-10-09/delist.csv"].data == b"permno,delactiontype\n"
    assert objs["raw/crsp/_links/2026-10-09/crsp_links.csv"].metadata["source_type"] == "crsp-links"
    link_export = list(csv.DictReader(io.StringIO(objs["raw/crsp/_links/2026-10-09/crsp_links.csv"].data.decode())))
    assert [(r["link_start"], r["link_end"]) for r in link_export if r["permno"] == "90319"] == [
        ("2004-08-19", "2016-12-31"), ("2020-01-01", "")]
    assert all("order by" in s for s in conn.sql if "select *" in s)


def test_check_daily_counts_duplicates():
    cols = ["permno", "dlycaldt", "dlyprc"]
    f = im.check_daily(cols, [(1, D(2016, 1, 4), 1), (1, D(2016, 1, 4), 1), (1, D(2016, 1, 5), 1)], "permno", "dlycaldt")
    assert f == {"rows": 3, "permnos": [1], "date_min": "2016-01-04", "date_max": "2016-01-05", "duplicate_keys": 1}
