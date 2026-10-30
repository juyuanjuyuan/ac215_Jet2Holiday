"""End to end on a synthetic raw state (offline, workers in subprocesses), and the committed audit run checked against the committed
r2 tables. Uses only files created here or tracked in git: no GCS, no SEC, no gitignored input."""
import csv
import hashlib
import json
import shutil

import pytest
import yaml

from src.audit import run
from src.audit.common import AUDIT_DIR, EXPECTATIONS_TEMPLATE, PROCESS_TABLES, RUNS_DIR, SMALL_FILES, TABLES

SGML = """<SEC-DOCUMENT>{acc}.txt : 20260106
<SEC-HEADER>{acc}.hdr.sgml : 20260106
<ACCEPTANCE-DATETIME>{hdr}
ACCESSION NUMBER:		{acc}
CONFORMED SUBMISSION TYPE:	8-K
ITEM INFORMATION:		Results of Operations and Financial Condition
		CENTRAL INDEX KEY:			{cik}
</SEC-HEADER>
<DOCUMENT>
<TYPE>8-K
<TEXT>
<html>results</html>
</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>{ex}
<TEXT>
<html>release</html>
</TEXT>
</DOCUMENT>
</SEC-DOCUMENT>
"""
TENK = "<html><p>FORM 10-K</p><p>Item 7. Management's Discussion and Analysis</p>" + "<p>revenue grew</p>" * 600 + "<p>Item 8. Financial Statements</p></html>"
FACTS = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [{"start": "2025-01-01", "end": "2025-12-31", "val": 1, "accn": "0000000001-26-000002", "filed": "2026-02-01"}]}}}}}


INDEX = ('<div class="infoHead">Filing Date</div>\n<div class="info">2026-02-01</div>\n<div class="infoHead">Accepted</div>\n'
         '<div class="info">{accepted}</div>\n<div id="secNum">SEC Accession No. 0000000001-26-000002</div>')


def _state(tmp_path, page_accepted=None):
    """Two companies; with page_accepted, AAA's 10-K also has a stored filing-index page saying that "Accepted" time."""
    cache = tmp_path / "cache"
    objs = [
        ("raw/edgar/0000000001/0000000001-26-000001/0000000001-26-000001.txt", "8-K-2.02", "0000000001-26-000001", "2026-01-06",
         "2026-01-06T12:30:00.000Z", SGML.format(acc="0000000001-26-000001", hdr="20260106073000", cik="0000000001", ex="EX-99.1")),
        ("raw/edgar/0000000001/0000000001-26-000002/a-10k.htm", "10-K", "0000000001-26-000002", "2026-02-01", "2026-02-02T01:00:00.000Z", TENK),
        ("raw/edgar/0000000002/0000000002-26-000001/0000000002-26-000001.txt", "8-K-guidance", "0000000002-26-000001", "2026-01-06",
         "2026-01-06T07:30:00.000Z", SGML.format(acc="0000000002-26-000001", hdr="20260106073000", cik="0000000002", ex="EX-1")),
        ("raw/edgar-xbrl/companyfacts/0000000001/2026-09-29.json", "companyfacts", None, None, None, json.dumps(FACTS)),
    ]
    if page_accepted:
        objs.append(("raw/edgar-index/filing-index/0000000001/0000000001-26-000002-index.htm", "filing-index", None, None, None,
                     INDEX.format(accepted=page_accepted)))
    recs = []
    for name, st, acc, fd, pub, body in objs:
        p = cache / name
        p.parent.mkdir(parents=True, exist_ok=True)
        data = body.encode()
        p.write_bytes(data)
        cik = name.split("/")[3] if st in ("companyfacts", "filing-index") else name.split("/")[2]
        md = {"cik": cik, "ticker": {"0000000001": "AAA", "0000000002": "BBB"}[cik], "source_type": st, "fetcher": "t"}
        if st == "filing-index":
            md.update(accession="0000000001-26-000002", form="10-K", filing_date="2026-02-01")
        if acc:
            md.update(accession=acc, filing_date=fd, published_at=pub, report_date="2025-12-31" if st == "10-K" else "2026-01-06")
            md["form"] = "8-K" if st.startswith("8-K") else st
        recs.append({"name": name, "size": len(data), "generation": 1, "sha256": hashlib.sha256(data).hexdigest(), "metadata": md})
    inv = tmp_path / "inv.jsonl"
    inv.write_text("".join(json.dumps(r) + "\n" for r in recs))
    ref = tmp_path / "ref.csv"
    ref.write_text("accession,cik,index_accepted_et,index_filing_date,source\n"
                   "0000000001-26-000001,0000000001,2026-01-06 07:30:00,2026-01-06,t\n"
                   "0000000001-26-000002,0000000001,2026-02-01 16:00:00,2026-02-01,t\n"
                   "0000000002-26-000001,0000000002,2026-01-06 07:30:00,2026-01-06,t\n")
    (tmp_path / "f2.csv").write_text("ticker,accession\n")
    return cache, inv, ref


def _args(tmp_path, cache, inv, ref, run_id, *extra):
    return ["run", "--run-id", run_id, "--inventory", str(inv), "--cache", str(cache), "--offline", "--referee-cache", str(ref),
            "--expectations-template", str(EXPECTATIONS_TEMPLATE), "--out-root", str(tmp_path / "runs"), "--workers", "2", *extra]


def test_end_to_end_offline_and_byte_identical_rerun(tmp_path, monkeypatch):
    cache, inv, ref = _state(tmp_path)
    assert run.main(_args(tmp_path, cache, inv, ref, "r1")) == 0
    out = tmp_path / "runs" / "r1"
    gates = {g["gate"]: g for g in json.loads((out / "gates.json").read_text())}
    assert sorted(g for g, x in gates.items() if not x["passed"]) == []
    # BBB is wholly class (b); AAA's 10-K published_at is 4 h after the true instant: class (c), so AAA is mixed. Since ADR-0019
    # both are listed as evidence (t0 comes from the acceptance time), and the 10-K has no stored filing-index page yet.
    assert gates["no_company_with_mixed_classes"]["kind"] == "evidence" and gates["no_company_with_mixed_classes"]["detail"] == "AAA 0000000001"
    assert gates["periodic_filings_with_stored_filing_index"]["actual"] == "0 of 1"
    c2 = list(csv.DictReader(open(out / "c2_published_at_classification.csv")))
    assert [r["class"] for r in c2] == ["(a) correct UTC", "(c) other", "(b) ET wall-clock labelled Z"]
    acc = list(csv.DictReader(open(out / "t0_acceptance.csv")))
    assert [a["t0_date"] for a in acc] == ["2026-01-06", "2026-02-01", "2026-01-06"]
    y = yaml.safe_load((out / "expectations.yaml").read_text())
    assert y["filings_total"] == 3 and y["filings_by_form"] == {"10-K": 1, "8-K": 2} and y["n_companies"] == 2
    assert y["source_used"] == {"ex99": 1, "ex1": 1, "body_only": 0} and y["mdna_regression_total"] == 0
    assert y["pilot_pairs"] == yaml.safe_load(EXPECTATIONS_TEMPLATE.read_text())["pilot_pairs"]   # carried, not derived
    cf = list(csv.DictReader(open(out / "companyfacts_per_filing.csv")))
    assert [(r["ticker"], r["rev_now"], r["filed_eq_filing_date"]) for r in cf] == [("AAA", "Revenues", "True")]
    m = json.loads((out / "manifest.json").read_text())
    assert m["inputs"]["raw"]["objects"] == 4 and m["t0_classes"]["ciks_class_b"] == ["0000000002"]
    # a rerun of the same state gives byte-identical tables and expectations
    assert run.main(_args(tmp_path, cache, inv, ref, "r2", "--compare-with", str(out))) == 0
    cmp = json.loads((tmp_path / "runs" / "r2" / "comparison.json").read_text())
    assert {k: v["status"] for k, v in cmp.items()} == {k: "identical" for k in cmp}
    with pytest.raises(SystemExit):                                   # run directories are not overwritten
        run.main(_args(tmp_path, cache, inv, ref, "r1"))


def test_stored_filing_index_page_is_checked_against_the_referee(tmp_path):
    cache, inv, ref = _state(tmp_path, page_accepted="2026-02-01 16:00:00")
    assert run.main(_args(tmp_path, cache, inv, ref, "ok")) == 0
    m = json.loads((tmp_path / "runs" / "ok" / "manifest.json").read_text())
    assert m["filing_index_pages"] == {"stored": 1, "periodic": 1, "periodic_with_page": 1} and m["inputs"]["raw"]["objects"] == 5
    cache, inv, ref = _state(tmp_path / "b", page_accepted="2026-02-01 20:00:00")
    assert run.main(_args(tmp_path / "b", cache, inv, ref, "bad")) == 1
    gates = {g["gate"]: g for g in json.loads((tmp_path / "b" / "runs" / "bad" / "gates.json").read_text())}
    assert not gates["stored_filing_index_matches_referee"]["passed"] and gates["stored_filing_index_matches_referee"]["detail"] == "0000000001-26-000002"


def test_offline_run_stops_on_a_missing_referee_reading(tmp_path):
    cache, inv, ref = _state(tmp_path)
    ref.write_text(ref.read_text().splitlines()[0] + "\n")
    assert run.main(_args(tmp_path, cache, inv, ref, "r1")) == 1
    gates = {g["gate"]: g for g in json.loads((tmp_path / "runs" / "r1" / "gates.json").read_text())}
    assert not gates["referee_present_every_filing"]["passed"]
    # both companies would be held: more than 10% of the companies, so the run stops (ADR-0017 D2)
    assert json.loads((tmp_path / "runs" / "r1" / "manifest.json").read_text())["gates_failed"] == ["held_companies_within_limit"]


def _limit(monkeypatch, share):
    cfg = run.load_config()
    monkeypatch.setattr(run, "load_config", lambda: {**cfg, "max_held_share": share})


def test_a_company_whose_own_filing_fails_is_held_and_the_rest_goes_on(tmp_path, monkeypatch):
    _limit(monkeypatch, 0.5)  # two synthetic companies: one held is half of them
    cache, inv, ref = _state(tmp_path, page_accepted="2026-02-01 20:00:00")  # AAA's stored page disagrees with the referee
    assert run.main(_args(tmp_path, cache, inv, ref, "held")) == 0
    out = tmp_path / "runs" / "held"
    m = json.loads((out / "manifest.json").read_text())
    assert m["gates_failed"] == [] and m["held_ciks"] == {"0000000001": {"ticker": "AAA", "gates": ["stored_filing_index_matches_referee"]}}
    gates = {g["gate"]: g for g in json.loads((out / "gates.json").read_text())}
    assert gates["stored_filing_index_matches_referee"]["held"] == {"0000000001": "0000000001-26-000002"}
    assert gates["held_companies_within_limit"]["passed"]
    for name in ("c2_published_at_classification.csv", "t0_acceptance.csv", "8k_exhibits.csv", "companyfacts_per_filing.csv"):
        assert {r["ticker"] for r in csv.DictReader(open(out / name))} <= {"BBB"}, name
    y = yaml.safe_load((out / "expectations.yaml").read_text())
    assert y["filings_total"] == 1 and y["n_companies"] == 1 and y["source_used"] == {"ex99": 0, "ex1": 1, "body_only": 0}
    assert "## Held companies (ADR-0017 D2)" in (out / "audit_report.md").read_text()
    client = _Client()
    assert _upload(tmp_path, "held", client) == 0  # a run with held companies only is accepted


def test_a_failure_without_a_company_still_stops_the_run(tmp_path, monkeypatch):
    from src.audit import tables

    _limit(monkeypatch, 1.0)
    G = tables.gates([], {}, {}, [], [{"object": "raw/edgar/x", "reason": "unsupported"}], [], {}, {})
    assert not G[0]["passed"] and "held" not in G[0] and tables.held_companies(G) == {}
    assert tables.cik_of_object("raw/edgar-index/filing-index/0000000001/a-index.htm") == "0000000001"
    assert tables.cik_of_object("raw/edgar/0000000002/a/b.txt") == "0000000002" and tables.cik_of_object("raw/edgar/x") is None


def test_offline_run_stops_on_a_missing_object(tmp_path):
    cache, inv, ref = _state(tmp_path)
    shutil.rmtree(cache / "raw" / "edgar" / "0000000002")
    with pytest.raises(SystemExit):
        run.main(_args(tmp_path, cache, inv, ref, "r1"))


# ---------------------------------------------------------------------------------------------- upload (ADR-0019)

class _Blob:
    def __init__(self, bucket, name):
        self.bucket, self.name, self.metadata, self.data, self.generation = bucket, name, None, None, None

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        from google.api_core.exceptions import PreconditionFailed

        if if_generation_match == 0 and self.name in self.bucket.objects:
            raise PreconditionFailed("exists")
        self.data, self.generation = data, len(self.bucket.objects) + 1
        self.bucket.objects[self.name] = self


class _Bucket:
    def __init__(self):
        self.objects = {}

    def blob(self, name):
        return _Blob(self, name)

    def get_blob(self, name):
        return self.objects.get(name)


class _Client:
    def __init__(self):
        self.the_bucket = _Bucket()

    def bucket(self, name):
        assert name == "claimledger"
        return self.the_bucket


def _upload(tmp_path, run_id, client, *extra):
    import argparse

    return run.cmd_upload(argparse.Namespace(run_id=run_id, out_root=str(tmp_path / "runs"), bucket="claimledger",
                                             dry_run="--dry-run" in extra), client=client)


def test_upload_is_create_only_and_records_each_object(tmp_path):
    cache, inv, ref = _state(tmp_path)
    assert run.main(_args(tmp_path, cache, inv, ref, "r1")) == 0
    out = tmp_path / "runs" / "r1"
    assert _upload(tmp_path, "r1", None, "--dry-run") == 0 and not (out / "upload.json").exists()   # dry run: no bucket, no record
    client = _Client()
    assert _upload(tmp_path, "r1", client) == 0
    names = sorted(client.the_bucket.objects)
    assert names == sorted(f"audit/r1/{n}" for n in TABLES + ("manifest.json",))
    blob = client.the_bucket.objects["audit/r1/t0_acceptance.csv"]
    assert blob.data == (out / "t0_acceptance.csv").read_bytes() and blob.metadata["sha256"] == hashlib.sha256(blob.data).hexdigest()
    assert blob.metadata["raw_digest"] == json.loads((out / "manifest.json").read_text())["inputs"]["raw"]["digest_sha256_of_name_generation_sha256_size"]
    rec = json.loads((out / "upload.json").read_text())
    assert {o["outcome"] for o in rec["objects"]} == {"created"} and rec["prefix"] == "audit/r1/"
    assert _upload(tmp_path, "r1", client) == 0                                                  # rerun: everything exists
    assert {o["outcome"] for o in json.loads((out / "upload.json").read_text())["objects"]} == {"exists"}
    client.the_bucket.objects["audit/r1/8k_exhibits.csv"].metadata["sha256"] = "other"          # never overwritten
    assert _upload(tmp_path, "r1", client) == 1
    assert client.the_bucket.objects["audit/r1/8k_exhibits.csv"].metadata["sha256"] == "other"


def test_upload_refuses_a_failed_or_changed_run(tmp_path):
    cache, inv, ref = _state(tmp_path)
    ref.write_text(ref.read_text().splitlines()[0] + "\n")                                       # no referee: a gate fails
    assert run.main(_args(tmp_path, cache, inv, ref, "failed")) == 1
    with pytest.raises(SystemExit):
        _upload(tmp_path, "failed", _Client())
    cache, inv, ref = _state(tmp_path / "c")
    assert run.main(_args(tmp_path / "c", cache, inv, ref, "changed")) == 0
    (tmp_path / "c" / "runs" / "changed" / "8k_exhibits.csv").write_text("edited\n")
    with pytest.raises(SystemExit):
        _upload(tmp_path / "c", "changed", _Client())


# ---------------------------------------------------------------------------------------------- the committed runs (tracked files)

COMMITTED = sorted(p for p in RUNS_DIR.glob("audit_*") if (p / "manifest.json").exists()) if RUNS_DIR.exists() else []
# Runs from before ADR-0019 keep their tables in git; later runs keep only SMALL_FILES there, their tables are under audit/<run_id>/.
WITH_TABLES = [p for p in COMMITTED if all((p / n).exists() for n in TABLES)]


@pytest.mark.parametrize("rundir", COMMITTED, ids=[p.name for p in COMMITTED])
def test_committed_run_small_files_match_the_manifest(rundir):
    m = json.loads((rundir / "manifest.json").read_text())
    for name in SMALL_FILES:
        if name in m["outputs"] and (rundir / name).exists():
            assert hashlib.sha256((rundir / name).read_bytes()).hexdigest() == m["outputs"][name]["sha256"], name
    if rundir not in WITH_TABLES:   # its tables are in the bucket: the upload record must name every one of them
        up = json.loads((rundir / "upload.json").read_text())
        assert {o["object"].rsplit("/", 1)[1]: o["sha256"] for o in up["objects"] if o["object"].endswith(".csv")} == {
            n: m["outputs"][n]["sha256"] for n in TABLES}


def _same_or_filled(old: dict, new: dict | None, name: str) -> bool:
    """The row is unchanged. Except in companyfacts_per_filing.csv, which comes from the company's newest companyfacts snapshot: there a
    field the older snapshot left empty may be filled by a later one (audit_20261030_r1: five Q2-2026 10-Qs of the 50 that their
    2026-09-29 snapshots did not contain yet, docs/worklog/juyuanjuyuan/1030.md). A value never changes."""
    if new is None or name != "companyfacts_per_filing.csv":
        return new == old
    return new.keys() == old.keys() and all(new[c] == v or v == "" for c, v in old.items())


@pytest.mark.parametrize("rundir", WITH_TABLES, ids=[p.name for p in WITH_TABLES])
def test_committed_run_extends_the_r2_tables(rundir):
    """Every row of the committed r2 tables (ingest_outputs/audit/) is in the run unchanged (empty companyfacts fields may be filled,
    `_same_or_filled`) and in the same order; the run's extra rows are its new filings; the manifest's hashes match the files."""
    m = json.loads((rundir / "manifest.json").read_text())
    for name, meta in m["outputs"].items():
        assert hashlib.sha256((rundir / name).read_bytes()).hexdigest() == meta["sha256"], name
    keys = {"d1_outliers_perdoc.csv": "name"}
    for name in PROCESS_TABLES:
        old = list(csv.DictReader(open(AUDIT_DIR / name)))
        new = list(csv.DictReader(open(rundir / name)))
        k = keys.get(name, "accession")
        by_new = {r[k]: r for r in new}
        assert all(_same_or_filled(r, by_new.get(r[k]), name) for r in old), name
        assert [r[k] for r in new if r[k] in {o[k] for o in old}] == [r[k] for r in old], name
    c2_old = {r["accession"] for r in csv.DictReader(open(AUDIT_DIR / "c2_published_at_classification.csv"))}
    c2_new = list(csv.DictReader(open(rundir / "c2_published_at_classification.csv")))
    assert len(c2_new) == m["counts"]["filings_total"] and len(c2_new) - len(c2_old) == m["counts"]["filings_total"] - 4059


def test_same_or_filled():
    old = {"accession": "a", "rev_now": "", "cost_now": "CostOfRevenue"}
    assert _same_or_filled(old, dict(old), "companyfacts_per_filing.csv")
    assert _same_or_filled(old, {**old, "rev_now": "Revenues"}, "companyfacts_per_filing.csv")           # empty -> filled
    assert not _same_or_filled(old, {**old, "cost_now": "CostOfGoodsSold"}, "companyfacts_per_filing.csv")  # a value changed
    assert not _same_or_filled(old, {**old, "rev_now": "Revenues"}, "8k_exhibits.csv")                   # other tables: unchanged only
    assert not _same_or_filled(old, None, "companyfacts_per_filing.csv")
