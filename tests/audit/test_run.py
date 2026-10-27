"""End to end on a synthetic raw state (offline, workers in subprocesses), and the committed audit run checked against the committed
r2 tables. Uses only files created here or tracked in git: no GCS, no SEC, no gitignored input."""
import csv
import hashlib
import json
import shutil

import pytest
import yaml

from src.audit import run
from src.audit.common import AUDIT_DIR, EXPECTATIONS_TEMPLATE, PROCESS_TABLES, RUNS_DIR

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


def _state(tmp_path):
    cache = tmp_path / "cache"
    objs = [
        ("raw/edgar/0000000001/0000000001-26-000001/0000000001-26-000001.txt", "8-K-2.02", "0000000001-26-000001", "2026-01-06",
         "2026-01-06T12:30:00.000Z", SGML.format(acc="0000000001-26-000001", hdr="20260106073000", cik="0000000001", ex="EX-99.1")),
        ("raw/edgar/0000000001/0000000001-26-000002/a-10k.htm", "10-K", "0000000001-26-000002", "2026-02-01", "2026-02-02T01:00:00.000Z", TENK),
        ("raw/edgar/0000000002/0000000002-26-000001/0000000002-26-000001.txt", "8-K-guidance", "0000000002-26-000001", "2026-01-06",
         "2026-01-06T07:30:00.000Z", SGML.format(acc="0000000002-26-000001", hdr="20260106073000", cik="0000000002", ex="EX-1")),
        ("raw/edgar-xbrl/companyfacts/0000000001/2026-09-29.json", "companyfacts", None, None, None, json.dumps(FACTS)),
    ]
    recs = []
    for name, st, acc, fd, pub, body in objs:
        p = cache / name
        p.parent.mkdir(parents=True, exist_ok=True)
        data = body.encode()
        p.write_bytes(data)
        cik = name.split("/")[3] if st == "companyfacts" else name.split("/")[2]
        md = {"cik": cik, "ticker": {"0000000001": "AAA", "0000000002": "BBB"}[cik], "source_type": st, "fetcher": "t"}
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
    assert run.main(_args(tmp_path, cache, inv, ref, "r1")) == 1
    out = tmp_path / "runs" / "r1"
    gates = {g["gate"]: g for g in json.loads((out / "gates.json").read_text())}
    failed = sorted(g for g, x in gates.items() if not x["passed"])
    # BBB is wholly class (b), which is fine; AAA's 10-K published_at is 4 h after the true instant: class (c), so AAA is mixed
    assert failed == ["every_filing_class_a_or_b", "no_company_with_mixed_classes"]
    assert gates["no_company_with_mixed_classes"]["detail"] == "AAA 0000000001"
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
    assert run.main(_args(tmp_path, cache, inv, ref, "r2", "--compare-with", str(out))) == 1
    cmp = json.loads((tmp_path / "runs" / "r2" / "comparison.json").read_text())
    assert {k: v["status"] for k, v in cmp.items()} == {k: "identical" for k in cmp}
    with pytest.raises(SystemExit):                                   # run directories are not overwritten
        run.main(_args(tmp_path, cache, inv, ref, "r1"))


def test_offline_run_stops_on_a_missing_referee_reading(tmp_path):
    cache, inv, ref = _state(tmp_path)
    ref.write_text(ref.read_text().splitlines()[0] + "\n")
    assert run.main(_args(tmp_path, cache, inv, ref, "r1")) == 1
    gates = {g["gate"]: g for g in json.loads((tmp_path / "runs" / "r1" / "gates.json").read_text())}
    assert not gates["referee_present_every_filing"]["passed"]


def test_offline_run_stops_on_a_missing_object(tmp_path):
    cache, inv, ref = _state(tmp_path)
    shutil.rmtree(cache / "raw" / "edgar" / "0000000002")
    with pytest.raises(SystemExit):
        run.main(_args(tmp_path, cache, inv, ref, "r1"))


# ---------------------------------------------------------------------------------------------- the committed run (tracked files)

COMMITTED = sorted(p for p in RUNS_DIR.glob("audit_*") if (p / "manifest.json").exists()) if RUNS_DIR.exists() else []


@pytest.mark.parametrize("rundir", COMMITTED, ids=[p.name for p in COMMITTED])
def test_committed_run_extends_the_r2_tables(rundir):
    """Every row of the committed r2 tables (ingest_outputs/audit/) is in the run unchanged and in the same order; the run's
    extra rows are its new filings; the manifest's hashes match the files."""
    m = json.loads((rundir / "manifest.json").read_text())
    for name, meta in m["outputs"].items():
        assert hashlib.sha256((rundir / name).read_bytes()).hexdigest() == meta["sha256"], name
    keys = {"d1_outliers_perdoc.csv": "name"}
    for name in PROCESS_TABLES:
        old = list(csv.DictReader(open(AUDIT_DIR / name)))
        new = list(csv.DictReader(open(rundir / name)))
        k = keys.get(name, "accession")
        by_new = {r[k]: r for r in new}
        assert all(by_new.get(r[k]) == r for r in old), name
        assert [r[k] for r in new if r[k] in {o[k] for o in old}] == [r[k] for r in old], name
    c2_old = {r["accession"] for r in csv.DictReader(open(AUDIT_DIR / "c2_published_at_classification.csv"))}
    c2_new = list(csv.DictReader(open(rundir / "c2_published_at_classification.csv")))
    assert len(c2_new) == m["counts"]["filings_total"] and len(c2_new) - len(c2_old) == m["counts"]["filings_total"] - 4059
