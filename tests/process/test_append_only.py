"""M5-04.3: an incremental processed run is append-only for what features may use (src/process/append_only.py).

Offline part (synthetic company, no raw cache, no GCS): stage C is built twice, from the companyfacts snapshot of T1 (facts filed by
2017-11-01) and from the snapshot of T2 (T1's facts plus the 10-K of 2018-02-15 and the 10-Q of 2018-04-26, which restates 2017 Q1
and changes the revenue concept). For the periods and filings known at T1:
  * every fin_periods row comes back unchanged except the diagnostics `xbrl.FUTURE_COLS` (revenue_latest, ...);
  * `xbrl.as_of` returns the same rows and values at every t0 up to T1;
  * filing_context (the t0 features) is identical for the filings of T1;
and the comparison catches the two ways an increment could break this (a first-reported value that changes, a value that appears
for an old period). Also: every filing the new run adds has the audit run's acceptance time and t0 (ADR-0019), and old filings'
t0 does not move.

Full-data part (skipped unless APPEND_ONLY_OLD_RUN and APPEND_ONLY_NEW_RUN name two run directories; APPEND_ONLY_AUDIT_T0 the new run's
audit run t0_acceptance.csv; APPEND_ONLY_OUT a JSON file for the summary): the same checks on two real runs.
"""
import datetime as dt
import json
import os
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src.process import append_only, stage_xbrl, t0, xbrl

D = dt.date
CIK = "0000000001"
T1 = D(2017, 11, 1)
# the template value (the audit run copies it; stage C reads it through qc_checks.expectations, which needs an audit run)
SUM_TOL = yaml.safe_load((Path(stage_xbrl.__file__).parent / "config" / "expectations.yaml").read_text())["sum_check_tolerance"]

REV = {2016: [100, 110, 120, 130], 2017: [110, 121, 132, 143]}
CAPEX = {2016: [10, 11, 12, 13], 2017: [11, 12, 13, 14]}
FILINGS = {  # accession -> (filed, form)
    "a16q1": ("2016-04-27", "10-Q"), "a16q2": ("2016-07-27", "10-Q"), "a16q3": ("2016-10-26", "10-Q"), "a16k": ("2017-02-15", "10-K"),
    "a17q1": ("2017-04-27", "10-Q"), "a17q2": ("2017-07-27", "10-Q"), "a17q3": ("2017-10-26", "10-Q"), "a17k": ("2018-02-15", "10-K"),
    "a18q1": ("2018-04-26", "10-Q"),
}
QS = [("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30")]


def _fact(concept, start, end, val, accn):
    filed, form = FILINGS[accn]
    return concept, {"start": start, "end": end, "val": val, "accn": accn, "fy": 2099, "fp": "Q9", "form": form, "filed": filed}


def _items(gp_override=None, drop_gp=None):
    """Every fact of the synthetic company, in filing order. gp_override {(accn, end): value} changes a gross-profit value as SEC's
    newer snapshot might; drop_gp {(accn, end)} leaves a gross-profit fact out (an older snapshot that lacks it)."""
    it = []

    def gp(start, end, val, accn):
        if (accn, end) in (drop_gp or set()):
            return
        it.append(_fact("GrossProfit", start, end, (gp_override or {}).get((accn, end), val), accn))

    for yr in (2016, 2017):
        rev, cap, tag = REV[yr], CAPEX[yr], f"a{yr % 100}"
        for i, (s, e) in enumerate(QS):
            acc, start, end = f"{tag}q{i + 1}", f"{yr}-{s}", f"{yr}-{e}"
            it.append(_fact("SalesRevenueNet", start, end, rev[i], acc))
            gp(start, end, rev[i] * 0.4, acc)
            if i >= 1:                                                  # YTD facts in the Q2 / Q3 10-Q
                it.append(_fact("SalesRevenueNet", f"{yr}-01-01", end, sum(rev[:i + 1]), acc))
                gp(f"{yr}-01-01", end, sum(rev[:i + 1]) * 0.4, acc)
            # cash-flow capex is year to date: Q1, H1, 9M
            it.append(_fact("PaymentsToAcquirePropertyPlantAndEquipment", f"{yr}-01-01", end, sum(cap[:i + 1]), acc))
        k = f"{tag}k"
        it.append(_fact("SalesRevenueNet", f"{yr}-01-01", f"{yr}-12-31", sum(rev), k))
        gp(f"{yr}-01-01", f"{yr}-12-31", sum(rev) * 0.4, k)
        it.append(_fact("PaymentsToAcquirePropertyPlantAndEquipment", f"{yr}-01-01", f"{yr}-12-31", sum(cap), k))
    it.append(_fact("SalesRevenueNet", "2016-01-01", "2016-03-31", REV[2016][0], "a17q1"))        # prior-year comparative
    # 2018 Q1: a new revenue concept; the 2017 Q1 comparative restated upwards by 2 % (only revenue_latest etc. may change)
    it.append(_fact("RevenueFromContractWithCustomerExcludingAssessedTax", "2018-01-01", "2018-03-31", 125, "a18q1"))
    it.append(_fact("RevenueFromContractWithCustomerExcludingAssessedTax", "2017-01-01", "2017-03-31", REV[2017][0] * 1.02, "a18q1"))
    it.append(_fact("PaymentsToAcquirePropertyPlantAndEquipment", "2018-01-01", "2018-03-31", 12, "a18q1"))
    return it


def _snapshot(items, as_of: D | None = None) -> dict:
    """companyfacts as SEC serves it on `as_of`: the facts filed by then (None: all of them)."""
    facts = {}
    for concept, f in items:
        if as_of is None or D.fromisoformat(f["filed"]) <= as_of:
            facts.setdefault(concept, {"units": {"USD": []}})["units"]["USD"].append(f)
    return {"cik": 1, "entityName": "SYNTH", "facts": {"us-gaap": facts}}


DIM = pd.DataFrame({"cik": [CIK], "fye_month": [12], "ticker_2015": ["SYN"], "sic2": ["35"]})


def _filings(upto: D | None) -> pd.DataFrame:
    """filings.parquet's columns that build_context reads: the periodic filings and one 8-K per quarter, accepted by `upto`."""
    rows = [{"cik": CIK, "accession": a, "form": form, "t0_date": D.fromisoformat(filed), "in_scope": True,
             "fiscal_year": int(filed[:4]), "fiscal_quarter": 1} for a, (filed, form) in FILINGS.items()]
    rows += [{"cik": CIK, "accession": f"e{a}", "form": "8-K", "t0_date": D.fromisoformat(filed) - dt.timedelta(days=1), "in_scope": True,
              "fiscal_year": int(filed[:4]), "fiscal_quarter": 1} for a, (filed, _) in FILINGS.items()]
    df = pd.DataFrame(rows).sort_values(["t0_date", "accession"]).reset_index(drop=True)
    return df if upto is None else df[df.t0_date <= upto].reset_index(drop=True)


def _stage_c(monkeypatch, cf: dict):
    """fin_periods as stage C builds it (stage_xbrl.stage_xbrl's arguments) from one companyfacts snapshot."""
    xbrl._CF_LAST.clear()
    monkeypatch.setattr(xbrl, "load_companyfacts", lambda cik: cf)
    fin, _ = stage_xbrl.build_fin_periods(DIM, sum_tol=SUM_TOL, gm_quarantine=True)
    return fin


@pytest.fixture
def runs(monkeypatch):
    fin1 = _stage_c(monkeypatch, _snapshot(_items(), T1))
    fin2 = _stage_c(monkeypatch, _snapshot(_items()))
    f1, f2 = _filings(T1), _filings(None)
    return {"fin1": fin1, "fin2": fin2, "f1": f1, "f2": f2,
            "ctx1": stage_xbrl.build_context(fin1, f1, DIM), "ctx2": stage_xbrl.build_context(fin2, f2, DIM)}


def test_fin_periods_old_rows_unchanged_except_the_latest_diagnostics(runs):
    rec = append_only.compare_table(runs["fin1"], runs["fin2"], append_only.KEYS["fin_periods"])
    assert rec["old_rows_missing"] == 0 and rec["rows_added"] > 0                    # 2017 Q4 and FY, 2018 Q1
    assert rec["old_rows_unchanged"], rec["columns_differing"]
    # the restatement of 2017 Q1 is visible, but only in the diagnostics
    assert set(rec["columns_differing"]) <= append_only.DIAGNOSTIC and "revenue_latest" in rec["columns_differing"]
    assert append_only.first_reported_changes(runs["fin1"], runs["fin2"]) == {}


def test_as_of_is_identical_at_every_t0_known_at_t1(runs):
    days = pd.date_range("2016-04-01", T1, freq="7D").date.tolist() + [T1]
    for day in days:
        a = xbrl.as_of(runs["fin1"], CIK, day, ("Q", "FY"))
        b = xbrl.as_of(runs["fin2"], CIK, day, ("Q", "FY"))
        # compared as stored (pyarrow: a missing value is null whether pandas holds it as None or NaN)
        rec = append_only.compare_table(a, b, append_only.KEYS["fin_periods"])
        assert len(a) == len(b) and rec["old_rows_missing"] == 0 and rec["columns_differing"] == {}, (day, rec)
    assert len(xbrl.as_of(runs["fin1"], CIK, T1)) == 7                              # 2016 Q1-Q4, 2017 Q1-Q3


def test_filing_context_identical_for_filings_known_at_t1(runs):
    rec = append_only.compare_table(runs["ctx1"], runs["ctx2"], append_only.KEYS["filing_context"])
    assert rec["old_rows_missing"] == 0 and rec["rows_added"] == 4                 # a17k, a18q1 and their 8-Ks
    assert rec["columns_differing"] == {} and rec["old_rows_unchanged"]
    old = runs["ctx1"].set_index("accession")
    assert old.loc["a17q3", "n_quarters_history"] == 7                              # the features are not trivially empty


def test_a_first_reported_value_that_changes_is_caught(monkeypatch, runs):
    fin2 = _stage_c(monkeypatch, _snapshot(_items(gp_override={("a17q2", "2017-06-30"): 50.0})))
    rec = append_only.compare_table(runs["fin1"], fin2, append_only.KEYS["fin_periods"])
    assert not rec["old_rows_unchanged"] and "gp_first_reported" in rec["columns_differing"]
    assert append_only.first_reported_changes(runs["fin1"], fin2)["gp_first_reported"] >= 1


def test_a_value_that_appears_for_an_old_period_is_caught_but_is_not_a_first_reported_change(monkeypatch):
    """SEC's older snapshot lacked a fact filed before T1 (proc_20261123_r1: Callaway, AAL, Acadia): the old rows differ (reported),
    but no value that existed changed."""
    fin1 = _stage_c(monkeypatch, _snapshot(_items(drop_gp={("a17q2", "2017-06-30")}), T1))
    fin2 = _stage_c(monkeypatch, _snapshot(_items()))
    rec = append_only.compare_table(fin1, fin2, append_only.KEYS["fin_periods"])
    assert not rec["old_rows_unchanged"] and "gp_first_reported" in rec["columns_differing"]
    assert append_only.first_reported_changes(fin1, fin2) == {}


# ---- t0 of the new filings against the audit run (ADR-0019) ----------------------------------------------------------------------
INDEX = '<div class="infoHead">Filing Date</div>\n<div class="info">{d}</div>\n<div class="infoHead">Accepted</div>\n<div class="info">{a}</div>'


def _t0_frame(rows):
    """filings.parquet's t0 columns, through t0.acceptance as stage A computes them: (accession, is_8k, header or index acceptance)."""
    out = []
    for acc, is_8k, when in rows:
        et, _ = t0.acceptance(is_8k, when if is_8k else None, None if is_8k else INDEX.format(d=when[:10], a=when))
        out.append({"accession": acc, "acceptance_et": pd.Timestamp(et), "t0_date": et.date()})
    return pd.DataFrame(out)


def _audit(tmp_path: Path, rows) -> dict:
    p = tmp_path / "t0_acceptance.csv"
    p.write_text("cik,accession,source_type,acceptance_et,t0_date\n" + "".join(f"1,{a},x,{e},{d}\n" for a, e, d in rows))
    return append_only.read_audit_t0(p)


OLD = [("a1", True, "20261020073024"), ("a2", False, "2026-10-28 16:05:11")]


def test_new_filings_have_the_audit_runs_t0(tmp_path):
    new = OLD + [("b1", True, "20261105180102"), ("b2", False, "2026-11-06 06:00:00")]   # b1 accepted after 17:30: t0 is its own day
    audit = _audit(tmp_path, [("a1", "2026-10-20 07:30:24", "2026-10-20"), ("a2", "2026-10-28 16:05:11", "2026-10-28"),
                              ("b1", "2026-11-05 18:01:02", "2026-11-05"), ("b2", "2026-11-06 06:00:00", "2026-11-06")])
    r = append_only.new_filings_t0(_t0_frame(OLD), _t0_frame(new), audit)
    assert r == {"new_filings": 2, "equal_to_audit": 2, "not_in_audit": [], "differ_from_audit": [], "old_filings_t0_moved": [], "ok": True}


def test_new_filings_t0_mismatch_missing_and_moved_are_reported(tmp_path):
    new = [("a1", True, "20261021073024"), OLD[1], ("b1", True, "20261105180102"), ("b2", False, "2026-11-06 06:00:00")]
    audit = _audit(tmp_path, [("b1", "2026-11-05 18:01:02", "2026-11-06")])            # the audit's t0 differs; b2 is not listed
    r = append_only.new_filings_t0(_t0_frame(OLD), _t0_frame(new), audit)
    assert r["differ_from_audit"] == ["b1"] and r["not_in_audit"] == ["b2"] and r["old_filings_t0_moved"] == ["a1"] and not r["ok"]


# ---- the same checks on two real runs (skipped without them) -----------------------------------------------------------------------
OLD_RUN, NEW_RUN = os.environ.get("APPEND_ONLY_OLD_RUN"), os.environ.get("APPEND_ONLY_NEW_RUN")


@pytest.mark.skipif(not (OLD_RUN and NEW_RUN), reason="full-data check: set APPEND_ONLY_OLD_RUN and APPEND_ONLY_NEW_RUN to two run directories")
def test_full_data_increment_is_append_only():
    audit = os.environ.get("APPEND_ONLY_AUDIT_T0")
    r = append_only.compare_runs(Path(OLD_RUN), Path(NEW_RUN), Path(audit) if audit else None)
    if os.environ.get("APPEND_ONLY_OUT"):
        Path(os.environ["APPEND_ONLY_OUT"]).write_text(json.dumps(r, indent=1, default=str) + "\n")
    tables = r["tables"]
    assert all(t["old_rows_missing"] == 0 and not t["columns_removed"] for t in tables.values()), tables
    assert not {"t0_date", "acceptance_et"} & set(tables["filings"]["columns_differing"])
    assert tables["sentences"]["old_rows_unchanged"]
    assert r["first_reported_changed"] == {}
    if audit:
        assert r["t0_vs_audit"]["ok"], r["t0_vs_audit"]
    # filing_context and the other filings / fin_periods columns may differ where SEC's newer snapshot holds facts the older one
    # lacked, or an 8-K's period is matched once its 10-Q arrives (docs/evidence/m5/proc_20261123_r1/checks.md): they are listed in
    # the summary for a person to explain, not failed here.
