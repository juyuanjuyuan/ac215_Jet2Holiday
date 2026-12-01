"""The event table of the trading test (src/eval/trading_events.py, M4-04.4 and M4-04.9; timing rules of M4-04.7 for the table).

Offline: a synthetic label store, prediction file, held-out file, processed run, price folder (made-up returns), factor zips and link
table under tmp_path; for the claims of every family (M4-04.9) a synthetic label_store_v5 file with the M4-12 and M4-13 evidence
tables. The last tests read the committed table `docs/evidence/ms4/trading/` and skip when it is absent."""
import datetime as dt
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from src.eval import sessions
from src.eval import trading_events as te
from src.eval.heldout import sha256
from src.resolve import split

REPO = Path(__file__).resolve().parents[2]
EVIDENCE = REPO / "docs" / "evidence" / "ms4" / "trading"
A, B, C, E = "0000000001", "0000000002", "0000000003", "0000000004"
PRICE_FIRST, PRICE_LAST = dt.date(2022, 1, 3), dt.date(2025, 6, 30)
T = pd.Timestamp
# No outcome, price or factor column may ever be in the table.
FORBIDDEN = {"verdict", "realized", "resolved_at", "fulfilled", "target", "dlyret", "ret", "prc", "price", "car", "mktrf", "rf"}


def _filing(cik, acc, source, at, fy=None, fq=None, basis="periodic_match"):
    return {"cik": cik, "accession": acc, "source_type": source, "fiscal_year": fy, "fiscal_quarter": fq, "period_basis": basis,
            "acceptance_et": T(at)}


FILINGS = [
    # company A: one development claim (d1, FY2023) and three held-out claims
    _filing(A, "A-g1", "8-K-guidance", "2023-02-01 16:05:00"),
    _filing(A, "A-e-2023Q4-pre", "8-K-2.02", "2023-01-15 08:00:00", 2023, 4),            # before t0: never the release
    _filing(A, "A-e-2023Q1", "8-K-2.02", "2023-05-02 07:00:00", 2023, 1),                # another period
    _filing(A, "A-e-2023Q4-early", "8-K-2.02", "2023-12-15 08:00:00", 2023, 4),          # before the period end: reports nothing yet
    _filing(A, "A-e-2023Q4-amb", "8-K-2.02", "2024-01-10 08:00:00", 2023, 4, "periodic_match:ambiguous"),
    _filing(A, "A-e-2023Q4", "8-K-2.02", "2024-02-01 07:00:00", 2023, 4),                # the release: before the open of 2024-02-01
    _filing(A, "A-e-2023Q4-b", "8-K-earnings", "2024-02-01 16:30:00", 2023, 4),          # a second one, later
    _filing(A, "A-10k-2023", "10-K", "2024-02-20 17:00:00", 2023, 4),
    _filing(A, "A-g3", "8-K-guidance", "2025-02-03 06:30:00"),                           # before the open: entry the same day
    _filing(A, "A-e-2025Q1", "8-K-earnings", "2025-05-01 16:10:00", 2025, 1),
    _filing(A, "A-10q-2025Q2", "10-Q", "2025-08-01 16:20:00", 2025, 2),
    _filing(A, "A-e-2025Q4", "8-K-2.02", "2026-02-02 16:05:00", 2025, 4),
    # company B: its price series ends on 2024-03-15
    _filing(B, "B-g1", "8-K-guidance", "2023-03-01 10:00:00"),                           # after the open: entry the next session
    _filing(B, "B-10q-2023Q1", "10-Q", "2023-05-10 16:30:00", 2023, 1),
    _filing(B, "B-g2", "8-K-guidance", "2023-11-01 16:05:00"),
    _filing(B, "B-e-2023Q4", "8-K-2.02", "2024-03-14 16:05:00", 2023, 4),
    # company C has no link; company E's prices start on 2023-03-01
    _filing(C, "C-g1", "8-K-guidance", "2023-02-10 12:00:00"),
    _filing(C, "C-e-2023Q1", "8-K-2.02", "2023-05-05 07:30:00", 2023, 1),
    _filing(E, "E-g1", "8-K-guidance", "2023-03-10 16:05:00"),
    _filing(E, "E-e-2023Q1", "8-K-2.02", "2023-05-05 07:30:00", 2023, 1),
]


def _fin(cik, kind, fy, fq, acc, filed, status="ok"):
    return {"cik": cik, "period_type": kind, "period_status": status, "fiscal_year": fy, "fiscal_quarter": fq,
            "revenue_first_accn": acc, "revenue_first_filed_date": dt.date.fromisoformat(filed)}


FIN = [_fin(A, "FY", 2023, 4, "A-10k-2023", "2024-02-20"), _fin(A, "Q", 2025, 2, "A-10q-2025Q2", "2025-08-01"),
       _fin(A, "Q", 2025, 2, "A-10q-later", "2025-09-01"), _fin(B, "Q", 2023, 1, "B-10q-2023Q1", "2023-05-10"),
       _fin(B, "Q", 2023, 4, "B-10k-other", "2024-03-20"), _fin(B, "FY", 2024, 4, "B-bad", "2025-03-01", "ambiguous"),
       _fin(B, "Q", 2023, None, "B-noq", "2023-06-01"), _fin(A, "H1_YTD", 2023, 2, "A-h1", "2023-08-01")]


def _label(pid, cik, acc, label, t0, fact=None, quantity="level"):
    return {"proposition_id": pid, "cik": cik, "accession": acc, "target_label": label, "quantity": quantity, "guided_low": 100.0,
            "guided_high": 110.0, "company_group": "original_50", "inclusion_prob": 1.0, "fact_accession": fact,
            "processed_run": "proc_test", "label_run_id": "labels_test", "t0_date": dt.date.fromisoformat(t0),
            "resolved_at": dt.date(2024, 3, 1), "reason": None, "verdict": "fulfilled", "realized": 1e12}


LABELS = [
    _label("d1", A, "A-g1", "FY2023", "2023-02-01", "A-10k-2023"),
    _label("d1m2", A, "A-e-2023Q1", "FY2023", "2023-05-02", "A-10k-2023"),               # a later mention of d1: not a row
    _label("d2", B, "B-g1", "FY2023Q1", "2023-03-01", "B-10q-2023Q1"),                   # no earnings 8-K: the fact's filing
    _label("d3", B, "B-g1", "FY2024", "2023-03-01"),                                     # no release and no fact
    _label("d4", B, "B-g2", "FY2023Q4", "2023-11-01", "B-10k-2023"),                     # the series ends inside the window
    _label("d5", C, "C-g1", "FY2023Q1", "2023-02-10"),
    _label("d6", E, "E-g1", "FY2023Q1", "2023-03-10", quantity="yoy_pct"),
    _label("h1", A, "A-g3", "FY2025Q1", "2025-02-03"),                                   # a held-out label row: never read here
]
LABEL_SCHEMA = pa.schema([(c, pa.string()) for c in ("proposition_id", "cik", "accession", "target_label", "quantity")] + [
    ("guided_low", pa.float64()), ("guided_high", pa.float64()), ("company_group", pa.string()), ("inclusion_prob", pa.float64()),
    ("fact_accession", pa.string()), ("processed_run", pa.string()), ("label_run_id", pa.string()), ("t0_date", pa.date32()),
    ("resolved_at", pa.date32()), ("reason", pa.string()), ("verdict", pa.string()), ("realized", pa.float64())])


def _pred(cid, first, as_of, p, source=None, which="development"):
    return {"claim_id": cid, "first_issue_id": first, "split": which, "as_of": as_of, "p_fulfilled": p,
            "model_source": source or f"fold_{as_of[:4]}", "model_version": "m-test"}


PREDICTIONS = [_pred("d1", "d1", "2023-02-01", 0.9), _pred("d1m2", "d1", "2023-02-01", 0.9), _pred("d2", "d2", "2023-03-01", 0.6),
               _pred("d3", "d3", "2023-03-01", 0.3), _pred("d4", "d4", "2023-11-01", 0.7), _pred("d5", "d5", "2023-02-10", 0.5),
               _pred("d6", "d6", "2023-03-10", 0.8), _pred("h1", "h1", "2025-02-03", 0.99, "final", "live")]


def _held(pid, cik, acc, label, t0, p):
    return {"proposition_id": pid, "cik": cik, "accession": acc, "target_label": label, "quantity": "level", "guided_low": 100.0,
            "guided_high": 110.0, "company_group": "added_300", "inclusion_prob": 0.25, "t0_date": T(t0), "candidate_p": p,
            "verdict": "fulfilled", "realized": 1e12, "resolved_at": T("2025-05-02")}     # outcome columns: must not be read


HELDOUT = [_held("h1", A, "A-g3", "FY2025Q1", "2025-02-03", 0.81), _held("h2", A, "A-g3", "FY2025", "2025-02-03", 0.42),
           _held("h3", A, "A-g3", "FY2025Q2", "2025-02-03", 0.55)]

# ---- every family (M4-04.9): a label_store_v5 file as `families.build_table` reads it, and the evidence tables ----------------------
NG_RUN, NN_RUN = "nongaap_actual_test", "non_numeric_test"
FULL_SCHEMA = pa.schema(
    [(c, pa.string()) for c in ("proposition_id", "cik", "accession", "doc_type", "section", "target_label", "comparison_type", "op",
                                "magnitude_source", "conditionality", "verdict", "reason", "quantity", "fact_accession", "label_run_id",
                                "schema_version", "rule_version", "processed_run", "metric_family", "metric_basis", "direction",
                                "company_group", "verdict_source", "dir_verdict", "dir_reason", "dir_quantity", "dir_direction",
                                "dir_window", "source_run", "evidence_accession", "dir_verdict_source")]
    + [("t0_date", pa.date32()), ("resolved_at", pa.date32()), ("dir_resolved_at", pa.date32()), ("guided_low", pa.float64()),
       ("guided_high", pa.float64()), ("inclusion_prob", pa.float64()), ("extractor_tier", pa.int64()), ("realized", pa.float64())])


def _full(pid, cik, acc, label, t0, *, fam="revenue", verdict="fulfilled", resolved="2024-03-01", fact=None, quantity="level",
          op="between", lo=100.0, hi=110.0, tier=3, basis="GAAP", src="xbrl", run=None, evidence=None, dir_verdict="indeterminate",
          dir_resolved=None, dir_quantity=None, dir_window=None):
    """One label_store_v5 row: the columns `families.build_table` and the event table read, and `realized`, which neither may."""
    return {"proposition_id": pid, "cik": cik, "accession": acc, "doc_type": "8-K", "section": "press_release_outlook",
            "target_label": label, "comparison_type": "level", "op": op, "magnitude_source": "stated", "conditionality": "unconditional",
            "verdict": verdict, "reason": None, "quantity": quantity, "fact_accession": fact, "label_run_id": "labels_test",
            "schema_version": "label_store_v5", "rule_version": "resolve_v5", "processed_run": "proc_test", "metric_family": fam,
            "metric_basis": basis, "direction": "increase", "company_group": "original_50", "verdict_source": src,
            "dir_verdict": dir_verdict, "dir_reason": None, "dir_quantity": dir_quantity,
            "dir_direction": "increase" if dir_window else None, "dir_window": dir_window, "source_run": run,
            "evidence_accession": evidence, "dir_verdict_source": "xbrl", "t0_date": dt.date.fromisoformat(t0),
            "resolved_at": dt.date.fromisoformat(resolved) if resolved else None,
            "dir_resolved_at": dt.date.fromisoformat(dir_resolved) if dir_resolved else None, "guided_low": lo, "guided_high": hi,
            "inclusion_prob": 1.0, "extractor_tier": tier, "realized": 1e12}


def _nongaap(pid, cik, acc, label, t0, released, evidence):
    """A non-GAAP claim as v5 holds it: M4-12's verdict from the release it read; quantity and bounds are in its evidence table."""
    return _full(pid, cik, acc, label, t0, fam="other", basis="non_GAAP", resolved=released, quantity=None, lo=None, hi=None,
                 src="company_release", run=NG_RUN, evidence=evidence)


def _statement(pid, cik, acc, t0, resolved, evidence=None, src="sec_filing_text"):
    """A non-numeric claim: M4-13's verdict, from a later SEC filing's text or from the web. No target period, no quantity."""
    return _full(pid, cik, acc, None, t0, fam="none", tier=0, verdict="not_fulfilled", resolved=resolved, quantity=None, op=None,
                 lo=None, hi=None, src=src, run=NN_RUN, evidence=evidence)


FULL_LABELS = [
    # the claims of LABELS, with every column (d1m2 is a later mention of d1's key: not a claim of its own)
    *[_full(r["proposition_id"], r["cik"], r["accession"], r["target_label"], r["t0_date"].isoformat(), fact=r["fact_accession"],
            quantity=r["quantity"], resolved="2025-05-02" if r["proposition_id"] == "h1" else "2024-03-01") for r in LABELS],
    _full("d7", A, "A-g1", "FY2023Q1", "2023-02-01", quantity="yoy_pct"),                 # revenue that group A did not score
    _full("old", A, "A-g0", "FY2018", "2018-02-01", resolved="2019-02-01"),               # issued before the first fold: not a row
    _full("g1", A, "A-g1", "FY2023", "2023-02-01", fam="gross_margin", fact="A-10k-2023", quantity="gm_level_pct", lo=40.0, hi=42.0),
    _full("k1", B, "B-g1", "FY2023Q1", "2023-03-01", fam="capex", fact="B-10q-2023Q1", quantity="capex_level_usd"),
    _nongaap("n1", A, "A-g1", "FY2023", "2023-02-01", "2024-02-01", "A-e-2023Q4-b"),      # M4-12 read the later of two releases
    _nongaap("n2", B, "B-g1", "FY2023Q1", "2023-03-01", "2023-05-10", "B-10q-2023Q1"),    # no earnings 8-K: the release M4-12 read
    _full("x1", A, "A-g1", None, "2023-02-01", verdict="indeterminate", resolved=None, tier=2, dir_verdict="fulfilled",
          dir_resolved="2024-02-20", dir_quantity="window_4q_yoy_pct", dir_window="FY2023Q1-FY2023Q4"),
    _statement("s1", A, "A-g1", "2023-02-01", "2023-05-02", "A-e-2023Q1"),               # a filing of the processed run
    _statement("s2", B, "B-g1", "2023-03-01", "2023-07-04", src="web"),                  # a web page dated on a holiday
    _statement("s3", B, "B-g1", "2023-03-01", "2023-06-01", "X-outside"),                # a filing the processed run does not hold
]
NONGAAP_ROWS = [("n1", "2023-02-01", "FY2023", "eps", "level", "between", "1.0", "1.2", "fulfilled", "2024-02-01"),
                ("n2", "2023-03-01", "FY2023Q1", "adjusted_ebitda", "level", "at_least", "5.0", "", "fulfilled", "2023-05-10")]
STATEMENT_ROWS = [("s1", "2023-02-01", "deal_closing", "not_fulfilled", "2023-05-02", "False"),
                  ("s2", "2023-03-01", "product_launch", "not_fulfilled", "2023-07-04", "False"),
                  ("s3", "2023-03-01", "deal_closing", "not_fulfilled", "2023-06-01", "False")]
FAMILY_OF = {**{f"d{i}": "revenue" for i in range(1, 8)}, "g1": "gross_margin", "k1": "capex", "n1": "nongaap", "n2": "nongaap",
             "x1": "directional", "s1": "non_numeric", "s2": "non_numeric", "s3": "non_numeric"}


def make_family(tmp: Path, *, labels=None, **over) -> dict:
    """`make` on the label_store_v5 file, with the evidence tables: the arguments of `te.build` for the claims of every family."""
    a = make(tmp, **over)
    pq.write_table(pa.Table.from_pylist(labels if labels is not None else FULL_LABELS, schema=FULL_SCHEMA), a["labels"])
    cols = te.families.NONGAAP_COLUMNS
    pd.DataFrame(NONGAAP_ROWS, columns=cols).to_csv(tmp / "nongaap_full.csv", index=False)
    pd.DataFrame([], columns=cols + ["direction"]).to_csv(tmp / "nongaap_direction.csv", index=False)
    pd.DataFrame(STATEMENT_ROWS, columns=te.families.NON_NUMERIC_COLUMNS).to_csv(tmp / "non_numeric.csv", index=False)
    return {**a, "family_tables": {"non_numeric": [tmp / "non_numeric.csv"], "nongaap_full": tmp / "nongaap_full.csv",
                                   "nongaap_direction": [tmp / "nongaap_direction.csv"]}}


def family_predictions(path: Path, rows=None) -> Path:
    """A `families run`'s predictions.parquet: the kept model's column, another model's, and the outcome, which is never read."""
    rows = rows if rows is not None else [(c, f, 2023, 0.05 * (i + 1)) for i, (c, f) in enumerate(sorted(FAMILY_OF.items()))]
    P = pd.DataFrame(rows, columns=["proposition_id", "family", "fold", te.FAMILY_P])
    P["p_fam_platt"], P["y"], P["resolved_at"] = 0.5, 1, T("2024-03-01")
    P.to_parquet(path, index=False)
    return path


LINKS = [(A, "10001", "true", "1990-01-01", ""), (A, "10009", "false", "1990-01-01", ""), (B, "10002", "true", "2000-01-01", ""),
         (E, "10004", "true", "2023-03-01", ""), (C, "", "true", "", "")]
PRICE_RANGES = {A: ("10001", PRICE_FIRST, PRICE_LAST), B: ("10002", PRICE_FIRST, dt.date(2024, 3, 15)),
                E: ("10004", dt.date(2023, 3, 1), PRICE_LAST)}
MISSING_RETURN = {A: "2023-06-15"}          # a halt: the row is there, the return is not


def _factor_zip(path: Path, days: pd.DatetimeIndex) -> None:
    text = "This file was created for a test\n\n,Mkt-RF,SMB\n" + "".join(f"{d:%Y%m%d},   0.01,  -0.02\n" for d in days) + "\nCopyright\n"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(path.stem + ".csv", text)


def make(tmp: Path, *, labels=None, predictions=None, heldout=None, filings=None, fin=None, factor_last=None) -> dict:
    """Write the synthetic inputs under `tmp` and return the arguments of `te.build`."""
    proc = tmp / "proc_test"
    proc.mkdir(parents=True)
    f = pd.DataFrame(filings if filings is not None else FILINGS)
    f["fiscal_year"], f["fiscal_quarter"] = f.fiscal_year.astype("Int64"), f.fiscal_quarter.astype("Int64")
    f["acceptance_et"] = f.acceptance_et.astype("datetime64[us]")
    f.to_parquet(proc / "filings.parquet", index=False)
    q = pd.DataFrame(fin if fin is not None else FIN)
    q["fiscal_year"], q["fiscal_quarter"] = q.fiscal_year.astype("Int64"), q.fiscal_quarter.astype("Int64")
    q.to_parquet(proc / "fin_periods.parquet", index=False)
    pd.DataFrame({"cik": [A, B, C, E], "fye_month": [12, 12, 12, 12]}).to_parquet(proc / "dim_company.parquet", index=False)
    pq.write_table(pa.Table.from_pylist(labels if labels is not None else LABELS, schema=LABEL_SCHEMA), tmp / "labels.parquet")
    pd.DataFrame(predictions if predictions is not None else PREDICTIONS).to_parquet(tmp / "predictions.parquet", index=False)
    pd.DataFrame(heldout if heldout is not None else HELDOUT).to_parquet(tmp / "claims.parquet", index=False)
    crsp = tmp / "crsp"
    for cik, (permno, first, last) in PRICE_RANGES.items():
        days = sessions.session_days(first, last)
        ret = np.full(len(days), 0.001)
        ret[0] = np.nan
        if cik in MISSING_RETURN:
            ret[days == T(MISSING_RETURN[cik])] = np.nan
        old = pd.DataFrame({"permno": permno, "dlycaldt": days.strftime("%Y-%m-%d"), "dlyret": ret})
        (crsp / cik / "2026-10-14").mkdir(parents=True)
        old[old.dlycaldt <= "2024-12-31"].to_csv(crsp / cik / "2026-10-14" / "daily.csv", index=False)     # an earlier, shorter snapshot
        (crsp / cik / "2026-11-18").mkdir()
        old.to_csv(crsp / cik / "2026-11-18" / "daily.csv", index=False)
    fdir = tmp / "factors" / "2026-11-24"
    fdir.mkdir(parents=True)
    (tmp / "factors" / "2026-10-09").mkdir()                                                               # an older snapshot: not read
    for name in te.FACTOR_FILES.values():
        _factor_zip(fdir / name, sessions.session_days(PRICE_FIRST, factor_last or PRICE_LAST))
    pd.DataFrame(LINKS, columns=["cik10", "permno", "primary", "link_start", "link_end"]).to_csv(tmp / "links.csv", index=False)
    return {"labels": tmp / "labels.parquet", "predictions": tmp / "predictions.parquet", "heldout_file": tmp / "claims.parquet",
            "processed": proc, "crsp_dir": crsp, "factors_dir": tmp / "factors", "links": [tmp / "links.csv"]}


@pytest.fixture
def built(tmp_path):
    ev, parts = te.build(**make(tmp_path))
    return ev.set_index("claim_id"), parts


def day(x) -> pd.Timestamp:
    return T(x)


# ---- timing -------------------------------------------------------------------------------------------------------------------------
def test_one_row_per_claim_in_both_splits(built):
    ev, parts = built
    assert sorted(ev.index) == ["d1", "d2", "d3", "d4", "d5", "d6", "h1", "h2", "h3"]            # the mention d1m2 is not a row
    assert ev.split.to_dict() == {**{f"d{i}": "development" for i in range(1, 7)}, **{f"h{i}": "heldout" for i in range(1, 4)}}
    assert parts["claims"]["prediction_rows_not_read"] == {"live": 1} and parts["claims"]["mentions"] == 7
    assert ev.loc["h1", "p"] == 0.81 and ev.loc["h1", "p_source"] == "heldout_a0"                # not the live row's 0.99
    assert ev.loc["d1", "p"] == 0.9 and ev.loc["d1", "p_source"] == "fold_2023"


def test_release_is_the_first_earnings_8k_of_the_period_after_t0_and_the_period_end(built):
    ev, parts = built
    r = ev.loc["d1"]
    assert (r.release_accession, r.release_basis, r.release_source_type) == ("A-e-2023Q4", "earnings_8k", "8-K-2.02")
    assert (r.target_fy, r.target_fq, bool(r.target_is_fy), r.period_end) == (2023, 4, True, day("2023-12-31"))
    assert r.release_at == T("2024-02-01 07:00:00") and r.t0_at == T("2023-02-01 16:05:00")
    # the 8-K of 2023-01-15 is before t0, the one of 2023-12-15 before the period end; the ambiguous one is no candidate at all
    assert parts["checks"]["release_candidates_not_after_t0"] == 1
    assert parts["checks"]["release_candidates_not_after_period_end"] == 1


def test_day0_is_the_first_session_that_opens_after_the_release(built):
    ev, _ = built
    assert list(ev.loc["d1", ["day0", "day1", "day2"]]) == [day("2024-02-01"), day("2024-02-02"), day("2024-02-05")]   # 07:00: same day
    assert ev.loc["h1", "day0"] == day("2025-05-02") and ev.loc["h1", "day2"] == day("2025-05-06")                     # 16:10: next day
    cal = sessions.Sessions()
    assert ev.loc["d1", "est_first"] == cal.shift("2024-02-01", -250) and ev.loc["d1", "est_last"] == cal.shift("2024-02-01", -30)


def test_entry_is_the_first_session_that_opens_after_the_guidance_filing(built):
    ev, _ = built
    assert ev.loc["d1", "entry_day"] == day("2023-02-02")       # accepted 16:05: the next session
    assert ev.loc["d2", "entry_day"] == day("2023-03-02")       # accepted 10:00, the session was already open
    assert ev.loc["h1", "entry_day"] == day("2025-02-03")       # accepted 06:30: that session
    cal = sessions.Sessions()
    assert ev.loc["d1", "hold_sessions"] == cal.position("2024-02-05") - cal.position("2023-02-02")


def test_without_an_earnings_8k_the_fact_filing_is_the_event(built):
    ev, parts = built
    assert (ev.loc["d2", "release_accession"], ev.loc["d2", "release_basis"]) == ("B-10q-2023Q1", "fact_filing")
    assert ev.loc["d2", "day0"] == day("2023-05-11") and pd.isna(ev.loc["d2", "release_source_type"])
    # a held-out row has no fact_accession: the processed run's first-reported accession of the period (the earliest filed one)
    assert (ev.loc["h3", "release_accession"], ev.loc["h3", "release_basis"]) == ("A-10q-2025Q2", "fact_filing")
    # on development rows the two sources are compared: d1 and d2 agree, d4's label names another filing
    assert parts["checks"]["fact_accession_of_processed_run"] == {"compared": 3, "equal": 2}


def test_a_claim_without_release_or_fact_keeps_its_row_with_the_reason(built):
    ev, parts = built
    r = ev.loc["d3"]
    assert r.status == "no_resolving_release" and pd.isna(r.day0) and pd.isna(r.hold_sessions) and pd.isna(r.t1_cov)
    assert r.entry_day == day("2023-03-02") and r.target_fy == 2024                # what is known stays
    assert parts["counts"]["status"]["development"] == {"no_resolving_release": 1, "ok": 5}
    assert parts["counts"]["release_basis"] == {"development": {"earnings_8k": 4, "fact_filing": 1},
                                                "heldout": {"earnings_8k": 2, "fact_filing": 1}}


def test_every_event_respects_the_order_of_time(built):
    ev, _ = built
    ok = ev[ev.status == "ok"]
    open_ = pd.Timedelta(hours=9, minutes=30)
    assert (ok.release_at > ok.t0_at).all()
    assert (pd.to_datetime(ok.entry_day) + open_ > ok.t0_at).all()                 # entry strictly after acceptance
    assert (pd.to_datetime(ok.day0) + open_ > ok.release_at).all()
    assert (ok.day0 < ok.day1).all() and (ok.day1 < ok.day2).all() and (ok.est_first < ok.est_last).all() and (ok.est_last < ok.day0).all()
    dev, held = ev[ev.split == "development"], ev[ev.split == "heldout"]
    assert (dev.t0_date < T("2025-01-01")).all() and (held.t0_date >= T("2025-01-01")).all()
    assert (dev.p_source == "fold_" + dev.t0_date.dt.year.astype(str)).all() and (held.p_source == "heldout_a0").all()


# ---- coverage -----------------------------------------------------------------------------------------------------------------------
def test_coverage_reasons(built):
    ev, parts = built
    cov = ev[["t1_cov", "t1_model", "t2_cov"]].astype(object).where(ev[["t1_cov", "t1_model", "t2_cov"]].notna(), None).apply(tuple, axis=1).to_dict()
    assert cov["d1"] == ("covered", "ff3", "missing_return_in_window")             # the halt of 2023-06-15 is in the holding period
    assert cov["d2"] == ("covered", "ff3", "covered")
    assert cov["d4"] == ("series_ends_in_or_before_window", None, "series_ends_in_or_before_window")   # no model without a window
    assert cov["d5"] == ("no_permno", None, "no_permno")
    assert cov["d6"] == ("covered", "market_adjusted", "covered")                  # prices start 2023-03-01: too few returns for a beta
    assert cov["h1"] == ("covered", "ff3", "covered")
    assert cov["h2"] == ("after_price_end", None, "after_price_end") and cov["h3"][0] == "after_price_end"
    assert (ev.loc["d1", "permno"], ev.loc["d6", "permno"]) == ("10001", "10004") and pd.isna(ev.loc["d5", "permno"])
    cal = sessions.Sessions()
    full = len(cal.between(ev.loc["d1", "est_first"], ev.loc["d1", "est_last"]))
    assert full == 221 and ev.loc["d1", "n_est"] == 220 and ev.loc["d2", "n_est"] == 221          # the halt is in d1's beta window
    assert 0 < ev.loc["d6", "n_est"] < te.EST_MIN and ev.loc["d5", "n_est"] == 0
    assert parts["counts"]["t1_cov"]["heldout"] == {"after_price_end": 2, "covered": 1}
    assert parts["counts"]["company_event_days"] == {"development": 5, "heldout": 3}
    assert parts["counts"]["company_event_days_covered_t1"] == {"development": 3, "heldout": 1}


def test_market_data_is_described_by_dates_only(built):
    _, parts = built
    assert parts["market_data"] == {"price_files_by_folder": {"2026-10-14": 3, "2026-11-18": 3}, "companies_with_prices": 3,
                                    "price_last": "2025-06-30", "factor_folder": "2026-11-24",
                                    "factor_last": {"ff3": "2025-06-30", "ff5": "2025-06-30", "mom": "2025-06-30"}}
    n = len(sessions.session_days(PRICE_FIRST, PRICE_LAST))
    assert parts["sessions_check"]["prices"] == {"first": "2022-01-03", "last": "2025-06-30", "sessions": n}


def test_factors_that_end_before_the_prices(tmp_path):
    ev, parts = te.build(**make(tmp_path, factor_last=dt.date(2025, 4, 30)))
    ev = ev.set_index("claim_id")
    assert ev.loc["h1", "t1_cov"] == "after_factor_end" and ev.loc["h1", "t2_cov"] == "after_factor_end"
    assert ev.loc["d1", "t1_cov"] == "covered" and parts["market_data"]["factor_last"]["mom"] == "2025-04-30"


def test_window_reasons():
    cal = sessions.Sessions()
    days = sessions.session_days(dt.date(2024, 1, 2), dt.date(2024, 1, 31)).to_numpy(dtype="datetime64[ns]")
    assert te._window_reason(days, "2024-01-10", "2024-01-12", cal) == "covered"
    assert te._window_reason(days, "2024-01-30", "2024-02-01", cal) == "series_ends_in_or_before_window"
    assert te._window_reason(days, "2023-12-28", "2024-01-03", cal) == "series_starts_in_or_after_window"
    assert te._window_reason(np.delete(days, 5), "2024-01-08", "2024-01-10", cal) == "missing_return_in_window"
    assert te._window_reason(None, "2024-01-10", "2024-01-12", cal) == "no_price_rows"
    assert te._window_reason(days[:0], "2024-01-10", "2024-01-12", cal) == "no_price_rows"


def test_permno_follows_the_link_interval():
    lk = pd.DataFrame({"cik10": [A, A], "permno": ["1", "2"], "start": [T("2000-01-01"), T("2020-01-01")],
                       "end": [T("2019-12-31"), pd.NaT]})
    assert te.permno_at(lk, A, T("2019-06-03")) == "1" and te.permno_at(lk, A, T("2021-06-01")) == "2"
    assert te.permno_at(lk, A, T("1999-06-01")) is None and te.permno_at(lk, B, T("2021-06-01")) is None


def test_without_market_folders_the_table_has_no_coverage(tmp_path):
    a = make(tmp_path)
    ev, parts = te.build(a["labels"], a["predictions"], a["heldout_file"], a["processed"])
    assert parts["market_data"] is None and "sessions_check" not in parts and "t1_cov" not in ev
    t = te.to_table(ev)
    assert t.schema.equals(te.SCHEMA) and t.column("t1_cov").null_count == len(ev)


def test_session_rules_that_disagree_with_the_files_stop_the_build(tmp_path):
    a = make(tmp_path)
    days = sessions.session_days(PRICE_FIRST, PRICE_LAST)
    _factor_zip(a["factors_dir"] / "2026-11-24" / te.FACTOR_FILES["mom"], days[days != T("2024-07-03")])
    with pytest.raises(te.Stop, match="session rules differ from the mom file dates on .'2024-07-03'"):
        te.build(**a)


def test_no_factor_snapshot_stops(tmp_path):
    a = make(tmp_path)
    empty = tmp_path / "none"
    empty.mkdir()
    with pytest.raises(te.Stop, match="no factor snapshot"):
        te.build(**{**a, "factors_dir": empty})


# ---- refusals -----------------------------------------------------------------------------------------------------------------------
def _swap(rows, key, value, **change):
    return [{**r, **change} if r[key] == value else r for r in rows]


@pytest.mark.parametrize("over,message", [
    ({"predictions": _swap(PREDICTIONS, "claim_id", "d2", model_source="fold_2022")}, "not its issue year's rolling fold"),
    ({"predictions": _swap(PREDICTIONS, "claim_id", "d2", model_source="final")}, "not its issue year's rolling fold"),
    ({"predictions": _swap(PREDICTIONS, "claim_id", "d2", as_of="2025-03-01", model_source="fold_2025")}, "issued from 2025-01-01"),
    ({"predictions": _swap(PREDICTIONS, "claim_id", "d1m2", p_fulfilled=0.5)}, "different probabilities"),
    ({"predictions": [p for p in PREDICTIONS if p["split"] == "live"]}, "no development row"),
    ({"predictions": PREDICTIONS + [_pred("dx", "dx", "2023-04-03", 0.5)]}, "7 predicted development claims, 6 label rows"),
    ({"predictions": _swap(PREDICTIONS, "claim_id", "d2", as_of="2023-03-02")}, "as_of is not its claim's t0 date"),
    ({"heldout": _swap(HELDOUT, "proposition_id", "h2", t0_date=T("2024-12-31"))}, "issued before 2025-01-01"),
    ({"heldout": HELDOUT + [HELDOUT[0]]}, "repeated claim"),
    ({"heldout": _swap(HELDOUT, "proposition_id", "h2", candidate_p=None)}, "without a probability"),
    ({"heldout": _swap(HELDOUT, "proposition_id", "h2", proposition_id="d1")}, "in both splits"),
    ({"labels": _swap(LABELS, "proposition_id", "d2", processed_run="proc_other")}, "not on the processed run proc_test"),
    ({"filings": _swap(FILINGS, "accession", "B-g1", acceptance_et=T("2023-03-02 10:00:00"))}, "is not its filing's acceptance date"),
])
def test_inputs_the_table_may_not_be_built_from(tmp_path, over, message):
    with pytest.raises(te.Stop, match=message):
        te.build(**make(tmp_path, **over))


def test_claims_whose_filing_or_period_is_unknown_keep_their_row(tmp_path):
    labels = _swap(_swap(LABELS, "proposition_id", "d5", accession="C-missing"), "proposition_id", "d6", target_label="next year")
    ev, parts = te.build(**make(tmp_path, labels=labels))
    ev = ev.set_index("claim_id")
    assert ev.loc["d5", "status"] == "no_guidance_acceptance_time" and pd.isna(ev.loc["d5", "entry_day"])
    assert ev.loc["d6", "status"] == "no_target_period" and ev.loc["d6", "entry_day"] == day("2023-03-13")
    assert parts["counts"]["status"]["development"] == {"no_guidance_acceptance_time": 1, "no_resolving_release": 1,
                                                        "no_target_period": 1, "ok": 3}


OUTCOME_COLUMNS = {"verdict", "reason", "realized", "resolved_at", "within_range", "above_high", "target_revenue", "target_value",
                   "dir_verdict", "dir_reason", "dir_realized", "dir_resolved_at", "verdict_xbrl", "evidence_quote", "evidence_computed",
                   "withdrawn_at", "y", "p_raw", "base_rate"}


def test_the_module_asks_for_heldout_label_rows_once_and_for_predicates_only():
    """Held-out rows come from the A0 run record and, for V5 and V6 (M4-04.9 (c), ADR-0043 item 8), from one final-evaluation read
    of predicate columns in `heldout_family_claims`; tests/resolve/test_split.py allows the file under ADR-0043."""
    text = (REPO / "src" / "eval" / "trading_events.py").read_text()
    assert len(re.findall(r"final_evaluation\s*=\s*True", text)) == 1 and len(re.findall(r"final_evaluation\s*=", text)) == 1
    calls = re.findall(r"read_split\(([^)]*)", text)
    dev = [c for c in calls if c.startswith('labels_path, "development"')]
    held = [c for c in calls if '"heldout"' in c]
    assert len(dev) == 3 and len(held) == 1 and len(calls) == 4                    # group A's claims, every family's; the held-out read
    assert "purpose=HELDOUT_READ_PURPOSE" in held[0] and "columns=HELDOUT_PREDICATE_COLUMNS" in held[0]
    fn = text[text.index("def heldout_family_claims"):text.index("def with_heldout_families")]
    assert "final_evaluation=True" in fn and "ADR-0043" in fn                       # the read is inside that function, naming its decision
    assert not set(te.HELDOUT_PREDICATE_COLUMNS) & OUTCOME_COLUMNS and not set(te.HELDOUT_FAMILY_FILE_COLUMNS) & OUTCOME_COLUMNS
    assert "ADR-0043" in te.HELDOUT_READ_PURPOSE and "M4-04.9 (c)" in te.HELDOUT_READ_PURPOSE


def test_breakpoints_are_the_development_terciles(built):
    _, parts = built
    b = parts["tercile_breakpoints"]
    lo, hi = np.quantile([0.9, 0.6, 0.3, 0.7, 0.5, 0.8], [1 / 3, 2 / 3])
    assert b["n"] == 6 and b["low"] == round(lo, 6) and b["high"] == round(hi, 6)                 # no held-out probability


# ---- the claims of every family (M4-04.9) -------------------------------------------------------------------------------------------
@pytest.fixture
def family(tmp_path):
    ev, parts = te.build(**make_family(tmp_path))
    return ev.set_index("claim_id"), parts


def test_development_rows_are_the_fold_year_claims_of_every_family(family):
    ev, parts = family
    dev = ev[ev.split == "development"]
    assert dev.family.to_dict() == FAMILY_OF                                       # `old` (issued 2018) and the mention d1m2 are no rows
    assert parts["families"]["claims_in_table"]["revenue"] == 8 and parts["families"]["claims"]["revenue"] == 7
    assert parts["families"]["claims"] == {"revenue": 7, "gross_margin": 1, "capex": 1, "nongaap": 2, "directional": 1, "non_numeric": 3}
    assert (ev[ev.split == "heldout"].family == "revenue").all() and sorted(ev.index[ev.split == "heldout"]) == ["h1", "h2", "h3"]
    # the registered probability stays on the claims group A scored; the others have none, and no family probability was given
    assert dev.p.dropna().to_dict() == {"d1": 0.9, "d2": 0.6, "d3": 0.3, "d4": 0.7, "d5": 0.5, "d6": 0.8}
    assert dev.p_source.dropna().eq("fold_2023").all() and dev.p_source.notna().sum() == 6
    assert ev.p_families.isna().all() and ev.p_families_source.isna().all() and parts["family_probabilities"] is None
    assert parts["tercile_breakpoints"]["n"] == 6 and parts["tercile_breakpoints_families"] is None
    assert parts["counts"]["with_p"] == {"development": 6, "heldout": 3}
    assert parts["counts"]["with_p_families"] == {"development": 0, "heldout": 0}


def test_the_rows_of_the_first_build_do_not_change(tmp_path, family):
    """Group A's claims and the held-out claims get the same events with and without the other families."""
    ev, parts = family
    first, first_parts = te.build(**make(tmp_path / "first"))
    old = te.to_table(first).to_pandas().set_index("claim_id")                     # the table as it is written
    new = te.to_table(ev.reset_index()).to_pandas().set_index("claim_id")
    assert list(new.index[new.p.notna()]) == list(old.index)                       # the same rows in the same order
    pd.testing.assert_frame_equal(new.loc[old.index], old, check_dtype=False)
    assert parts["counts"]["registered"] == first_parts["counts"]["registered"]
    assert parts["counts"]["registered"]["development"]["rows"] == 6 and parts["tercile_breakpoints"] == first_parts["tercile_breakpoints"]


def test_a_claim_with_a_target_period_follows_the_rule_of_section_10(family):
    ev, parts = family
    for cid in ("g1", "n1", "x1"):                                                 # FY2023 of company A: as the revenue claim d1
        assert (ev.loc[cid, "release_accession"], ev.loc[cid, "release_basis"]) == ("A-e-2023Q4", "earnings_8k")
        assert ev.loc[cid, "day0"] == ev.loc["d1", "day0"] == day("2024-02-01") and ev.loc[cid, "entry_day"] == day("2023-02-02")
    # a capex claim without an earnings 8-K: the filing that first reported its fact
    assert (ev.loc["k1", "release_accession"], ev.loc["k1", "release_basis"]) == ("B-10q-2023Q1", "fact_filing")
    # a non-GAAP claim without one: the release M4-12 read
    r = ev.loc["n2"]
    assert (r.release_accession, r.release_basis, r.release_source_type, r.day0) == ("B-10q-2023Q1", "company_release", "10-Q",
                                                                                     day("2023-05-11"))
    # where there is an earnings 8-K it is compared with the release M4-12 read (n1: M4-12 read the later one)
    assert parts["checks"]["nongaap_earnings_8k_is_the_release_m4_12_read"] == {"compared": 1, "equal": 0}
    assert parts["checks"]["fact_accession_of_processed_run"] == {"compared": 3, "equal": 2}       # revenue claims only, as before
    assert ev.loc["n1", "guided_low"] == 1.0 and ev.loc["n1", "quantity"] == "level"               # M4-12's claim side
    assert pd.isna(ev.loc["n2", "guided_high"]) and ev.loc["g1", "guided_high"] == 42.0


def test_a_directional_window_ends_with_its_last_quarter(family):
    ev, _ = family
    r = ev.loc["x1"]
    assert r.target_label == "FY2023Q1-FY2023Q4" and (r.target_fy, r.target_fq, bool(r.target_is_fy)) == (2023, 4, False)
    assert r.period_end == day("2023-12-31") and r.quantity == "window_4q_yoy_pct" and pd.isna(r.guided_low)
    assert te._target("FY2022Q3-FY2023Q2", 12)[:3] == (2023, 2, False) and te._target(None, 12)[0] is None
    assert te._target("FY2023", 12)[:3] == (2023, 4, True) and te._target("next year", 12)[0] is None


def test_a_non_numeric_claim_is_dated_by_the_evidence_its_verdict_cites(family):
    ev, parts = family
    r = ev.loc["s1"]                                                               # a filing of the processed run: its acceptance time
    assert (r.release_accession, r.release_basis, r.release_source_type) == ("A-e-2023Q1", "evidence_filing", "8-K-2.02")
    assert r.release_at == T("2023-05-02 07:00:00") and r.day0 == day("2023-05-02") and r.status == "ok"
    assert pd.isna(r.target_fy) and pd.isna(r.period_end) and pd.isna(r.target_label) and pd.isna(r.quantity)
    r = ev.loc["s2"]                                                               # a web page: its date, here a holiday
    assert r.release_basis == "evidence_date" and pd.isna(r.release_accession) and r.release_at == T("2023-07-04")
    assert list(r[["day0", "day1", "day2"]]) == [day("2023-07-05"), day("2023-07-06"), day("2023-07-07")]
    r = ev.loc["s3"]                                                               # a filing outside the processed run: its date
    assert (r.release_accession, r.release_basis, r.day0) == ("X-outside", "evidence_date", day("2023-06-01"))
    assert parts["counts"]["by_family"]["development"]["non_numeric"]["release_basis"] == {"evidence_date": 2, "evidence_filing": 1}
    assert set(parts["counts"]["by_family"]["development"]) == set(FAMILY_OF.values())
    assert set(parts["counts"]["by_family"]["heldout"]) == {"revenue"}


def test_evidence_that_is_not_after_t0_gives_no_event():
    cal = sessions.Sessions()
    filings = pd.DataFrame([_filing(A, "g", "8-K-guidance", "2023-02-01 16:05:00"), _filing(A, "ev", "10-Q", "2023-02-01 12:00:00")])
    base = {"split": "development", "family": "non_numeric", "cik": A, "guidance_accession": "g", "t0_date": T("2023-02-01"),
            "target_label": None, "fact_accession": None}
    claims = pd.DataFrame([{**base, "claim_id": "early_filing", "evidence_accession": "ev", "evidence_date": pd.NaT},
                           {**base, "claim_id": "same_day", "evidence_accession": None, "evidence_date": T("2023-02-01")},
                           {**base, "claim_id": "next_day", "evidence_accession": "ev", "evidence_date": T("2023-02-02")},
                           {**base, "claim_id": "nothing", "evidence_accession": None, "evidence_date": pd.NaT}])
    ev, _ = te.add_events(claims, filings, pd.DataFrame(FIN), pd.DataFrame({"cik": [A], "fye_month": [12]}), cal)
    ev = ev.set_index("claim_id")
    assert ev.status.to_dict() == {"early_filing": "no_resolving_release", "same_day": "no_resolving_release", "next_day": "ok",
                                   "nothing": "no_resolving_release"}
    assert ev.loc["next_day", "release_basis"] == "evidence_date" and ev.loc["next_day", "day0"] == day("2023-02-02")
    assert ev.loc["next_day", "entry_day"] == day("2023-02-02") and ev.loc["next_day", "hold_sessions"] == 2


def test_every_family_event_respects_the_order_of_time(family):
    ev, _ = family
    ok = ev[ev.status == "ok"]
    open_ = pd.Timedelta(hours=9, minutes=30)
    assert len(ok) == 17 and (ok.release_at > ok.t0_at).all() and (pd.to_datetime(ok.entry_day) + open_ > ok.t0_at).all()
    assert (pd.to_datetime(ok.day0) + open_ > ok.release_at).all() and (ok.hold_sessions > 0).all()
    assert (ev[ev.split == "development"].t0_date < T("2025-01-01")).all()
    assert not set(te.to_table(ev.reset_index()).schema.names) & FORBIDDEN


def test_family_probabilities_are_joined_by_claim(tmp_path):
    a = make_family(tmp_path / "in")
    ev, parts = te.build(**a, family_predictions=family_predictions(tmp_path / "fp.parquet"))
    ev = ev.set_index("claim_id")
    dev = ev[ev.split == "development"]
    assert dev.p_families.notna().all() and (dev.p_families_source == "fold_2023").all()
    assert ev.loc["d1", "p_families"] == 0.05 and ev.loc["d1", "p"] == 0.9         # both: the registered one is not replaced
    assert ev.loc["x1", "p_families"] == pytest.approx(0.75) and pd.isna(ev.loc["x1", "p"])
    assert ev[ev.split == "heldout"].p_families.isna().all()                       # no held-out probability of these models exists
    assert parts["family_probabilities"] == {"model": "unified_tpfn35_platt", "column": "p_uni_tpfn35_platt", "claims": 15}
    lo, hi = np.quantile(dev.p_families.to_numpy(), [1 / 3, 2 / 3])
    b = parts["tercile_breakpoints_families"]
    assert (b["n"], b["low"], b["high"]) == (15, round(float(lo), 6), round(float(hi), 6))
    assert parts["tercile_breakpoints"]["n"] == 6 and parts["counts"]["with_p_families"] == {"development": 15, "heldout": 0}


ROWS = [(c, f, 2023, 0.5) for c, f in sorted(FAMILY_OF.items())]


@pytest.mark.parametrize("rows,message", [
    (ROWS[1:], "15 are in one only|14 claims, the table 15"),
    (ROWS + [("zz", "revenue", 2023, 0.5)], "16 claims, the table 15"),
    (ROWS + [ROWS[0]], "repeat a claim"),
    ([(c, "capex" if c == "g1" else f, y, v) for c, f, y, v in ROWS], "family differs"),
    ([(c, f, 2022 if c == "s1" else y, v) for c, f, y, v in ROWS], "not its issue year's rolling fold"),
    ([(c, f, y, 1.2 if c == "s1" else v) for c, f, y, v in ROWS], "missing or outside"),
    ([(c, f, y, None if c == "s1" else v) for c, f, y, v in ROWS], "missing or outside"),
])
def test_family_predictions_the_table_may_not_be_built_from(tmp_path, rows, message):
    a = make_family(tmp_path / "in")
    with pytest.raises(te.Stop, match=message):
        te.build(**a, family_predictions=family_predictions(tmp_path / "fp.parquet", rows))


def test_family_predictions_of_another_model_stop(tmp_path):
    a = make_family(tmp_path / "in")
    path = family_predictions(tmp_path / "fp.parquet")
    pd.read_parquet(path).drop(columns=[te.FAMILY_P]).to_parquet(path, index=False)
    with pytest.raises(te.Stop, match="has no column .'p_uni_tpfn35_platt'"):
        te.build(**a, family_predictions=path)
    with pytest.raises(te.Stop, match="need the evidence tables"):
        te.build(**make(tmp_path / "first"), family_predictions=path)


@pytest.mark.parametrize("change,message", [
    (lambda rows: _swap(rows, "proposition_id", "d2", verdict="indeterminate"),    # not decided: no claim of the family table
     "1 claims with a group A probability are not in the family table"),
    (lambda rows: _swap(rows, "proposition_id", "d2", metric_family="gross_margin"), "not a revenue claim of the family table"),
    (lambda rows: _swap(rows, "proposition_id", "g1", processed_run="proc_other"), "resolved on .'proc_other', 'proc_test'., not on proc_test"),
    (lambda rows: _swap(rows, "proposition_id", "g1", t0_date=dt.date(2018, 2, 1), resolved_at=dt.date(2018, 6, 1)), None),
])
def test_family_tables_the_table_may_not_be_built_from(tmp_path, change, message):
    a = make_family(tmp_path, labels=change(FULL_LABELS))
    if message is None:                                                            # a claim outside the fold years is only left out
        ev, _ = te.build(**a)
        assert "g1" not in set(ev.claim_id) and len(ev) == 17
        return
    with pytest.raises(te.Stop, match=message):
        te.build(**a)


def test_group_a_claims_must_equal_their_family_rows():
    fam = pd.DataFrame({"claim_id": ["a", "b"], "family": ["revenue", "revenue"], "cik": [A, A], "company_group": "original_50",
                        "inclusion_prob": 1.0, "quantity": "level", "target_label": "FY2023", "guided_low": [1.0, np.nan],
                        "guided_high": 2.0, "guidance_accession": "g", "t0_date": T("2023-02-01"), "fact_accession": [None, "f"],
                        "p": np.nan, "p_source": None})
    a0 = fam.iloc[[1]].assign(p=0.7, p_source="fold_2023")
    out = te.with_group_a(fam, a0).set_index("claim_id")
    assert out.loc["b", "p"] == 0.7 and out.loc["b", "p_source"] == "fold_2023" and pd.isna(out.loc["a", "p"])   # missing bounds equal
    with pytest.raises(te.Stop, match="differ in target_label"):
        te.with_group_a(fam, a0.assign(target_label="FY2024"))
    with pytest.raises(te.Stop, match="differ in guided_low"):
        te.with_group_a(fam, a0.assign(guided_low=3.0))
    with pytest.raises(te.Stop, match="differ in fact_accession"):
        te.with_group_a(fam, a0.assign(fact_accession="other"))


# ---- the held-out claims of M4-15's bundle (M4-04.9 (c)) ------------------------------------------------------------------------------
HELD_FAMILY_LABELS = [
    _full("hg1", A, "A-g3", "FY2025Q1", "2025-02-03", fam="gross_margin", quantity="gm_level_pct", lo=40.0, hi=42.0,
          resolved="2025-05-01"),                                                          # the earnings 8-K of 2025Q1
    _full("hk1", A, "A-g3", "FY2025Q2", "2025-02-03", fam="capex", fact="A-10q-2025Q2", quantity="capex_level_usd",
          resolved="2025-08-01"),                                                          # no earnings 8-K: the filing of its fact
    _full("hx1", A, "A-g3", None, "2025-02-03", verdict="indeterminate", resolved=None, tier=2, dir_verdict="fulfilled",
          dir_resolved="2026-02-02", dir_quantity="window_4q_yoy_pct", dir_window="FY2025Q1-FY2025Q4"),
    _full("hr2", A, "A-g3", "FY2025", "2025-02-03", resolved="2026-02-02", fact="A-10k-2025"),   # revenue that A0 did not score
    _full("hq9", A, "A-g3", "FY2025Q1", "2025-02-03", resolved="2025-05-01"),            # a held-out row the bundle did not score
]
# h1 is A0's held-out claim too: its label row carries the fields of A0's file
BASE_HELD_LABELS = _swap(FULL_LABELS, "proposition_id", "h1", company_group="added_300", inclusion_prob=0.25)


def heldout_families(path: Path, rows=None) -> Path:
    """The bundle's held-out file (PR #261): ids, family, dates, the outcome (never read) and `p_fulfilled`."""
    rows = rows if rows is not None else [("h1", A, "revenue", 0.66), ("hg1", A, "gross_margin", 0.55), ("hk1", A, "capex", 0.22),
                                          ("hx1", A, "directional", 0.77), ("hr2", A, "revenue", 0.88)]
    P = pd.DataFrame(rows, columns=["proposition_id", "cik", "family", "p_fulfilled"])
    P["t0_date"], P["resolved_at"], P["verdict"], P["y"], P["p_raw"] = T("2025-02-03"), T("2025-06-01"), "fulfilled", 1, 0.5
    P.to_parquet(path, index=False)
    return path


def make_heldout(tmp: Path, *, labels=None, **over) -> dict:
    a = make_family(tmp / "in", labels=labels if labels is not None else BASE_HELD_LABELS + HELD_FAMILY_LABELS, **over)
    return {**a, "family_predictions": family_predictions(tmp / "fp.parquet"), "access_log": tmp / "access.jsonl"}


@pytest.fixture
def held_family(tmp_path):
    a = make_heldout(tmp_path)
    ev, parts = te.build(**a, heldout_families=heldout_families(tmp_path / "hf.parquet"))
    return ev.set_index("claim_id"), parts, a


def test_heldout_family_rows_come_from_one_logged_read_of_predicates(held_family):
    ev, parts, a = held_family
    held = ev[ev.split == "heldout"]
    assert sorted(held.index) == ["h1", "h2", "h3", "hg1", "hk1", "hr2", "hx1"]      # hq9 is not a claim the bundle scored
    log = [json.loads(x) for x in a["access_log"].read_text().splitlines()]
    assert len(log) == 1 and log[0]["purpose"] == te.HELDOUT_READ_PURPOSE and log[0]["rows"] == 6   # h1 and the five rows above
    # A0's claim keeps its row and its registered probability, and gains the bundle's
    assert (ev.loc["h1", "p"], ev.loc["h1", "p_source"], ev.loc["h1", "p_families"]) == (0.81, "heldout_a0", 0.66)
    assert ev.loc["h1", "p_families_source"] == "heldout_m415" and ev.loc[["h2", "h3"]].p_families.isna().all()
    fam = held[held.p_families_source == "heldout_m415"]
    assert sorted(fam.index) == ["h1", "hg1", "hk1", "hr2", "hx1"] and fam.loc[["hg1", "hk1", "hr2", "hx1"]].p.isna().all()
    # mapped as the development rows: a directional claim by its window, without bounds
    r = ev.loc["hx1"]
    assert (r.family, r.quantity, r.target_label, r.target_fy, r.target_fq) == ("directional", "window_4q_yoy_pct", "FY2025Q1-FY2025Q4", 2025, 4)
    assert pd.isna(r.guided_low) and (r.release_accession, r.release_basis) == ("A-e-2025Q4", "earnings_8k")
    assert (ev.loc["hg1", "quantity"], ev.loc["hg1", "guided_high"], ev.loc["hg1", "release_accession"]) == ("gm_level_pct", 42.0, "A-e-2025Q1")
    assert (ev.loc["hk1", "release_accession"], ev.loc["hk1", "release_basis"]) == ("A-10q-2025Q2", "fact_filing")
    assert (ev.loc["hr2", "release_accession"], ev.loc["hr2", "release_basis"]) == ("A-e-2025Q4", "earnings_8k")
    hf = parts["heldout_families"]
    assert hf["claims"] == {"revenue": 2, "gross_margin": 1, "capex": 1, "nongaap": 0, "directional": 1, "non_numeric": 0}
    assert hf["a0_claims_also_scored"] == 1 and hf["processed_run"] == ["proc_test"] and hf["purpose"] == te.HELDOUT_READ_PURPOSE
    assert hf["a0_rows_fact_accession_of_processed_run"] == {"compared": 0, "equal": 0}       # h1's label row has no fact filing
    assert parts["counts"]["with_p_families"] == {"development": 15, "heldout": 5} and parts["counts"]["with_p"]["heldout"] == 3
    assert set(parts["counts"]["by_family"]["heldout"]) == {"revenue", "gross_margin", "capex", "directional"}
    assert parts["tercile_breakpoints_families"]["n"] == 15                         # the terciles stay those of development rows
    assert not set(te.to_table(ev.reset_index()).schema.names) & FORBIDDEN
    ok = held[held.status == "ok"]
    assert (ok.release_at > ok.t0_at).all() and (ok.t0_date >= T("2025-01-01")).all()


def test_the_earlier_rows_do_not_change_with_the_heldout_families(tmp_path, held_family):
    ev, parts, a = held_family
    before, before_parts = te.build(**{k: v for k, v in a.items() if k != "access_log"})
    old = te.to_table(before).to_pandas().set_index("claim_id")
    new = te.to_table(ev.reset_index()).to_pandas().set_index("claim_id").loc[old.index]
    new.loc["h1", ["p_families", "p_families_source"]] = old.loc["h1", ["p_families", "p_families_source"]]
    pd.testing.assert_frame_equal(new, old, check_dtype=False)                     # every development row and every A0 row
    reg, reg_before = parts["counts"]["registered"], before_parts["counts"]["registered"]
    assert reg["heldout"]["with_p_families"] == 1 and reg_before["heldout"]["with_p_families"] == 0   # h1 gains the bundle's
    assert {**reg["heldout"], "with_p_families": 0} == reg_before["heldout"] and reg["development"] == reg_before["development"]
    assert parts["tercile_breakpoints"] == before_parts["tercile_breakpoints"]
    assert parts["tercile_breakpoints_families"] == before_parts["tercile_breakpoints_families"]


def test_an_a0_row_reports_whether_its_fact_filing_is_the_label_runs(tmp_path):
    labels = _swap(BASE_HELD_LABELS, "proposition_id", "h1", fact_accession="A-10q-2025Q1")
    fin = FIN + [_fin(A, "Q", 2025, 1, "A-10q-2025Q1", "2025-05-05")]
    a = make_heldout(tmp_path, labels=labels + HELD_FAMILY_LABELS, fin=fin)
    _, parts = te.build(**a, heldout_families=heldout_families(tmp_path / "hf.parquet"))
    assert parts["heldout_families"]["a0_rows_fact_accession_of_processed_run"] == {"compared": 1, "equal": 1}


GOOD = [("h1", A, "revenue", 0.66), ("hg1", A, "gross_margin", 0.55), ("hk1", A, "capex", 0.22), ("hx1", A, "directional", 0.77)]


@pytest.mark.parametrize("rows,labels,message", [
    (GOOD + [("hz9", A, "revenue", 0.5)], None, "1 held-out family claims have no held-out label row"),
    (GOOD + [("d2", B, "revenue", 0.5)], None, "no held-out label row"),          # a development claim is not held-out
    (GOOD + [GOOD[0]], None, "repeat a claim"),
    ([("h1", B, "revenue", 0.66)] + GOOD[1:], None, "CIK differs"),
    ([("h1", A, "capex", 0.66)] + GOOD[1:], None, "not a revenue claim"),
    (GOOD + [("hq9", A, "nongaap", 0.5)], None, "whose readers ran on development claims only"),
    ([("h1", A, "revenue", 1.5)] + GOOD[1:], None, "missing or outside"),
    (GOOD, _swap(BASE_HELD_LABELS, "proposition_id", "h1", guided_high=111.0), "differ in guided_high"),
    (GOOD, _swap(BASE_HELD_LABELS, "proposition_id", "h1", processed_run="proc_other"), "resolved on .'proc_other', 'proc_test'., not on proc_test"),
])
def test_heldout_family_inputs_the_table_may_not_be_built_from(tmp_path, rows, labels, message):
    a = make_heldout(tmp_path, labels=(labels or BASE_HELD_LABELS) + HELD_FAMILY_LABELS)
    with pytest.raises(te.Stop, match=message):
        te.build(**a, heldout_families=heldout_families(tmp_path / "hf.parquet", rows))


def test_heldout_family_dates_must_agree(tmp_path):
    a = make_heldout(tmp_path)
    path = heldout_families(tmp_path / "hf.parquet")
    P = pd.read_parquet(path)
    P.loc[P.proposition_id == "hg1", "t0_date"] = T("2025-02-04")
    P.to_parquet(path, index=False)
    with pytest.raises(te.Stop, match="t0 date differs"):
        te.build(**a, heldout_families=path)
    P.loc[P.proposition_id == "hg1", "t0_date"] = T("2024-12-31")
    P.to_parquet(path, index=False)
    with pytest.raises(te.Stop, match="issued before 2025-01-01"):
        te.build(**a, heldout_families=path)


def test_heldout_families_need_the_development_probabilities(tmp_path):
    a = make_heldout(tmp_path)
    with pytest.raises(te.Stop, match="need the development ones"):
        te.build(**{**a, "family_predictions": None}, heldout_families=heldout_families(tmp_path / "hf.parquet"))
    assert not a["access_log"].exists()                                            # refused before any read


# ---- the command --------------------------------------------------------------------------------------------------------------------
def _argv(a: dict, out: Path, *extra: str) -> list[str]:
    return ["--labels", str(a["labels"]), "--predictions", str(a["predictions"]), "--heldout-claims", str(a["heldout_file"]),
            "--processed", str(a["processed"]), "--crsp-dir", str(a["crsp_dir"]), "--factors-dir", str(a["factors_dir"]),
            "--links", str(a["links"][0]), "--out", str(out), *extra]


@pytest.fixture
def access_log(tmp_path, monkeypatch):
    log = tmp_path / "heldout_access.jsonl"
    log.write_text('{"purpose": "an earlier run"}\n')
    monkeypatch.setattr(split, "ACCESS_LOG", log)
    return log


def test_command_writes_the_table_and_its_manifest(tmp_path, access_log, capsys):
    a = make(tmp_path / "in")
    out = tmp_path / "out"
    assert te.main(_argv(a, out)) == 0
    t = pq.read_table(out / "events.parquet")
    assert t.schema.equals(te.SCHEMA) and t.num_rows == 9 and t.schema.metadata is None
    assert not set(t.schema.names) & FORBIDDEN
    assert t.column("claim_id").to_pylist()[:6] == ["d1", "d5", "d2", "d3", "d6", "d4"]          # development first, by t0
    m = json.loads((out / "manifest.json").read_text())
    assert m["events"] == {"rows": 9, "sha256": sha256(out / "events.parquet"), "columns": te.SCHEMA.names}
    assert m["heldout_access_log_lines"] == {"before": 1, "after": 1} and access_log.read_text().count("\n") == 1
    assert m["inputs"]["labels"]["sha256"] == sha256(a["labels"]) and m["inputs"]["processed_run"] == "proc_test"
    assert set(m["inputs"]["processed"]) == {"dim_company.parquet", "filings.parquet", "fin_periods.parquet"}
    assert m["inputs"]["labels"]["path"] == "labels.parquet"                                      # no path outside the repository
    assert m["counts"]["rows"] == {"development": 6, "heldout": 3} and m["tercile_breakpoints"]["n"] == 6
    assert json.loads(capsys.readouterr().out)["rows"] == {"development": 6, "heldout": 3}
    # a second build of the same inputs is byte-identical, and an existing table is never overwritten
    assert te.main(_argv(a, tmp_path / "again")) == 0
    assert (tmp_path / "again" / "events.parquet").read_bytes() == (out / "events.parquet").read_bytes()
    assert te.main(_argv(a, out)) == 2 and "exists" in capsys.readouterr().err


def test_command_checks_the_pinned_inputs(tmp_path, access_log, capsys):
    a = make(tmp_path / "in")
    proto, frozen = tmp_path / "protocol.yaml", tmp_path / "freeze.json"
    proto.write_text(yaml.safe_dump({"labels": {"sha256": sha256(a["labels"])}}))
    frozen.write_text(json.dumps({"files": {"predictions.parquet": {"sha256": sha256(a["predictions"])}}}))
    pins = ("--protocol", str(proto), "--freeze-manifest", str(frozen))
    assert te.main(_argv(a, tmp_path / "ok", *pins)) == 0
    assert json.loads((tmp_path / "ok" / "manifest.json").read_text())["inputs"]["pinned_by"] == {"labels": "protocol.yaml",
                                                                                               "predictions": "freeze.json"}
    proto.write_text(yaml.safe_dump({"labels": {"sha256": "0" * 64}}))
    assert te.main(_argv(a, tmp_path / "bad1", *pins)) == 1 and "is not the label file" in capsys.readouterr().err
    proto.write_text(yaml.safe_dump({"labels": {"sha256": sha256(a["labels"])}}))
    frozen.write_text(json.dumps({"files": {"predictions.parquet": {"sha256": "0" * 64}}}))
    assert te.main(_argv(a, tmp_path / "bad2", *pins)) == 1 and "is not the predictions file" in capsys.readouterr().err
    assert not (tmp_path / "bad1").exists() and not (tmp_path / "bad2").exists()


def _family_argv(a: dict, out: Path, *extra: str) -> list[str]:
    t = a["family_tables"]
    return _argv(a, out, "--non-numeric", *map(str, t["non_numeric"]), "--nongaap-full", str(t["nongaap_full"]),
                 "--nongaap-direction", *map(str, t["nongaap_direction"]), *extra)


def test_command_for_every_family(tmp_path, access_log, capsys):
    a = make_family(tmp_path / "in")
    out = tmp_path / "out"
    assert te.main(_family_argv(a, out)) == 0
    t = pq.read_table(out / "events.parquet")
    assert t.schema.equals(te.SCHEMA) and t.num_rows == 18 and not set(t.schema.names) & FORBIDDEN
    assert t.column("p_families").null_count == 18 and t.column("p").null_count == 9
    m = json.loads((out / "manifest.json").read_text())
    assert m["task"] == "M4-04.4, M4-04.9" and m["heldout_access_log_lines"] == {"before": 1, "after": 1}
    assert m["inputs"]["family_tables"]["non_numeric"] == [{"path": "non_numeric.csv", "sha256": sha256(tmp_path / "in" / "non_numeric.csv")}]
    assert m["inputs"]["family_predictions"] is None and m["family_probabilities"] is None
    assert m["families"]["claims"]["non_numeric"] == 3 and m["families"]["source_runs"]["nongaap_full"] == [NG_RUN]
    assert m["counts"]["rows"] == {"development": 15, "heldout": 3} and m["counts"]["registered"]["development"]["rows"] == 6
    capsys.readouterr()
    assert te.main(_family_argv(a, tmp_path / "again")) == 0                      # byte-identical rebuild
    assert (tmp_path / "again" / "events.parquet").read_bytes() == (out / "events.parquet").read_bytes()
    # the first build's command still gives group A's claims only, with nothing recorded about families
    assert te.main(_argv(a, tmp_path / "first")) == 0
    m1 = json.loads((tmp_path / "first" / "manifest.json").read_text())
    assert m1["counts"]["rows"] == {"development": 6, "heldout": 3} and m1["families"] is None and m1["inputs"]["family_tables"] is None


def test_command_checks_the_family_predictions_against_the_run_record(tmp_path, access_log, capsys):
    a = make_family(tmp_path / "in")
    fp = family_predictions(tmp_path / "fp.parquet")
    record = tmp_path / "run.json"
    record.write_text(json.dumps({"runs": [{"run_id": "a", "predictions_sha256": "0" * 64}, {"run_id": "b", "predictions_sha256": sha256(fp)}]}))
    pins = ("--family-predictions", str(fp), "--family-run", str(record))
    assert te.main(_family_argv(a, tmp_path / "ok", *pins)) == 0
    m = json.loads((tmp_path / "ok" / "manifest.json").read_text())
    assert m["inputs"]["family_predictions"] == {"path": "fp.parquet", "sha256": sha256(fp)}
    assert m["inputs"]["pinned_by"] == {"family_predictions": "run.json"} and m["counts"]["with_p_families"]["development"] == 15
    assert m["tercile_breakpoints_families"]["n"] == 15 and m["family_probabilities"]["model"] == te.FAMILY_MODEL
    record.write_text(json.dumps({"runs": [{"run_id": "a", "predictions_sha256": "0" * 64}]}))
    assert te.main(_family_argv(a, tmp_path / "bad", *pins)) == 1 and "is not a predictions file of" in capsys.readouterr().err
    assert te.main(_family_argv(a, tmp_path / "bad", "--family-run", str(record))) == 1 and not (tmp_path / "bad").exists()


def test_command_reads_the_heldout_predicates_once_and_checks_the_run_record(tmp_path, access_log, capsys):
    a = make_heldout(tmp_path)
    fp, hf = a["family_predictions"], heldout_families(tmp_path / "hf.parquet")
    fam_run, m415_run = tmp_path / "fam_run.json", tmp_path / "m415_run.json"
    fam_run.write_text(json.dumps({"runs": [{"run_id": "b", "predictions_sha256": sha256(fp)}]}))
    record = {"status": "ok", "labels": {"sha256": sha256(a["labels"])}, "output_files": {"predictions.parquet": sha256(hf)}}
    m415_run.write_text(json.dumps(record))
    pins = ("--family-predictions", str(fp), "--family-run", str(fam_run), "--heldout-families", str(hf),
            "--heldout-families-run", str(m415_run))
    assert te.main(_family_argv(a, tmp_path / "ok", *pins)) == 0
    m = json.loads((tmp_path / "ok" / "manifest.json").read_text())
    assert m["heldout_access_log_lines"] == {"before": 1, "after": 2}
    assert json.loads(access_log.read_text().splitlines()[-1])["purpose"] == te.HELDOUT_READ_PURPOSE
    assert m["inputs"]["heldout_families"] == {"path": "hf.parquet", "sha256": sha256(hf)}
    assert m["inputs"]["pinned_by"] == {"family_predictions": "fam_run.json", "heldout_families": "m415_run.json"}
    assert m["counts"]["with_p_families"] == {"development": 15, "heldout": 5} and m["heldout_families"]["a0_claims_also_scored"] == 1
    capsys.readouterr()
    for change, message in ((("output_files", {"predictions.parquet": "0" * 64}), "is not the predictions file of"),
                            (("labels", {"sha256": "0" * 64}), "is not the label file of"), (("status", "failed"), "did not finish")):
        m415_run.write_text(json.dumps({**record, change[0]: change[1]}))
        assert te.main(_family_argv(a, tmp_path / "bad", *pins)) == 1 and message in capsys.readouterr().err
    assert access_log.read_text().count("\n") == 2 and not (tmp_path / "bad").exists()             # refused before any read
    with pytest.raises(SystemExit):
        te.main(_family_argv(a, tmp_path / "half", "--heldout-families", str(hf), "--heldout-families-run", str(m415_run)))
    assert "need --family-predictions" in capsys.readouterr().err


def test_command_stops_when_the_heldout_read_is_not_the_one_expected(tmp_path, access_log, monkeypatch, capsys):
    a = make_heldout(tmp_path)
    hf = heldout_families(tmp_path / "hf.parquet")
    m415_run = tmp_path / "m415_run.json"
    m415_run.write_text(json.dumps({"status": "ok", "labels": {"sha256": sha256(a["labels"])},
                                    "output_files": {"predictions.parquet": sha256(hf)}}))
    real = te.build

    def build_and_read_twice(*args, **kw):
        out = real(*args, **kw)
        access_log.write_text(access_log.read_text() + '{"purpose": "another read"}\n')
        return out

    monkeypatch.setattr(te, "build", build_and_read_twice)
    argv = _family_argv(a, tmp_path / "out", "--family-predictions", str(a["family_predictions"]), "--heldout-families", str(hf),
                        "--heldout-families-run", str(m415_run))
    assert te.main(argv) == 1 and "grew by 2 lines during the build, not 1" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("extra", [("--non-numeric", "x.csv"), ("--family-predictions", "fp.parquet"), ("--family-run", "run.json")])
def test_command_refuses_half_of_the_family_inputs(tmp_path, access_log, extra, capsys):
    a = make(tmp_path / "in")
    with pytest.raises(SystemExit) as stop:
        te.main(_argv(a, tmp_path / "out", *extra))
    assert stop.value.code == 2 and not (tmp_path / "out").exists()
    assert "go together" in capsys.readouterr().err or extra[0] != "--non-numeric"


def test_command_stops_when_the_access_log_grows(tmp_path, access_log, monkeypatch, capsys):
    a = make(tmp_path / "in")
    real = te.build

    def build_and_read(*args, **kw):
        access_log.write_text(access_log.read_text() + '{"purpose": "a read that must not happen"}\n')
        return real(*args, **kw)

    monkeypatch.setattr(te, "build", build_and_read)
    assert te.main(_argv(a, tmp_path / "out")) == 1
    assert "access log grew" in capsys.readouterr().err and not (tmp_path / "out").exists()


# ---- the committed table (docs/evidence/ms4/trading/) -------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def committed():
    if not (EVIDENCE / "events.parquet").is_file():
        pytest.skip("docs/evidence/ms4/trading/events.parquet is not in this checkout")
    return pd.read_parquet(EVIDENCE / "events.parquet"), json.loads((EVIDENCE / "manifest.json").read_text())


def test_committed_table_is_the_one_its_manifest_describes(committed):
    ev, m = committed
    assert m["events"]["sha256"] == sha256(EVIDENCE / "events.parquet") and m["events"]["rows"] == len(ev)
    assert pq.read_schema(EVIDENCE / "events.parquet").equals(te.SCHEMA) and not set(ev.columns) & FORBIDDEN
    assert m["code"]["uncommitted"] == [] and m["heldout_access_log_lines"]["before"] == m["heldout_access_log_lines"]["after"]
    assert m["counts"]["rows"] == {k: int(v) for k, v in ev.split.value_counts().sort_index().items()}
    assert ev.claim_id.is_unique
    dev, held = ev[ev.split == "development"], ev[ev.split == "heldout"]
    assert m["families"]["claims"] == {f: int(n) for f, n in dev.family.value_counts().items()}
    assert {f: v["rows"] for f, v in m["counts"]["by_family"]["development"].items()} == m["families"]["claims"]
    assert (held.family == "revenue").all() and held.p.notna().all() and held.p_families.isna().all()   # no held-out row of another family
    assert (dev.family[dev.p.notna()] == "revenue").all() and m["counts"]["registered"]["development"]["rows"] == int(dev.p.notna().sum())
    assert (m["family_probabilities"] is None) == bool(dev.p_families.isna().all())
    assert m["family_probabilities"] in (None, {"model": te.FAMILY_MODEL, "column": te.FAMILY_P, "claims": int(dev.p_families.notna().sum())})


def test_the_family_probability_is_the_variant_m4_15_kept_and_serves():
    """M4-04.9: of the four calibrations of the unified TabPFN 3.5 model, `p_families` is the one M4-15's rule kept (the lowest
    claim-weighted Brier, M4-15.10) and the served bundle is fitted with. M4-04 does not choose a calibration."""
    m415 = REPO / "docs" / "evidence" / "m4" / "multi_family"
    selection = json.loads((m415 / "m415_unified_20261124_r1" / "metrics.json").read_text())["selection_by_performance"]
    bundle = json.loads((m415 / "m415_bundle_20261124_r1" / "run.json").read_text())["selection_run"]
    assert te.FAMILY_MODEL == selection["best"] == bundle["kept_model"] == "unified_tpfn35_platt"
    assert min(selection["brier_all_families"], key=selection["brier_all_families"].get) == te.FAMILY_MODEL
    assert te.FAMILY_P == "p_uni_tpfn35_platt"


def test_committed_table_respects_the_timing_rules(committed):
    """M4-04.7 for the event table: entry strictly after acceptance, day 0 after the release, the release after t0, development and
    held-out rows on their own side of 2025-01-01, and every development probability out of sample."""
    ev, m = committed
    cal, open_ = sessions.Sessions(), pd.Timedelta(hours=9, minutes=30)
    t0 = pd.to_datetime(ev.t0_date)
    dev, held = ev.split == "development", ev.split == "heldout"
    assert (dev | held).all() and (t0[dev] < T("2025-01-01")).all() and (t0[held] >= T("2025-01-01")).all()
    scored, fold = ev.p.notna(), "fold_" + t0.dt.year.astype(str)
    assert (ev.p_source[dev & scored] == fold[dev & scored]).all() and (ev.p_source[held] == "heldout_a0").all()
    assert ev.p[scored].between(0, 1).all() and ev.p_source[~scored].isna().all() and (ev.t0_at.dt.normalize() == t0).all()
    fam = ev.p_families.notna()
    assert not (fam & held).any() and (ev.p_families_source[fam] == fold[fam]).all() and ev.p_families[fam].between(0, 1).all()
    assert t0[dev].dt.year.between(2019, 2024).all()                               # a development row is issued in a fold year
    ok = ev[ev.status == "ok"]
    entry, day0, day2 = pd.to_datetime(ok.entry_day), pd.to_datetime(ok.day0), pd.to_datetime(ok.day2)
    assert (entry + open_ > ok.t0_at).all() and (ok.release_at > ok.t0_at).all() and (day0 + open_ > ok.release_at).all()
    assert (ok.release_at.dt.normalize() > pd.to_datetime(ok.period_end))[ok.release_basis == "earnings_8k"].all()
    sess = set(cal.days)
    assert set(entry) <= sess and set(day0) <= sess and set(day2) <= sess
    assert [cal.shift(d, 2) for d in day0.iloc[:200]] == list(day2.iloc[:200])
    assert (ok.hold_sessions == [cal.position(b) - cal.position(a) for a, b in zip(entry, day2)]).all()
    # the breakpoints come from development probabilities only
    lo, hi = np.quantile(ev.p[dev & scored].to_numpy(), [1 / 3, 2 / 3])
    assert m["tercile_breakpoints"] == {**m["tercile_breakpoints"], "n": int((dev & scored).sum()), "low": round(float(lo), 6),
                                        "high": round(float(hi), 6)}


# ---- the table with the held-out claims of M4-15's bundle (M4-04.9 (c)) ------------------------------------------------------------
FAMILIES_HELDOUT = EVIDENCE / "families_heldout"
M415_HELDOUT = REPO / "docs" / "evidence" / "ms4" / "heldout_m415" / "unified"


def test_committed_heldout_family_table_adds_rows_and_changes_none(committed):
    """The table V5 and V6 run on: every row of the first table unchanged (an A0 claim the bundle scored gains `p_families` only),
    and one row per held-out claim of the bundle's evaluation, with its probability."""
    if not (FAMILIES_HELDOUT / "events.parquet").is_file():
        pytest.skip("docs/evidence/ms4/trading/families_heldout/ is not in this checkout")
    old, _ = committed
    new = pd.read_parquet(FAMILIES_HELDOUT / "events.parquet")
    m = json.loads((FAMILIES_HELDOUT / "manifest.json").read_text())
    assert m["events"]["sha256"] == sha256(FAMILIES_HELDOUT / "events.parquet") and m["events"]["rows"] == len(new)
    assert pq.read_schema(FAMILIES_HELDOUT / "events.parquet").equals(te.SCHEMA) and not set(new.columns) & FORBIDDEN
    assert m["code"]["uncommitted"] == [] and new.claim_id.is_unique
    lines = m["heldout_access_log_lines"]
    assert lines["after"] == lines["before"] + 1                                   # the one read of the held-out predicates
    o, n = old.set_index("claim_id"), new.set_index("claim_id")
    assert set(o.index) <= set(n.index)
    same = n.loc[o.index].copy()
    hit = same.p_families_source == te.HELDOUT_FAMILY_SOURCE
    assert (same.split[hit] == "heldout").all() and same.p[hit].notna().all()     # only A0's held-out claims gain it
    same.loc[hit, ["p_families", "p_families_source"]] = o.loc[hit[hit].index, ["p_families", "p_families_source"]]
    pd.testing.assert_frame_equal(same, o)
    added = n.drop(index=o.index)
    assert (added.split == "heldout").all() and added.p.isna().all() and (added.p_families_source == te.HELDOUT_FAMILY_SOURCE).all()
    P = pd.read_parquet(M415_HELDOUT / "predictions.parquet", columns=["proposition_id", "family", "p_fulfilled"])
    fam = n[n.p_families_source == te.HELDOUT_FAMILY_SOURCE]
    assert set(fam.index) == set(P.proposition_id) and fam.p_families.to_dict() == dict(zip(P.proposition_id, P.p_fulfilled))
    assert fam.family.to_dict() == dict(zip(P.proposition_id, P.family)) and not fam.family.isin(te.NO_HELDOUT_FAMILIES).any()
    assert m["inputs"]["heldout_families"] == {"path": "docs/evidence/ms4/heldout_m415/unified/predictions.parquet",
                                               "sha256": sha256(M415_HELDOUT / "predictions.parquet")}
    assert m["inputs"]["pinned_by"]["heldout_families"] == "docs/evidence/ms4/heldout_m415/unified/run.json"
    assert m["tercile_breakpoints_families"] == json.loads((EVIDENCE / "manifest.json").read_text())["tercile_breakpoints_families"]
