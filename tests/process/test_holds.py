"""ADR-0017 D2: a gate failure that belongs to some companies holds only them. Offline: synthetic run directories, a fake audit run."""
import csv

import pandas as pd
import pytest

from src.process import auditrun, common, gates as gates_mod, holds, qc_checks
from src.process.gates import GateFailure, Gates, by_cik
from src.process.stage_clean import split_held_by_audit

A, B = "0000000001", "0000000002"


def test_by_cik_needs_a_company_for_every_failure():
    assert by_cik([(A, "x"), (B, "y"), (A, "z")]) == {A: "x; z", B: "y"}
    assert by_cik([(A, "x"), (None, "y")]) is None
    assert by_cik([]) == {}


def test_contained_failures_hold_companies_and_others_stop_the_run(tmp_path):
    g = Gates(tmp_path / "gates.json")
    g.record("X.ok", True, 0, 0, held={A: "ignored when the gate passes"})
    g.record("X.contained", False, 0, 1, held={B: "acc-1"})
    assert g.failed() == [] and g.held() == {B: ["X.contained"]}
    assert "held" not in next(i for i in g.items if i["gate"] == "X.ok")
    g.raise_if_failed(n_companies=10)  # 1 of 10 is not more than 10%
    g.record("Y.contained", False, 0, 1, held={A: "acc-2"})
    with pytest.raises(GateFailure, match="2 of 10 companies held"):
        g.raise_if_failed(n_companies=10)
    g.record("Z.global", False, 7, 6, held=None)
    with pytest.raises(GateFailure, match="Z.global"):
        g.raise_if_failed()
    assert [i["gate"] for i in Gates(tmp_path / "gates.json").failed()] == ["Z.global"]  # saved and reloaded


def test_limit_comes_from_the_config():
    assert gates_mod.max_held_share() == 0.15


def _fake_audit(monkeypatch, tmp_path, t0_rows, held=None):
    p = tmp_path / "t0_acceptance.csv"
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["cik", "accession", "source_type"])
        w.writeheader()
        w.writerows(t0_rows)
    run = auditrun.AuditRun("audit_test", tmp_path, {"held_ciks": held or {}}, {"t0_acceptance": p})
    monkeypatch.setattr(auditrun, "_CURRENT", run)
    return run


def test_audit_held_companies_never_enter_the_run(monkeypatch, tmp_path):
    run = _fake_audit(monkeypatch, tmp_path, [], held={B: {"ticker": "BB", "gates": ["referee_present_every_filing"]}})
    inv = [{"name": f"raw/edgar/{A}/a-1/x.htm", "metadata": {"accession": "a-1"}},
           {"name": f"raw/edgar/{B}/b-1/b-1.txt", "metadata": {"accession": "b-1"}},
           {"name": f"raw/edgar-index/filing-index/{B}/b-2-index.htm", "metadata": {}}]
    keep, rej = split_held_by_audit(inv, run)
    assert [r["name"] for r in keep] == [inv[0]["name"], inv[2]["name"]]
    assert rej == [{"object": inv[1]["name"], "cik": B, "accession": "b-1", "reason": "held_by_audit:audit_test:referee_present_every_filing"}]


def _d1(monkeypatch, tmp_path, exp_total):
    rows = [{"cik": A, "accession": "a-1", "source_type": "10-K"}, {"cik": A, "accession": "a-2", "source_type": "8-K-2.02"},
            {"cik": B, "accession": "b-1", "source_type": "10-Q"}]
    _fake_audit(monkeypatch, tmp_path, rows)
    monkeypatch.setattr(common, "LOCAL_ROOT", tmp_path / "local")
    run = common.RunDir("r")
    # B's 10-Q failed to clean: it is a reject, so the raw object is explained, but B has no filing
    pd.DataFrame([{"object": f"raw/edgar/{B}/b-1/q.htm", "cik": B, "accession": "b-1", "reason": "ValueError: x"}]).to_csv(run.root / "rejects.csv", index=False)
    f = pd.DataFrame([{"cik": A, "accession": "a-1", "form": "10-K", "raw_object": f"raw/edgar/{A}/a-1/k.htm"},
                      {"cik": A, "accession": "a-2", "form": "8-K", "raw_object": f"raw/edgar/{A}/a-2/a-2.txt"}])
    inv = [{"name": o} for o in list(f.raw_object) + [f"raw/edgar/{B}/b-1/q.htm"]]
    exp = {"filings_total": exp_total, "filings_by_form": {"10-K": 1, "10-Q": 1, "8-K": 1}, "periodic_total": 2, "n_companies": 2}
    g = Gates()
    out = qc_checks.d1_reconcile(run, g, f, inv, exp)
    return g, out


def test_d1_counts_compare_company_by_company_with_the_audit(monkeypatch, tmp_path):
    g, out = _d1(monkeypatch, tmp_path, exp_total=3)
    assert set(out["companies_differing_from_audit"]) == {B}
    assert g.failed() == []
    assert g.held() == {B: ["D1.filings_by_form", "D1.filings_rows", "D1.n_companies", "D1.periodic_rows"]}


def test_d1_stops_when_the_kept_companies_do_not_match_the_audit_counts(monkeypatch, tmp_path):
    g, _ = _d1(monkeypatch, tmp_path, exp_total=4)  # the audit's own count disagrees with its table: no company explains it
    assert "D1.filings_rows" in [i["gate"] for i in g.failed()]


def test_remove_drops_held_companies_from_tables_and_text(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "LOCAL_ROOT", tmp_path)
    run = common.RunDir("r")
    common.write_parquet(pd.DataFrame({"cik": [A, B], "ticker_2015": ["AA", "BB"], "universe_source": ["top50_2015", "d25"]}), run.table("dim_company"))
    common.write_parquet(pd.DataFrame({"cik": [A, B], "accession": ["a-1", "b-1"], "raw_object": [f"raw/edgar/{A}/a-1/k.htm", f"raw/edgar/{B}/b-1/q.htm"],
                                       "text_path": [f"text/{A}/a-1.txt", f"text/{B}/b-1.txt"]}), run.table("filings"))
    for name in ("sentences", "fin_periods", "filing_context"):
        common.write_parquet(pd.DataFrame({"cik": [A, B, B], "v": [1, 2, 3]}), run.table(name))
    for c, a in ((A, "a-1"), (B, "b-1")):
        (run.text / c).mkdir(parents=True)
        (run.text / c / f"{a}.txt").write_text("text")
    (run.root / "rejects.csv").write_text("object,cik,accession,reason\n")
    g = Gates()
    g.record("D4.mdna_failed", False, 0, 1, held={B: "b-1"})
    rows = holds.remove(run, g, audit_ciks=set())
    assert rows == [{"cik": B, "ticker_2015": "BB", "universe_source": "d25", "held_by": "process", "gates": "D4.mdna_failed",
                     "what_failed": "D4.mdna_failed: b-1"}]
    for name in ("dim_company", "filings", "sentences", "fin_periods", "filing_context"):
        assert set(pd.read_parquet(run.table(name)).cik) == {A}, name
    assert (run.text / A / "a-1.txt").exists() and not (run.text / B / "b-1.txt").exists()
    rej = pd.read_csv(run.root / "rejects.csv", dtype=str)
    assert list(rej.reason) == ["held_by_process:D4.mdna_failed"] and list(rej.object) == [f"raw/edgar/{B}/b-1/q.htm"]
    assert pd.read_csv(run.qc / "held_companies.csv", dtype=str).cik.tolist() == [B]


def test_remove_without_holds_changes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "LOCAL_ROOT", tmp_path)
    run = common.RunDir("r")
    common.write_parquet(pd.DataFrame({"cik": [A], "ticker_2015": ["AA"], "universe_source": ["top50_2015"]}), run.table("dim_company"))
    before = run.table("dim_company").read_bytes()
    assert holds.remove(run, Gates(), audit_ciks=set()) == []
    assert run.table("dim_company").read_bytes() == before
    assert (run.qc / "held_companies.csv").read_text() == ",".join(holds.FIELDS) + "\n"
