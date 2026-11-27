"""M4-15 (src/predict/families.py): the multi-family development table from a label_store_v5 run, its t0 features, the rolling models
and the metrics. Offline: a synthetic v5 label store and evidence tables in a temp dir (no GCS, no gitignored inputs)."""
import datetime as dt
import hashlib
import json
import shutil

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.predict import families as fm
from src.predict import predictor
from src.resolve import split

D = dt.date
NG_RUN, ND_RUN, NN_RUN = "nongaap_actual_fixture", "nongaap_direction_fixture", "non_numeric_fixture"
LSCHEMA = pa.schema([
    ("proposition_id", pa.string()), ("cik", pa.string()), ("accession", pa.string()), ("doc_type", pa.string()), ("section", pa.string()),
    ("t0_date", pa.date32()), ("target_label", pa.string()), ("comparison_type", pa.string()), ("op", pa.string()),
    ("magnitude_source", pa.string()), ("conditionality", pa.string()), ("verdict", pa.string()), ("reason", pa.string()),
    ("quantity", pa.string()), ("guided_low", pa.float64()), ("guided_high", pa.float64()), ("realized", pa.float64()),
    ("period_type", pa.string()), ("fact_accession", pa.string()), ("resolved_at", pa.date32()), ("label_run_id", pa.string()),
    ("schema_version", pa.string()), ("rule_version", pa.string()), ("processed_run", pa.string()),
    ("metric_family", pa.string()), ("metric_basis", pa.string()), ("direction", pa.string()), ("extractor_tier", pa.int64()),
    ("company_group", pa.string()), ("verdict_source", pa.string()), ("verdict_without_withdrawal", pa.string()),
    ("withdrawn_at", pa.date32()), ("dir_verdict", pa.string()), ("dir_reason", pa.string()), ("dir_quantity", pa.string()),
    ("dir_direction", pa.string()), ("dir_window", pa.string()), ("dir_realized", pa.float64()), ("dir_resolved_at", pa.date32()),
    ("source_run", pa.string()), ("verdict_xbrl", pa.string()), ("reason_xbrl", pa.string()), ("evidence_accession", pa.string()),
    ("evidence_url", pa.string()), ("evidence_quote", pa.string()), ("evidence_period", pa.string()), ("evidence_computed", pa.bool_()),
    ("dir_verdict_source", pa.string()), ("claim_id", pa.string()),
])
NG_COLUMNS = ["proposition_id", "cik", "t0_date", "target", "measure", "quantity", "op", "low", "high", "release_accession", "release_t0",
              "raw_span", "verdict", "reason", "realized", "within_range", "actual_period", "actual_basis", "computed", "quote", "note"]
NN_COLUMNS = ["proposition_id", "cik", "t0_date", "stratum", "sentence", "checkable", "not_checkable_reason", "event_type", "event",
              "deadline", "deadline_basis", "verdict", "verdict_source", "source_kind", "outcome", "rule", "evidence_accession",
              "resolved_at", "sec_quote", "purged", "reason"]
# outcome-side label-store columns that define neither y, the outcome date, the split nor the family: scrambling them must change nothing
SCRAMBLE = {"realized": -1e9, "period_type": "Q", "fact_accession": "SCRAMBLED", "verdict_xbrl": "fulfilled", "reason_xbrl": "SCRAMBLED",
            "evidence_accession": "SCRAMBLED", "evidence_url": "SCRAMBLED", "evidence_quote": "SCRAMBLED", "evidence_period": "FY1999",
            "evidence_computed": True, "verdict_without_withdrawal": "fulfilled", "withdrawn_at": D(2016, 1, 1), "dir_realized": 1e9}


def lab(pid, cik, t0, *, fam="revenue", verdict="indeterminate", resolved=None, reason=None, acc=None, label="FY2019", quantity="level",
        op="between", lo=100.0, hi=110.0, tier=3, basis="GAAP", direction="increase", dir_verdict="indeterminate", dir_resolved=None,
        dir_reason=None, dir_quantity=None, dir_direction=None, dir_window=None, realized=None, doc="8-K", src="xbrl", run=None,
        dir_src="xbrl", before=None):
    """One label_store_v5 row (the columns families.py reads, plus outcome-side ones that must never matter). `src` / `run` are the main
    verdict's source and source run; `before` is the verdict a withdrawal replaced."""
    decided = verdict in fm.Y_OF
    return {"proposition_id": pid, "cik": cik, "accession": acc or f"acc-{pid}", "doc_type": doc, "section": "press_release_outlook",
            "t0_date": t0, "target_label": label, "comparison_type": "level", "op": op, "magnitude_source": "stated",
            "conditionality": "unconditional", "verdict": verdict, "reason": reason, "quantity": quantity, "guided_low": lo,
            "guided_high": hi, "realized": realized, "period_type": "FY" if resolved else None,
            "fact_accession": "f-1" if resolved else None, "resolved_at": resolved, "label_run_id": "labels_fixture_r6",
            "schema_version": "label_store_v5", "rule_version": "resolve_v4", "processed_run": "proc_fixture_r1", "metric_family": fam,
            "metric_basis": basis, "direction": direction, "extractor_tier": tier, "company_group": "original_50",
            "verdict_source": src, "verdict_without_withdrawal": before, "withdrawn_at": resolved if verdict == "withdrawn" else None,
            "dir_verdict": dir_verdict, "dir_reason": dir_reason, "dir_quantity": dir_quantity, "dir_direction": dir_direction,
            "dir_window": dir_window, "dir_realized": 1.0 if dir_resolved else None, "dir_resolved_at": dir_resolved, "source_run": run,
            "verdict_xbrl": "indeterminate" if run else None, "reason_xbrl": "non_gaap_basis" if run else None,
            "evidence_accession": "ev-1" if run and decided else None, "evidence_url": None,
            "evidence_quote": "q" if run and decided else None, "evidence_period": "FY2019" if run and decided else None,
            "evidence_computed": False if run and decided else None, "dir_verdict_source": dir_src, "claim_id": f"claim-{pid}"}


def withdrawn(row, before):
    """The row after a withdrawal (ADR-0022): `withdrawn` with source sec_filing_text; the source run stays."""
    return {**row, "verdict": "withdrawn", "verdict_source": "sec_filing_text", "verdict_without_withdrawal": before, "reason": "withdrawn",
            "withdrawn_at": row["resolved_at"]}


def nglab(pid, cik, t0, verdict, release, *, fam="other", tier=3, op="between"):
    """A non-GAAP claim with a magnitude as v5 holds it: M4-12's verdict over XBRL's indeterminate; no quantity or bounds."""
    src = "company_release"
    return lab(pid, cik, t0, fam=fam, basis="non_GAAP", verdict=verdict, resolved=release, reason=None if verdict != "indeterminate"
               else "release_period_missing", quantity=None, op=op, lo=None, hi=None, tier=tier, src=src, run=NG_RUN)


def ndlab(pid, cik, t0, dir_verdict, release):
    """A direction-only non-GAAP claim: M4-12's direction verdict in `dir_verdict`; the main verdict stays XBRL's indeterminate."""
    return lab(pid, cik, t0, fam="other", basis="non_GAAP", tier=2, reason="tier_below_3", quantity=None, op=None, lo=None, hi=None,
               dir_verdict=dir_verdict, dir_resolved=release, dir_src="company_release", run=ND_RUN)


def nnlab(pid, cik, t0, verdict, resolved, *, src="sec_filing_text", fam="none"):
    """A non-numeric statement: M4-13's verdict over XBRL's indeterminate (tier 0)."""
    return lab(pid, cik, t0, fam=fam, tier=0, verdict=verdict, resolved=resolved, reason="dated_by_deadline", quantity=None, op=None,
               lo=None, hi=None, label=None, src=src, run=NN_RUN)


def ngrow(pid, t0, verdict, release_t0, *, measure="eps", quantity="level", op="between", lo="1.0", hi="1.2", target="FY2019", cik="1"):
    return {"proposition_id": pid, "cik": cik, "t0_date": t0, "target": target, "measure": measure, "quantity": quantity, "op": op,
            "low": lo, "high": hi, "release_accession": "rel-1", "release_t0": release_t0, "raw_span": "span", "verdict": verdict,
            "reason": "", "realized": "1.1", "within_range": "True", "actual_period": target, "actual_basis": "non_GAAP",
            "computed": "False", "quote": "q", "note": "n"}


def nnrow(pid, t0, verdict, resolved, *, purged=False, stratum="deal_closing", cik="1"):
    return {"proposition_id": pid, "cik": cik, "t0_date": t0, "stratum": stratum, "sentence": "we expect to close the deal",
            "checkable": "True", "not_checkable_reason": "", "event_type": "deal_closing", "event": "deal closes", "deadline": "2019-12-31",
            "deadline_basis": "stated_date", "verdict": verdict, "verdict_source": "sec_filing", "source_kind": "sec_filing",
            "outcome": "happened", "rule": "dated_by_deadline", "evidence_accession": "ev-1", "resolved_at": resolved, "sec_quote": "closed",
            "purged": str(purged), "reason": "sec"}


def write_labels(path, rows):
    pq.write_table(pa.Table.from_pylist(rows, schema=LSCHEMA), path)


def write_inputs(tmp_path, label_rows, ng_rows, nd_rows, nn_rows):
    lp = tmp_path / "labels.parquet"
    write_labels(lp, label_rows)
    paths = {"labels": lp}
    for name, rows, cols in (("ng_full", ng_rows, NG_COLUMNS), ("ng_dir", nd_rows, NG_COLUMNS + ["direction"]),
                             ("nn", nn_rows, NN_COLUMNS)):
        p = tmp_path / f"{name}.csv"
        pd.DataFrame(rows, columns=cols).to_csv(p, index=False)
        paths[name] = p
    return paths


A, B = "0000000001", "0000000002"


def table_case(tmp_path, extra=()):
    L = [
        # revenue: r1 (also a directional verdict: one claim, kept in revenue), r1b the same guidance in a later filing (first issue r1)
        lab("r1", A, D(2018, 2, 1), verdict="fulfilled", resolved=D(2019, 2, 1), acc="A1", label="FY2018", realized=111.0,
            dir_verdict="fulfilled", dir_resolved=D(2019, 2, 1), dir_quantity="yoy_pct", dir_direction="increase", dir_window="FY2018"),
        lab("r1b", A, D(2018, 5, 1), verdict="fulfilled", resolved=D(2019, 2, 1), acc="A2", label="FY2018", realized=111.0),
        withdrawn(lab("r2", A, D(2019, 3, 1), verdict="not_fulfilled", resolved=D(2020, 4, 1), label="FY2019"), "not_fulfilled"),
        lab("r3", A, D(2019, 3, 2), reason="fact_missing"),
        # a key whose mentions disagree: dropped
        lab("c1", B, D(2019, 1, 10), verdict="fulfilled", resolved=D(2020, 2, 1), label="FY2019", lo=50.0, hi=60.0),
        lab("c1b", B, D(2019, 4, 10), verdict="not_fulfilled", resolved=D(2020, 2, 1), label="FY2019", lo=50.0, hi=60.0),
        lab("g1", A, D(2019, 2, 1), fam="gross_margin", verdict="not_fulfilled", resolved=D(2020, 2, 1), quantity="gm_level_pct",
            lo=40.0, hi=41.0),
        # capex (ADR-0045): a level in dollars, a share of revenue, and a withdrawal of an indeterminate row (no quantity); the capex
        # statement M4-13 decided goes to non_numeric (k4), the M4-12 capex row is indeterminate (k5)
        lab("k1", B, D(2019, 2, 15), fam="capex", verdict="fulfilled", resolved=D(2020, 2, 20), quantity="capex_level_usd",
            lo=1.8e9, hi=2.0e9),
        lab("k2", B, D(2019, 2, 16), fam="capex", verdict="not_fulfilled", resolved=D(2020, 2, 20), quantity="capex_to_revenue_pct",
            op="=", lo=8.0, hi=8.0),
        withdrawn(lab("k3", A, D(2019, 4, 1), fam="capex", resolved=D(2020, 3, 20), reason="tier_below_3", quantity=None, lo=None,
                      hi=None, tier=2), "indeterminate"),
        nnlab("k4", A, D(2019, 4, 2), "fulfilled", D(2019, 12, 1), fam="capex"),
        nglab("k5", A, D(2019, 4, 3), "indeterminate", None, fam="capex"),
        # directional only (tier 2; no numeric verdict)
        lab("d1", B, D(2019, 4, 1), tier=2, quantity=None, op=None, lo=None, hi=None, reason="tier_below_3", dir_verdict="fulfilled",
            dir_resolved=D(2020, 3, 1), dir_quantity="yoy_pct", dir_direction="increase", dir_window="FY2019"),
        lab("d2", B, D(2019, 5, 1), tier=2, quantity=None, op=None, lo=None, hi=None, reason="tier_below_3",
            dir_reason="target_period_not_reported"),
        # purged (outcome public from 2025) and held-out rows: never in the table (sentinel company 9999999999)
        lab("p1", A, D(2024, 6, 1), verdict="fulfilled", resolved=D(2025, 2, 1), label="FY2024"),
        lab("h1", "9999999999", D(2025, 2, 1), verdict="fulfilled", resolved=D(2025, 9, 1), label="FY2025", realized=1e12),
        # non-GAAP (M4-12): n1 and a later mention n1m that the label store copied the verdict to; n2 direction only; n3 indeterminate;
        # n4 a release from 2025 (purged); n5 withdrawn after its release verdict; n6 a non-GAAP revenue claim (non-GAAP, not revenue)
        nglab("n1", A, D(2019, 5, 1), "fulfilled", D(2019, 8, 1)),
        nglab("n1m", A, D(2019, 6, 1), "fulfilled", D(2019, 8, 1)),
        ndlab("n2", B, D(2019, 6, 1), "not_fulfilled", D(2020, 2, 1)),
        nglab("n3", B, D(2019, 7, 1), "indeterminate", None),
        nglab("n4", B, D(2024, 3, 1), "fulfilled", D(2025, 1, 15)),
        withdrawn(nglab("n5", B, D(2019, 8, 1), "fulfilled", D(2020, 1, 10)), "fulfilled"),
        nglab("n6", A, D(2019, 9, 1), "not_fulfilled", D(2020, 2, 1), fam="revenue"),
        # non-numeric (M4-13): x1 and a later mention x1m; x2 purged (outcome from 2025); x3 unscorable and x4 open keep XBRL's
        # indeterminate; x5 decided from the web
        nnlab("x1", A, D(2019, 1, 15), "fulfilled", D(2019, 9, 1)),
        nnlab("x1m", A, D(2019, 3, 15), "fulfilled", D(2019, 9, 1)),
        nnlab("x2", A, D(2019, 1, 16), "fulfilled", D(2025, 3, 1)),
        lab("x3", A, D(2019, 1, 17), fam="none", tier=0, reason="tier_below_3", quantity=None, op=None, lo=None, hi=None, label=None),
        lab("x4", A, D(2019, 1, 18), fam="none", tier=0, reason="tier_below_3", quantity=None, op=None, lo=None, hi=None, label=None),
        nnlab("x5", B, D(2019, 2, 1), "not_fulfilled", D(2019, 11, 1), src="web"),
        *extra,
    ]
    ng = [ngrow("n1", "2019-05-01", "fulfilled", "2019-08-01", cik="896878"),     # the cik of the evidence table is never used
          ngrow("n3", "2019-07-01", "indeterminate", ""), ngrow("n4", "2024-03-01", "fulfilled", "2025-01-15"),
          ngrow("n5", "2019-08-01", "fulfilled", "2020-02-01"), ngrow("n6", "2019-09-01", "not_fulfilled", "2020-02-01", measure="revenue"),
          ngrow("k5", "2019-04-03", "indeterminate", "", measure="capex")]
    nd = [{**ngrow("n2", "2019-06-03", "not_fulfilled", "2020-02-01", quantity="yoy_pct", op="direction", lo="", hi=""),
           "direction": "increase"}]                                             # t0 differs from the label store's: the label store's wins
    nn = [nnrow("x1", "2019-01-15", "fulfilled", "2019-09-01"), nnrow("x2", "2019-01-16", "fulfilled", "2025-03-01", purged=True),
          nnrow("x3", "2019-01-17", "unscorable", ""), nnrow("x4", "2019-01-18", "open", ""),
          nnrow("x5", "2019-02-01", "not_fulfilled", "2019-11-01", stratum="other_event"), nnrow("k4", "2019-04-02", "fulfilled", "2019-12-01")]
    return write_inputs(tmp_path, L, ng, nd, nn)


def build(paths):
    return fm.build_table(paths["labels"], paths["nn"], paths["ng_full"], paths["ng_dir"])


EXPECTED = {"revenue": ["r1", "r2"], "gross_margin": ["g1"], "capex": ["k1", "k2", "k3"], "nongaap": ["n1", "n2", "n5", "n6"],
            "directional": ["d1"], "non_numeric": ["k4", "x1", "x5"]}


def test_build_table_families_from_the_label_run(tmp_path):
    T, counts = build(table_case(tmp_path))
    assert {f: sorted(T.loc[T.family == f, "proposition_id"]) for f in fm.FAMILIES} == EXPECTED
    y = dict(zip(T.proposition_id, T.y))
    assert [y[p] for p in ("r1", "r2", "g1", "k1", "k2", "k3", "n1", "n2", "n5", "n6", "d1", "x1", "x5", "k4")] == \
        [1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 1, 0, 1]                      # withdrawn counts as not fulfilled (ADR-0035)
    assert counts["source_runs"] == {"nongaap_full": [NG_RUN], "nongaap_direction": [ND_RUN], "non_numeric": [NN_RUN]}
    assert not T.proposition_id.duplicated().any()
    assert counts["overlaps"]["by_families"] == {"revenue + directional": 1}
    assert counts["conflicting_keys"]["revenue"] == 1 and counts["mentions_collapsed"]["revenue"] == 1
    # the label store's later mentions of an M4-12 / M4-13 claim are not claims
    assert counts["other_mentions_dropped"] == {"nongaap": {"fulfilled": 1}, "non_numeric": {"fulfilled": 1}}
    assert counts["verdicts"]["nongaap"] == {"fulfilled": 1, "indeterminate": 2, "not_fulfilled": 2, "withdrawn": 1}
    row = T.set_index("proposition_id")
    # the label store's cik, t0 and outcome date; a withdrawn claim's outcome date is its withdrawal date (not the evidence's release)
    assert row.loc["n1", "cik"] == A and row.loc["n2", "t0_date"] == pd.Timestamp(2019, 6, 1)
    assert row.loc["n5", "resolved_at"] == pd.Timestamp(2020, 1, 10) and row.loc["d1", "resolved_at"] == pd.Timestamp(2020, 3, 1)
    # claim-side fields the label store lacks come from the evidence tables
    assert (row.loc["n1", "measure"], row.loc["n1", "quantity"], row.loc["n1", "low"], row.loc["n1", "high"]) == ("eps", "level", 1.0, 1.2)
    assert row.loc["n2", "ng_direction"] == "increase" and row.loc["n6", "metric_family"] == "revenue"
    assert row.loc["x1", "stratum"] == "deal_closing" and row.loc["x5", "stratum"] == "other_event" and row.loc["d1", "quantity"] == "yoy_pct"
    # nothing from the held-out or purged rows, and every row is a development claim
    assert "9999999999" not in set(T.cik) and not {"h1", "p1", "n4", "x2"} & set(T.proposition_id)
    assert (T.t0_date < pd.Timestamp(2025, 1, 1)).all() and (T.resolved_at < pd.Timestamp(2025, 1, 1)).all()
    assert (T.resolved_at > T.t0_date).all()
    assert counts["label_store"] == {"schema_version": ["label_store_v5"], "rule_version": ["resolve_v4"],
                                     "processed_run": ["proc_fixture_r1"]}


def test_compare_evidence_with_the_label_run_claim_by_claim(tmp_path):
    _, counts = build(table_case(tmp_path))
    c = counts["evidence_vs_label_run"]
    assert c["nongaap_full"]["evidence -> label run"] == {"fulfilled -> fulfilled": 1, "fulfilled -> not_a_development_row": 1,
                                                          "fulfilled -> withdrawn": 1, "indeterminate -> indeterminate": 2,
                                                          "not_fulfilled -> not_fulfilled": 1}
    assert c["nongaap_direction"] == {"claims": 1, "evidence -> label run": {"not_fulfilled -> not_fulfilled": 1},
                                      "same_decided_verdict_outcome_date_differs": 0, "t0_differs": 1}
    assert c["non_numeric"]["evidence -> label run"] == {"fulfilled -> fulfilled": 2, "fulfilled -> not_a_development_row": 1,
                                                         "not_fulfilled -> not_fulfilled": 1, "open -> indeterminate": 1,
                                                         "unscorable -> indeterminate": 1}
    assert c["non_numeric"]["same_decided_verdict_outcome_date_differs"] == 0


def test_capex_family(tmp_path):
    T, counts = build(table_case(tmp_path))
    X = fm.features(T).set_index("proposition_id")
    assert counts["verdicts"]["capex"] == {"fulfilled": 1, "not_fulfilled": 1, "withdrawn": 1}
    assert counts["claims_by_quantity"]["capex"] == {"(missing)": 1, "capex_level_usd": 1, "capex_to_revenue_pct": 1}
    assert X.loc["k1", "range_width"] == pytest.approx(100 * 0.2 / 1.9)        # dollars: percent of the midpoint
    assert X.loc["k2", "range_width"] == 0.0 and np.isnan(X.loc["k3", "range_width"])
    assert X.loc["k4", "family"] == "non_numeric" and X.loc["k4", "metric_family"] == "capex"   # M4-13 decided it: its source wins
    assert "k5" not in X.index                                                    # M4-12's capex row is indeterminate
    assert fm.FAMILIES.index("capex") < fm.FAMILIES.index("nongaap") and "capex" in fm.KEYS
    # capex rows with the cash-flow sign negated to positive bounds (ADR-0045 item 4) and with a missing bound
    assert fm.range_width("capex_level_usd", 1.8, 2.0) == pytest.approx(100 * 0.2 / 1.9)
    assert fm.range_width("capex_yoy_pct", 10.0, 15.0) == 5.0 and np.isnan(fm.range_width("capex_level_usd", np.nan, 2.0))


def test_missing_quantities_are_counted_and_kept(tmp_path):
    """Non-numeric statements carry no quantity by design, and neither does a withdrawn row the rule left indeterminate: they stay in
    their family, are counted, and become the model's level "NA" (models.Prep); nothing sorts str against float."""
    T, counts = build(table_case(tmp_path))
    assert counts["claims_without_quantity"] == {"revenue": 0, "gross_margin": 0, "capex": 1, "nongaap": 0, "directional": 0,
                                                 "non_numeric": 3}
    assert counts["claims_by_quantity"]["non_numeric"] == {"(missing)": 3}
    assert sum(sum(v.values()) for v in counts["claims_by_quantity"].values()) == len(T)
    X = fm.features(T)
    cats, nums = fm.feature_lists(processed=False)
    Z = fm.Binary(cats + ["family"], nums).prep.fit(X).transform(X)
    assert "NA" in list(Z.quantity.cat.categories) and Z.quantity.notna().all()


def test_build_table_stops_on_an_unknown_source(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    stray = {**nglab("zz", A, D(2019, 2, 1), "fulfilled", D(2019, 10, 1)), "source_run": "new_run"}      # a run no evidence table has
    with pytest.raises(SystemExit, match="source run of no evidence table"):
        build(table_case(a, extra=[stray]))
    web_without_run = {**lab("zw", A, D(2019, 2, 2), verdict="fulfilled", resolved=D(2019, 9, 1)), "verdict_source": "web"}
    with pytest.raises(SystemExit, match="does not match their source run"):
        build(table_case(b, extra=[web_without_run]))


def test_feature_lists_hold_no_outcome_column():
    cats, nums = fm.feature_lists(processed=True)
    assert not (set(cats) | set(nums) | {"family"}) & fm.OUTCOME_SIDE
    label_outcomes = {"verdict", "reason", "realized", "resolved_at", "evidence_accession", "evidence_url", "evidence_quote",
                      "evidence_period", "evidence_computed", "source_run", "verdict_source", "verdict_xbrl", "reason_xbrl",
                      "resolved_at_xbrl", "dir_verdict", "dir_reason", "dir_realized", "dir_resolved_at", "dir_verdict_source",
                      "dir_verdict_xbrl", "dir_reason_xbrl", "dir_resolved_at_xbrl", "dir_verdict_without_withdrawal",
                      "dir_resolved_at_without_withdrawal", "dir_withdrawn_at", "verdict_without_withdrawal", "withdrawn_at", "split",
                      "dir_split"}
    m413 = {"event_type", "event", "deadline", "deadline_basis", "checkable", "outcome", "rule", "sec_quote", "purged"}
    assert label_outcomes | m413 | {"release_accession", "release_t0", "period_type"} <= fm.OUTCOME_SIDE


def test_features_never_read_outcome_side_columns(tmp_path):
    paths = table_case(tmp_path)
    cats, nums = fm.feature_lists(processed=False)
    X1 = fm.features(build(paths)[0])
    # scramble every outcome-side column that defines neither y, an outcome date, the split nor the family
    for name, cols in (("ng_full", ["release_accession", "reason", "realized", "within_range", "actual_period", "quote", "note"]),
                       ("ng_dir", ["release_accession", "reason", "realized", "quote", "note"]),
                       ("nn", ["checkable", "not_checkable_reason", "event_type", "event", "deadline", "deadline_basis", "outcome",
                               "rule", "source_kind", "sec_quote", "reason"])):
        d = pd.read_csv(paths[name], dtype=str)
        for c in cols:
            d[c] = "SCRAMBLED"
        d.to_csv(paths[name], index=False)
    t = pq.read_table(paths["labels"]).to_pylist()
    write_labels(paths["labels"], [{**r, **SCRAMBLE} for r in t])
    X2 = fm.features(build(paths)[0])
    pd.testing.assert_frame_equal(X1[["proposition_id", *cats, *nums]], X2[["proposition_id", *cats, *nums]])


def test_a_claims_own_outcome_never_reaches_its_features(tmp_path):
    """Flip one claim per family (verdict, outcome date, realized value, evidence): its y changes, its feature row does not."""
    paths = table_case(tmp_path)
    cats, nums = fm.feature_lists(processed=False)
    X1 = fm.features(build(paths)[0]).set_index("proposition_id")
    flip = {"r2": ("verdict", "fulfilled"), "g1": ("verdict", "fulfilled"), "k1": ("verdict", "not_fulfilled"),
            "n6": ("verdict", "fulfilled"), "x5": ("verdict", "fulfilled"), "d1": ("dir_verdict", "not_fulfilled")}
    rows = []
    for r in pq.read_table(paths["labels"]).to_pylist():
        if r["proposition_id"] in flip:
            col, v = flip[r["proposition_id"]]
            when = "dir_resolved_at" if col == "dir_verdict" else "resolved_at"
            r = {**r, col: v, when: r[when] + dt.timedelta(days=40), "realized": -5.0, "evidence_quote": "other", "verdict_xbrl": v}
            if r["proposition_id"] == "r2":
                r["verdict_source"] = "xbrl"                       # no longer withdrawn: XBRL's own verdict
        rows.append(r)
    write_labels(paths["labels"], rows)
    X2 = fm.features(build(paths)[0]).set_index("proposition_id")
    assert all(X2.loc[p, "y"] == 1 - X1.loc[p, "y"] for p in flip)
    pd.testing.assert_frame_equal(X1.loc[list(flip), cats + nums], X2.loc[list(flip), cats + nums])


def test_track_record_uses_only_outcomes_strictly_before_t0():
    ts = pd.Timestamp
    T = pd.DataFrame({
        "proposition_id": ["a", "b", "c", "d", "e"], "cik": ["1", "1", "1", "1", "2"],
        "family": ["revenue", "nongaap", "revenue", "revenue", "revenue"],
        "t0_date": [ts(2019, 1, 10), ts(2019, 2, 1), ts(2019, 5, 1), ts(2019, 6, 1), ts(2019, 6, 1)],
        "resolved_at": [ts(2019, 3, 1), ts(2019, 5, 1), ts(2019, 8, 1), ts(2019, 9, 1), ts(2019, 12, 1)],
        "y": [1, 0, 1, 0, 1]})
    R = fm.track_record(T).set_index(T.proposition_id)
    # c (t0 2019-05-01): a's outcome (2019-03-01) is used; b's outcome on c's t0 is not; c's own and later outcomes are not
    assert (R.loc["c", "track_n_all"], R.loc["c", "track_share_all"]) == (1, 1.0)
    assert (R.loc["c", "track_n_family"], R.loc["c", "track_share_family"]) == (1, 1.0)
    # d (t0 2019-06-01): a and b (outcome 2019-05-01 < t0); within revenue only a
    assert (R.loc["d", "track_n_all"], R.loc["d", "track_share_all"]) == (2, 0.5)
    assert R.loc["d", "track_n_family"] == 1 and R.loc["d", "known_track_all"] == ts(2019, 5, 1)
    # a: nothing before; e: another company's claims never count
    assert R.loc["a", "track_n_all"] == 0 and np.isnan(R.loc["a", "track_share_all"]) and pd.isna(R.loc["a", "known_track_all"])
    assert R.loc["e", "track_n_all"] == 0
    X = T.join(fm.track_record(T))
    fm.check_point_in_time(X)                                   # passes: every outcome used is before t0
    X.loc[3, "known_track_all"] = X.loc[3, "t0_date"]           # an outcome on t0 would be look-ahead
    with pytest.raises(AssertionError, match="on or after t0"):
        fm.check_point_in_time(X)
    bad = T.copy()
    bad.loc[4, "resolved_at"] = ts(2019, 1, 1)                  # an outcome before its own t0: the claim would count itself
    with pytest.raises(AssertionError, match="not after its t0"):
        fm.track_record(bad)


def test_track_record_matches_a_brute_force_count():
    rng = np.random.default_rng(3)
    n = 300
    t0 = pd.Timestamp(2016, 1, 1) + pd.to_timedelta(rng.integers(0, 2500, n), unit="D")
    T = pd.DataFrame({"proposition_id": [f"p{i}" for i in range(n)], "cik": rng.choice(["1", "2", "3"], n),
                      "family": rng.choice(list(fm.FAMILIES), n), "t0_date": t0,
                      "resolved_at": t0 + pd.to_timedelta(rng.integers(1, 500, n), unit="D"), "y": rng.integers(0, 2, n)},
                     index=rng.permutation(n) + 1000)
    R = fm.track_record(T)
    for i, r in T.iterrows():
        for scope, same in (("all", T.cik == r.cik), ("family", (T.cik == r.cik) & (T.family == r.family))):
            prev = T[same & (T.resolved_at < r.t0_date)]
            assert R.loc[i, f"track_n_{scope}"] == len(prev)
            assert (np.isnan(R.loc[i, f"track_share_{scope}"]) if prev.empty else np.isclose(R.loc[i, f"track_share_{scope}"], prev.y.mean()))
            assert prev.empty or R.loc[i, f"known_track_{scope}"] == prev.resolved_at.max() < r.t0_date


def test_target_kind_and_range_width():
    assert [fm.target_kind(v) for v in ("FY2019", "FY2019Q3", "FY2022H1", "2019", None, np.nan, "")] == \
        ["FY", "Q", "H", "other", "none", "none", "none"]
    assert fm.range_width("level", 95.0, 105.0) == pytest.approx(10.0)          # percent of the midpoint
    assert fm.range_width("yoy_pct", 3.0, 5.0) == 2.0 and fm.range_width("gm_yoy_bps", -150.0, -100.0) == 0.5
    assert np.isnan(fm.range_width("level", np.nan, 5.0)) and np.isnan(fm.range_width("level", -1.0, 1.0))
    assert np.isnan(fm.range_width(None, np.nan, np.nan))                     # no quantity and no bounds (a non-numeric claim)


def test_platt_fit_apply_and_fallbacks():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.05, 0.95, 400)
    y = (rng.uniform(size=400) < 0.5 * p + 0.25).astype(int)    # p is too extreme: Platt shrinks it toward the middle
    c = fm.platt_fit(p, y)
    assert c is not None and 0 < c["coef"] < 1
    q = fm.platt_apply(p, c)
    assert np.all(np.diff(q[np.argsort(p)]) >= 0) and q.min() > 0 and q.max() < 1
    assert fm.platt_fit(p[:29], y[:29]) is None and fm.platt_fit(p, np.ones(400)) is None
    assert np.array_equal(fm.platt_apply(p, None), p)


def test_murphy_decomposition_adds_up():
    rng = np.random.default_rng(1)
    p, y = rng.uniform(size=500), rng.integers(0, 2, 500)
    m = fm.murphy(p, y)
    assert m["reliability"] - m["resolution"] + m["uncertainty"] + m["within_bin"] == pytest.approx(np.mean((p - y) ** 2))
    c = fm.murphy(np.full(500, y.mean()), y)                     # the base rate: perfect reliability, no resolution
    assert c["reliability"] == pytest.approx(0) and c["resolution"] == pytest.approx(0) and c["within_bin"] == pytest.approx(0)
    assert c["uncertainty"] == pytest.approx(np.mean((y.mean() - y) ** 2))


def test_cluster_cis_resamples_companies_like_predictor_cluster_ci():
    rng = np.random.default_rng(2)
    d = pd.DataFrame({"cik": rng.choice([f"c{i}" for i in range(25)], 400), "v": rng.normal(size=400)})
    mine = fm.cluster_cis(d.cik.to_numpy(), {"v": d.v.to_numpy(), "w": 2 * d.v.to_numpy()}, n=500, seed=7)
    assert [round(x, 4) for x in mine["v"]] == predictor.cluster_ci(d, "v", 500, 7)
    assert mine["w"] == pytest.approx([2 * x for x in mine["v"]])      # the same draws for every column: a paired comparison


def _block(mean_lo_hi):
    return {"pooled_minus_family [mean, 95% low, high]": {"platt": mean_lo_hi, "raw": [0.0, -0.01, 0.01]}}


def test_selection_rule():
    win = {"all_families": _block([-0.004, -0.007, -0.001]), "by_family": {"revenue": _block([-0.002, -0.01, 0.006]),
                                                                           "gross_margin": _block([0.01, -0.002, 0.03])}}
    s = fm.selection(win, "platt")
    assert s["pooled_replaces_per_family"] and s["families_worse_with_interval_above_0"] == []
    hurt = {**win, "by_family": {**win["by_family"], "gross_margin": _block([0.02, 0.001, 0.04])}}
    s = fm.selection(hurt, "platt")
    assert not s["pooled_replaces_per_family"] and s["families_worse_with_interval_above_0"] == ["gross_margin"]
    tie = {**win, "all_families": _block([-0.004, -0.007, 0.0005])}
    assert not fm.selection(tie, "platt")["pooled_replaces_per_family"]
    assert not fm.selection(win, "raw")["pooled_replaces_per_family"]


def synthetic_X(seed=0, tiny="directional"):
    """A feature table of the six families, 2016-2024, where y depends on `range_width` and the family (so the models can learn)."""
    rng = np.random.default_rng(seed)
    rows = []
    size = {"revenue": 800, "gross_margin": 250, "capex": 300, "nongaap": 400, "directional": 25, "non_numeric": 500}
    rate = {"revenue": 0.75, "gross_margin": 0.6, "capex": 0.45, "nongaap": 0.8, "directional": 0.7, "non_numeric": 0.72}
    for f, n in size.items():
        if f == tiny:
            n = 25
        t0 = pd.Timestamp(2016, 1, 1) + pd.to_timedelta(rng.integers(0, 9 * 365 - 30, n), unit="D")
        out = t0 + pd.to_timedelta(rng.integers(20, 400, n), unit="D")
        w = rng.exponential(5, n)
        p = np.clip(rate[f] - 0.1 * (w - 5), 0.05, 0.95)
        rows.append(pd.DataFrame({"family": f, "t0_date": t0, "resolved_at": out, "range_width": w,
                                  "y": (rng.uniform(size=n) < p).astype(int), "cik": rng.choice([f"{i:010d}" for i in range(40)], n)}))
    X = pd.concat(rows, ignore_index=True)
    X = X[X.resolved_at < pd.Timestamp(2025, 1, 1)].reset_index(drop=True)
    X["proposition_id"] = [f"p{i}" for i in range(len(X))]
    X["year"] = X.t0_date.dt.year
    for c in fm.CATS:
        X[c] = "a"
    X["quantity"] = rng.choice(["level", "yoy_pct", None], len(X))      # noise, with missing quantities
    X["extractor_tier"] = 3.0
    X = X.join(fm.track_record(X))
    return X


def test_rolling_folds_base_rate_fallback_and_probabilities():
    X = synthetic_X()
    P, info = fm.rolling(X, list(fm.CATS), list(fm.NUMS))
    assert set(P.fold) == set(range(2019, 2025)) and (X.loc[P.index, "year"] == P.fold).all()
    for y in (2019, 2022, 2024):
        for f in fm.FAMILIES:
            known = X[(X.family == f) & (X.resolved_at < pd.Timestamp(y, 1, 1))]
            got = P[(P.fold == y) & (X.loc[P.index, "family"] == f)].p_b0
            assert got.empty or np.allclose(got, known.y.mean())
            assert info[y]["families"][f]["n_train"] == int(((X.family == f) & (X.resolved_at < pd.Timestamp(y - 1, 1, 1))).sum())
    tiny = P[X.loc[P.index, "family"] == "directional"]
    assert (tiny.fam_fit == "b0").all() and np.allclose(tiny.p_fam_raw, tiny.p_b0) and np.allclose(tiny.p_fam_platt, tiny.p_b0)
    for fam in ("revenue", "capex"):
        big = P[X.loc[P.index, "family"] == fam]
        assert (big.fam_fit == "lightgbm").all()
    assert info[2024]["pooled"]["fit"] == "lightgbm"
    for c in fm.MODELS.values():
        v = P[c].dropna()
        assert ((v > 0) & (v < 1)).all()


def test_evaluate_metrics_selection_and_determinism():
    X = synthetic_X(seed=4)
    P, _ = fm.rolling(X, list(fm.CATS), list(fm.NUMS))
    M = fm.evaluate(X, P, n_boot=60, seed=11)
    assert M["all_families"]["n"] == int(P.p_b0.notna().sum()) == sum(b["n"] for b in M["by_family"].values())
    assert set(M["by_family"]) == set(fm.FAMILIES)
    for b in [M["all_families"], *M["by_family"].values()]:
        for m in fm.MODELS:
            mm = b["models"][m]
            assert 0 <= mm["brier"] <= 1 and set(mm["murphy"]) == {"reliability", "resolution", "uncertainty", "within_bin"}
            if m != "b0":
                mean, lo, hi = mm["brier_minus_b0 [mean, 95% low, high]"]
                assert lo <= mean <= hi and mean == pytest.approx(mm["brier"] - b["models"]["b0"]["brier"], abs=2e-6)
    rev = M["by_family"]["revenue"]["models"]
    assert rev["family_raw"]["brier"] < rev["b0"]["brier"]          # the synthetic signal is learnable
    assert M["selection"]["decision"] in ("pooled", "per_family")
    assert set(M["selection"]["primary_platt"]) == {"pooled_minus_family [mean, 95% low, high]", "pooled_lower_with_interval_below_0",
                                                    "families_worse_with_interval_above_0", "pooled_replaces_per_family"}
    assert M["fits"]["directional"] == {"b0": M["by_family"]["directional"]["n"]}
    P2, _ = fm.rolling(X, list(fm.CATS), list(fm.NUMS))
    assert json.dumps(fm.evaluate(X, P2, n_boot=60, seed=11)) == json.dumps(M)


def synthetic_inputs(tmp_path, n_companies=24, seed=5):
    """A v5 label store and evidence tables large enough for the folds to fit, with every family, later mentions of M4-12 / M4-13
    claims, withdrawals, and purged and held-out rows."""
    rng = np.random.default_rng(seed)
    L, ng, nd, nn = [], [], [], []
    k = 0
    for ci in range(n_companies):
        cik = f"{ci + 1:010d}"
        for year in range(2016, 2025):
            for _ in range(3):
                k += 1
                t0 = D(year, int(rng.integers(1, 13)), int(rng.integers(1, 28)))
                out = t0 + dt.timedelta(days=int(rng.integers(30, 420)))
                lo = float(rng.integers(90, 110))
                hi = lo + float(rng.integers(0, 15))
                fulfilled = rng.uniform() < 0.8 - 0.01 * (hi - lo)
                v = "fulfilled" if fulfilled else "not_fulfilled"
                if out >= D(2025, 1, 1):          # read_split purges these
                    L.append(lab(f"r{k}", cik, t0, verdict=v, resolved=out, label=f"FY{year}", lo=lo, hi=hi))
                    continue
                r = lab(f"r{k}", cik, t0, verdict=v, resolved=out, label=f"FY{year}", lo=lo, hi=hi, dir_verdict=v, dir_resolved=out,
                        dir_quantity="yoy_pct", dir_direction="increase", dir_window=f"FY{year}")
                L.append(withdrawn(r, v) if rng.uniform() < 0.05 else r)
                L.append(lab(f"g{k}", cik, t0, fam="gross_margin", verdict=v if rng.uniform() < 0.5 else "indeterminate", resolved=out,
                             label=f"FY{year}Q2", quantity="gm_level_pct", lo=lo / 3, hi=hi / 3))
                L.append(lab(f"c{k}", cik, t0, fam="capex", verdict="fulfilled" if rng.uniform() < 0.45 else "not_fulfilled",
                             resolved=out, label=f"FY{year}", quantity="capex_level_usd", lo=lo * 1e7, hi=hi * 1e7))
                L.append(lab(f"d{k}", cik, t0, tier=2, quantity=None, op=None, lo=None, hi=None, label=None,
                             dir_verdict="fulfilled" if rng.uniform() < 0.7 else "not_fulfilled", dir_resolved=out,
                             dir_quantity="window_4q_yoy_pct", dir_direction="increase", dir_window=f"W{k}"))
                nv = "fulfilled" if rng.uniform() < 0.8 else "not_fulfilled"
                L.append(nglab(f"n{k}", cik, t0, nv, out))
                ng.append(ngrow(f"n{k}", t0.isoformat(), nv, out.isoformat(), lo=str(lo / 100), hi=str(hi / 100), target=f"FY{year}"))
                if rng.uniform() < 0.3 and (t0 + dt.timedelta(days=10)) < out:
                    L.append(nglab(f"n{k}m", cik, t0 + dt.timedelta(days=10), nv, out))      # a later mention of the same claim
                xv = "fulfilled" if rng.uniform() < 0.7 else "not_fulfilled"
                L.append(nnlab(f"x{k}", cik, t0, xv, out))
                nn.append(nnrow(f"x{k}", t0.isoformat(), xv, out.isoformat(), stratum=str(rng.choice(["deal_closing", "other_event"]))))
    L.append(lab("held", "9999999999", D(2025, 3, 1), verdict="not_fulfilled", resolved=D(2025, 10, 1), label="FY2025", realized=-1e9))
    L.append(ndlab("nd1", "0000000001", D(2019, 6, 1), "fulfilled", D(2020, 2, 1)))
    nd.append({**ngrow("nd1", "2019-06-01", "fulfilled", "2020-02-01", quantity="yoy_pct", op="direction", lo="", hi=""),
               "direction": "increase"})
    paths = write_inputs(tmp_path, L, ng, nd, nn)
    dim = pd.DataFrame({"cik": [f"{ci + 1:010d}" for ci in range(n_companies)], "sic2": ["73"] * n_companies,
                        "fye_month": [12] * n_companies})
    (tmp_path / "proc").mkdir()
    dim.to_parquet(tmp_path / "proc" / "dim_company.parquet")
    return paths


def test_cli_run_end_to_end(tmp_path, monkeypatch):
    paths = synthetic_inputs(tmp_path)
    log = tmp_path / "heldout_access.jsonl"
    log.write_text('{"earlier": "line"}\n')
    monkeypatch.setattr(split, "ACCESS_LOG", log)
    out = tmp_path / "m415_test_r2"
    rc = fm.main(["run", "--labels", str(paths["labels"]), "--non-numeric", str(paths["nn"]), "--nongaap-full", str(paths["ng_full"]),
                  "--nongaap-direction", str(paths["ng_dir"]), "--processed-dir", str(tmp_path / "proc"), "--out", str(out),
                  "--bootstrap", "50"])
    assert rc == 0
    run = json.loads((out / "run.json").read_text())
    M = json.loads((out / "metrics.json").read_text())
    assert run["heldout_access_log"]["lines_before"] == run["heldout_access_log"]["lines_after"] == 1
    assert run["run_id"] == "m415_test_r2" and set(run["inputs_sha256"]) == {"labels", "non_numeric", "nongaap_full", "nongaap_direction"}
    assert "sic2" in run["features"]["categorical"] and "horizon_q" in run["features"]["numeric"]
    c = run["counts"]
    assert all(c["claims"][f] > 0 for f in fm.FAMILIES) and c["overlaps"]["by_families"].get("revenue + directional", 0) > 0
    assert c["other_mentions_dropped"]["nongaap"] and c["claims_by_verdict"]["revenue"].get("withdrawn", 0) > 0
    assert c["evidence_vs_label_run"]["nongaap_full"]["same_decided_verdict_outcome_date_differs"] == 0
    assert M["selection"]["decision"] in ("pooled", "per_family") and set(M["by_family"]) == set(fm.FAMILIES)
    assert M["fits"]["capex"].get("lightgbm", 0) > 0
    pred = pd.read_parquet(out / "predictions.parquet")
    assert "held" not in set(pred.proposition_id) and (pred.t0_date < pd.Timestamp(2025, 1, 1)).all()
    assert len(pred) == M["all_families"]["n"] + M["no_support"]["claims_without_b0"]
    X = fm.features(fm.build_table(paths["labels"], paths["nn"], paths["ng_full"], paths["ng_dir"])[0],
                    pd.read_parquet(tmp_path / "proc" / "dim_company.parquet"))
    assert X.loc[X.target_label == "FY2019Q2", "horizon_q"].notna().all() and X.loc[X.target_label.isna(), "horizon_q"].isna().all()


# ---- 2026-11-23: evidence from several reader runs, M4-15.3 XBRL features, M4-15.4 TabPFN, M4-15.8 bundle and live predictions -----
class StubTabPFN:
    """Stands in for TabPFN (offline): a logistic regression on the design matrix, NaN as 0."""

    def __init__(self, cat_idx, seed):
        self.cat_idx, self.seed = cat_idx, seed

    def fit(self, X, y):
        from sklearn.linear_model import LogisticRegression
        self.m = LogisticRegression(max_iter=500).fit(np.nan_to_num(np.asarray(X, float)), y)
        self.classes_ = self.m.classes_
        return self

    def predict_proba(self, X):
        return self.m.predict_proba(np.nan_to_num(np.asarray(X, float)))


def test_evidence_from_several_reader_runs(tmp_path):
    """A second M4-13 run (the companies that came back later) in its own file and run id: both files are read, both runs map to
    non_numeric; a proposition in two files, or more run ids than files, stops."""
    extra = [nnlab("y1", B, D(2019, 3, 3), "fulfilled", D(2019, 10, 1)) | {"source_run": "non_numeric_fixture_b"}]
    paths = table_case(tmp_path, extra=extra)
    second = tmp_path / "nn_b.csv"
    pd.DataFrame([nnrow("y1", "2019-03-03", "fulfilled", "2019-10-01", cik=B)], columns=NN_COLUMNS).to_csv(second, index=False)
    T, counts = fm.build_table(paths["labels"], [paths["nn"], second], paths["ng_full"], paths["ng_dir"])
    assert counts["source_runs"]["non_numeric"] == sorted([NN_RUN, "non_numeric_fixture_b"])
    assert "y1" in set(T[T.family == "non_numeric"].proposition_id) and counts["evidence_rows"]["non_numeric"] == 7
    with pytest.raises(SystemExit, match="source runs"):                       # two run ids, one file
        fm.build_table(paths["labels"], paths["nn"].parent / "nn_both.csv" if False else _merged(tmp_path, paths["nn"], second),
                       paths["ng_full"], paths["ng_dir"])
    with pytest.raises(SystemExit, match="repeats a proposition_id"):
        fm.build_table(paths["labels"], [paths["nn"], paths["nn"]], paths["ng_full"], paths["ng_dir"])


def _merged(tmp_path, a, b):
    p = tmp_path / "nn_merged.csv"
    pd.concat([pd.read_csv(a, dtype=str), pd.read_csv(b, dtype=str)]).to_csv(p, index=False)
    return p


def fin_rows(cik, rows):
    """fin_periods rows: (period_type, period_end, known date, revenue, revenue_yoy, gross_margin, gm_yoy_delta, capex, capex_yoy, status)."""
    out = []
    for pt, end, known, rev, ryoy, gm, gyoy, cx, cyoy, status in rows:
        out.append({"cik": cik, "period_type": pt, "period_end": end, "period_status": status, "revenue_first_reported": rev,
                    "revenue_concept_suspect": False, "revenue_yoy": ryoy, "known_date_revenue": known, "known_date_yoy": known,
                    "gross_margin": gm, "gm_yoy_delta": gyoy, "gm_status": "resolved" if gm is not None else "unresolvable",
                    "known_date_gm": known, "known_date_gm_yoy": known, "capex_first_reported": cx, "capex_yoy": cyoy,
                    "capex_status": "resolved" if cx is not None else "unresolvable", "capex_concept_suspect": False,
                    "known_date_capex": known, "known_date_capex_yoy": known})
    return out


def test_xbrl_block_uses_only_values_known_before_t0():
    fin = pd.DataFrame(fin_rows("1", [
        ("FY", D(2017, 12, 31), D(2018, 2, 20), 1e9, 0.10, 0.40, 0.01, 1e8, 0.2, "ok"),
        ("FY", D(2018, 12, 31), D(2019, 2, 20), 2e9, 1.00, 0.45, 0.05, 3e8, 2.0, "ok"),
        ("FY", D(2019, 12, 31), D(2020, 2, 20), 9e9, 9.00, 0.90, 0.45, 9e8, 9.0, "sum_check_failed"),   # quarantined: never used
        ("Q", D(2019, 3, 31), D(2019, 5, 1), 5e8, 0.30, 0.50, 0.02, 7e7, 0.5, "ok"),
    ]) + fin_rows("2", [("FY", D(2018, 12, 31), D(2019, 1, 10), 1e6, 0.0, None, None, None, None, "ok")]))
    ts = pd.Timestamp
    T = pd.DataFrame({"proposition_id": ["a", "b", "c", "d", "e", "f"], "cik": ["1", "1", "1", "1", "1", "2"],
                      "family": ["revenue", "revenue", "gross_margin", "capex", "nongaap", "directional"],
                      "metric_family": ["revenue", "revenue", "gross_margin", "capex", "revenue", "gross_margin"],
                      "t0_date": [ts(2019, 2, 20), ts(2019, 6, 1), ts(2020, 3, 1), ts(2019, 6, 1), ts(2019, 6, 1), ts(2019, 6, 1)]})
    X = fm.xbrl_block(T, fin).set_index(T.proposition_id)
    # a: t0 on the day FY2018 became known -> FY2017 (strictly before t0)
    assert X.loc["a", "size_log_revenue"] == pytest.approx(9.0) and X.loc["a", "hist_fy_yoy"] == pytest.approx(0.10)
    assert X.loc["a", "known_xbrl_size"] == ts(2018, 2, 20) and np.isnan(X.loc["a", "hist_q_yoy"])
    # b: FY2018 and the Q1 2019 quarter are known
    assert X.loc["b", "size_log_revenue"] == pytest.approx(np.log10(2e9)) and X.loc["b", "hist_fy_yoy"] == pytest.approx(1.0)
    assert X.loc["b", "hist_q_yoy"] == pytest.approx(0.30) and np.isnan(X.loc["b", "hist_level"])
    # c: the quarantined FY2019 is skipped: gross margin of FY2018
    assert X.loc["c", "hist_level"] == pytest.approx(0.45) and X.loc["c", "hist_fy_yoy"] == pytest.approx(0.05)
    # d: capex over revenue of the same year; e: a non-GAAP claim has no XBRL measure (size only)
    assert X.loc["d", "hist_level"] == pytest.approx(3e8 / 2e9) and X.loc["d", "hist_fy_yoy"] == pytest.approx(2.0)
    assert np.isnan(X.loc["e", "hist_fy_yoy"]) and X.loc["e", "size_log_revenue"] == pytest.approx(np.log10(2e9))
    # f: a directional claim takes its metric family's measure; company 2 has no gross margin
    assert np.isnan(X.loc["f", "hist_level"]) and X.loc["f", "size_log_revenue"] == pytest.approx(6.0)
    for c in ("known_xbrl_size", "known_xbrl_hist"):
        k = pd.to_datetime(X[c])
        assert (k.isna() | (k < T.set_index("proposition_id").t0_date)).all()


def test_tabpfn_binary_settles_constant_columns_and_codes_categoricals(monkeypatch):
    rng = np.random.default_rng(0)
    n = 200
    X = pd.DataFrame({"a": rng.normal(size=n), "const": 1.0, "allnan": np.nan, "half": np.where(rng.uniform(size=n) < 0.5, 2.0, np.nan),
                      "cat": rng.choice(["x", "y"], n), "one": "z"})
    y = (X.a + rng.normal(scale=0.5, size=n) > 0).astype(int)
    m = fm.TabPFNBinary(["cat", "one"], ["a", "const", "allnan", "half"], factory=StubTabPFN).fit(X, y)
    assert m.dropped == ["const", "allnan", "one"] and m.indicators == ["half"] and m.nums == ["a", "half"] and m.cats == ["cat"]
    assert m.clf.cat_idx == [2] and m.clf.seed == fm.models.SEED
    new = X.head(3).assign(cat=["x", "unseen", "y"])
    assert np.isnan(m._design(new)[1, 2]) and m.predict(new).shape == (3,)
    assert list(m.context().columns) == ["cat", "one", "a", "const", "allnan", "half", "y"]
    monkeypatch.setattr(fm, "TABPFN_MAX_ROWS", 150)
    tr = X.assign(y=y)
    assert fm.fit_binary(tr, ["cat"], ["a"], StubTabPFN)[1] == "lightgbm"      # 200 rows > 150
    assert fm.fit_binary(tr.head(150), ["cat"], ["a"], StubTabPFN)[1] == "tabpfn"
    assert fm.fit_binary(tr.head(150), ["cat"], ["a"], None)[1] == "lightgbm"


def test_rolling_with_tabpfn_keeps_the_lightgbm_variant(monkeypatch):
    X = synthetic_X(seed=2)
    monkeypatch.setattr(fm, "TABPFN_MAX_ROWS", 400)
    P, info = fm.rolling(X, list(fm.CATS), list(fm.NUMS), tabpfn=StubTabPFN)
    P0, _ = fm.rolling(X, list(fm.CATS), list(fm.NUMS))
    fam = X.loc[P.index, "family"]
    kinds = {(y, f): e["fit"] for y, fold in info.items() for f, e in fold["families"].items()}
    assert kinds[(2024, "revenue")] == "lightgbm" and kinds[(2024, "gross_margin")] == "tabpfn"     # > 400 / <= 400 training claims
    assert info[2024]["pooled"]["fit"] == "lightgbm"
    # the LightGBM variant equals the run without TabPFN, claim by claim
    np.testing.assert_allclose(P.p_fam_lgbm_platt, P0.p_fam_platt)
    np.testing.assert_allclose(P0.p_fam_lgbm_raw, P0.p_fam_raw)
    gm = (fam == "gross_margin") & (P.fold == 2024)
    assert not np.allclose(P.loc[gm, "p_fam_raw"], P0.loc[gm, "p_fam_raw"])
    M = fm.evaluate(X, P, n_boot=40, seed=3)
    assert "family_minus_family_lgbm [mean, 95% low, high]" in M["by_family"]["gross_margin"]


def live_and_fin(tmp_path, n_companies=24):
    """Live rows (t0 from 2025, not yet reported) for the label store of `synthetic_inputs`, and a fin_periods table."""
    rows, fin = [], []
    for ci in range(n_companies):
        cik = f"{ci + 1:010d}"
        rows.append(lab(f"L{ci}", cik, D(2026, 2, 1), reason="not_yet_reported", label="FY2026", lo=100.0, hi=104.0,
                        dir_reason="not_yet_reported", dir_quantity="yoy_pct", dir_direction="increase", dir_window="FY2026"))
        rows.append(lab(f"LG{ci}", cik, D(2026, 3, 1), fam="gross_margin", reason="not_yet_reported", label="FY2026Q2",
                        quantity="gm_level_pct", lo=40.0, hi=42.0))
        rows.append(lab(f"LD{ci}", cik, D(2026, 3, 2), tier=2, quantity=None, op=None, lo=None, hi=None, label=None,
                        reason="tier_below_3", dir_reason="not_yet_reported", dir_quantity="window_4q_yoy_pct",
                        dir_direction="increase", dir_window=f"WL{ci}"))
        rows.append(nglab(f"LN{ci}", cik, D(2026, 3, 3), "indeterminate", None))          # non-GAAP: not scored
        for year in range(2015, 2026):
            fin += fin_rows(cik, [("FY", D(year, 12, 31), D(year + 1, 2, 15), 1e9 * (1 + ci / 10) * 1.05 ** (year - 2015), 0.05,
                                   0.4, 0.0, 1e8, 0.1, "ok")])
    return rows, pd.DataFrame(fin)


def test_fit_bundle_and_predict_live_claims(tmp_path, monkeypatch):
    paths = synthetic_inputs(tmp_path)
    live, fin = live_and_fin(tmp_path)
    t = pq.read_table(paths["labels"]).to_pylist()
    write_labels(paths["labels"], t + live)
    fin.to_parquet(tmp_path / "proc" / "fin_periods.parquet")
    log = tmp_path / "heldout_access.jsonl"
    log.write_text("")
    monkeypatch.setattr(split, "ACCESS_LOG", log)
    monkeypatch.setattr(fm, "tabpfn_classifier", StubTabPFN)
    monkeypatch.setattr(fm, "TABPFN_MAX_ROWS", 300)
    common = ["--labels", str(paths["labels"]), "--non-numeric", str(paths["nn"]), "--nongaap-full", str(paths["ng_full"]),
              "--nongaap-direction", str(paths["ng_dir"]), "--processed-dir", str(tmp_path / "proc"), "--tabpfn"]
    run_dir, bdir = tmp_path / "m415_test_r4", tmp_path / "m415_bundle_test"
    assert fm.main(["run", *common, "--out", str(run_dir), "--bootstrap", "40"]) == 0
    run = json.loads((run_dir / "run.json").read_text())
    assert run["features"]["xbrl_features"] and set(fm.XBRL_NUMS) <= set(run["features"]["numeric"])
    assert run["tabpfn"]["used"] and run["inputs_sha256"]["non_numeric"] and "fin_periods_sha256" in run
    assert fm.main(["fit-bundle", *common, "--metrics", str(run_dir / "metrics.json"), "--out", str(bdir)]) == 0
    B = json.loads((bdir / "run.json").read_text())
    assert not (bdir / "bundle.json").exists() and (bdir / "track.parquet").exists()
    M = json.loads((run_dir / "metrics.json").read_text())
    assert B["selection_run"]["kept_model"] == M["selection_by_performance"]["best"] and not B["licensed_inputs"]   # M4-15.10
    assert {v["kind"] for v in B["groups"].values()} <= {"tabpfn", "lightgbm", "b0"}
    kept = B["selection_run"]["kept_model"]
    for f, v in B["families"].items():                  # item 7: shown only where the kept model beats b0 with an interval below 0
        assert v["shown"] == (M["by_family"][f]["models"][kept]["brier_minus_b0 [mean, 95% low, high]"][2] < 0)
        assert v["base_rate_95"][0] <= v["base_rate"] <= v["base_rate_95"][1]
    out = tmp_path / "pred"
    assert fm.main(["predict", "--bundle", str(bdir), "--labels", str(paths["labels"]), "--processed-dir", str(tmp_path / "proc"),
                    "--out", str(out)]) == 0
    p = pd.read_parquet(out / "predictions_families.parquet")
    assert list(p.columns) == fm.PREDICT_COLUMNS
    assert sorted(p.family.unique()) == ["directional", "gross_margin", "revenue"]
    assert not p.claim_id.str.startswith("LN").any() and not p.claim_id.duplicated().any()
    assert set(p[p.family == "revenue"].claim_id) == {f"L{ci}" for ci in range(24)}       # revenue + directional: once
    assert (p.first_issue_id == p.claim_id).all()                                          # one mention per claim here
    assert (p.as_of >= "2025-01-01").all() and p.as_of.str.fullmatch(r"\d{4}-\d{2}-\d{2}").all()
    assert p.p_fulfilled.between(0, 1).all() and p.shown.dtype == bool and p.base_rate_n.dtype == "int64"
    assert (p.model_version == B["model_version"]).all() and B["model_version"].startswith("m4-15-families:")
    assert (p.label_run_id == "labels_fixture_r6").all()
    for f, v in B["families"].items():
        g = p[p.family == f]
        assert g.empty or (g.base_rate_n == v["n"]).all() and (g.shown == v["shown"]).all()
    rec = json.loads((out / "run.json").read_text())
    assert rec["heldout_access_log"]["lines_before"] == rec["heldout_access_log"]["lines_after"] == 0
    assert rec["rows"] == len(p) and rec["columns"] == fm.PREDICT_COLUMNS
    # deterministic: a second prediction is identical
    out2 = tmp_path / "pred2"
    fm.main(["predict", "--bundle", str(bdir), "--labels", str(paths["labels"]), "--processed-dir", str(tmp_path / "proc"),
             "--out", str(out2)])
    pd.testing.assert_frame_equal(p, pd.read_parquet(out2 / "predictions_families.parquet"))


def test_first_issues_by_family_key():
    ts = pd.Timestamp
    L = pd.DataFrame({"proposition_id": ["b", "a", "c", "d"], "accession": ["2", "1", "3", "4"], "family": ["revenue"] * 3 + ["directional"],
                      "cik": ["1"] * 4, "target_label": ["FY2026"] * 3 + [None], "quantity": ["level"] * 3 + ["yoy_pct"],
                      "op": ["between"] * 3 + [None], "low": [1.0, 1.0, 2.0, np.nan], "high": [2.0, 2.0, 3.0, np.nan],
                      "dir_window": [None] * 3 + ["FY2026"], "dir_direction": [None] * 3 + ["increase"],
                      "t0_date": [ts(2026, 2, 1), ts(2026, 1, 1), ts(2026, 1, 1), ts(2026, 3, 1)]})
    assert list(fm.first_issues(L)) == ["a", "a", "c", "d"]


def test_live_claims_track_record_counts_development_only(tmp_path):
    ts = pd.Timestamp
    hist = pd.DataFrame({"cik": ["1", "1", "2"], "family": ["revenue", "capex", "revenue"],
                         "resolved_at": [ts(2019, 1, 1), ts(2024, 6, 1), ts(2020, 1, 1)], "y": [1, 0, 1]})
    L = pd.DataFrame({"cik": ["1", "3"], "family": ["revenue", "revenue"], "t0_date": [ts(2026, 1, 5), ts(2026, 1, 5)]})
    R = fm.track_record(L, hist)
    assert (R.loc[0, "track_n_all"], R.loc[0, "track_share_all"], R.loc[0, "track_n_family"]) == (2, 0.5, 1)
    assert R.loc[1, "track_n_all"] == 0 and np.isnan(R.loc[1, "track_share_all"])


# ---- M4-15.10: unified models with a Platt map per family --------------------------------------------------------------------

def test_pooled_subsample_keeps_small_families_whole():
    sizes = {"revenue": 900, "gross_margin": 40, "capex": 300, "nongaap": 600, "directional": 30, "non_numeric": 2000}
    tr = pd.DataFrame({"family": np.repeat(list(sizes), list(sizes.values()))}).sample(frac=1, random_state=1).reset_index(drop=True)
    tr["y"] = np.random.default_rng(0).integers(0, 2, len(tr))
    s = fm.pooled_subsample(tr, 1500)
    got = s.family.value_counts()
    assert len(s) <= 1500 and s.index.is_monotonic_increasing and s.index.isin(tr.index).all()
    cap = int(got.max())
    assert all(got[f] == min(n, cap) for f, n in sizes.items())            # under the cap: whole; above it: the common cap
    assert (got["gross_margin"], got["directional"], got["capex"], cap) == (40, 30, 300, 376)
    assert int(pd.Series(sizes).clip(upper=cap + 1).sum()) > 1500           # the largest cap that fits
    pd.testing.assert_frame_equal(s, fm.pooled_subsample(tr, 1500))           # seeded
    assert fm.pooled_subsample(tr, 10_000) is tr


def test_rolling_unified_variants_with_per_family_platt(monkeypatch):
    X = synthetic_X(seed=3)
    monkeypatch.setattr(fm, "UNIFIED_TPFN_ROWS", 600)
    P, info = fm.rolling(X, list(fm.CATS), list(fm.NUMS), tabpfn=StubTabPFN, unified=fm.UNIFIED_VARIANTS,
                         large={"tpfn25": StubTabPFN, "tpfn35": StubTabPFN})
    for c in fm.UNIFIED_MODELS.values():
        assert P[c].notna().all() and P[c].between(0, 1, inclusive="neither").all()
    f24 = info[2024]["unified"]
    assert [f24[v]["fit"] for v in fm.UNIFIED_VARIANTS] == ["lightgbm", "tabpfn", "tabpfn25", "tabpfn35"]
    assert f24["tpfn10k"]["n_train"] <= 600 < f24["tpfn25"]["n_train"] == f24["tpfn35"]["n_train"] == info[2024]["n_train"]
    assert f24["tpfn10k"]["n_train_by_family"]["directional"] == f24["tpfn25"]["n_train_by_family"]["directional"]   # small: whole
    fam = X.loc[P.index, "family"]
    rev, tiny = (P.fold == 2024) & (fam == "revenue"), (P.fold == 2024) & (fam == "directional")
    cal = f24["lgbm"]["calibration"]
    c = cal["fplatt"]["revenue"]
    assert c is not None and cal["fplatt"]["directional"] is None                   # too few calibration claims: raw p kept
    np.testing.assert_allclose(P.loc[rev, "p_uni_lgbm_fplatt"], fm.platt_apply(P.loc[rev, "p_uni_lgbm_raw"], c))
    np.testing.assert_allclose(P.loc[tiny, "p_uni_lgbm_fplatt"], P.loc[tiny, "p_uni_lgbm_raw"])
    np.testing.assert_allclose(P.loc[rev, "p_uni_lgbm_platt"], fm.platt_apply(P.loc[rev, "p_uni_lgbm_raw"], cal["platt"]))
    fi = cal["fint"]                                                             # shared slope, an intercept per family
    assert set(fi["family"]) == set(fm.FAMILIES) and fi["penalty_C"] == fm.FINT_C
    want = 1 / (1 + np.exp(-(fi["coef"] * fm._logit(P.loc[rev, "p_uni_lgbm_raw"]) + fi["intercept"] + fi["family"]["revenue"])))
    np.testing.assert_allclose(P.loc[rev, "p_uni_lgbm_fint"], want)
    P0, _ = fm.rolling(X, list(fm.CATS), list(fm.NUMS), tabpfn=StubTabPFN)
    for c0 in fm.MODELS.values():                                            # the other models do not change
        np.testing.assert_allclose(P[c0], P0[c0])
    for v in ("tpfn10k", "tpfn25", "tpfn35"):                                # TabPFN variants need their factories
        with pytest.raises(SystemExit):
            fm.rolling(X, list(fm.CATS), list(fm.NUMS), unified=(v,))


def test_selection_by_performance_picks_the_lowest_brier():
    X = synthetic_X(seed=4)
    P, _ = fm.rolling(X, list(fm.CATS), list(fm.NUMS), unified=("lgbm",))
    M = fm.evaluate(X, P, n_boot=60, seed=11)
    s = M["selection_by_performance"]
    briers = {m: b["brier"] for m, b in M["all_families"]["models"].items() if m in fm.BUNDLE_VARIANTS}
    assert set(s["brier_all_families"]) == set(briers) and "unified_lgbm_fplatt" in briers and "family_lgbm_raw" not in briers
    assert s["best"] == min(sorted(briers), key=briers.get)
    key = "minus_family_platt [mean, 95% low, high]"
    d = M["all_families"][key]["unified_lgbm_fplatt"]
    assert d[1] <= d[0] <= d[2] and d[0] == pytest.approx(briers["unified_lgbm_fplatt"] - briers["family_platt"], abs=2e-6)
    if s["best"] != "family_platt":
        assert s["best_minus_family_platt"]["all_families"] == M["all_families"][key][s["best"]]
    assert all(s["best_minus_family_platt"]["by_family"][f][1] > 0 for f in s["families_worse_than_family_platt_with_interval_above_0"])
    assert "unified_lgbm_fplatt" in M["by_year"][2024]["brier"]


def _unified_case(tmp_path, monkeypatch):
    """Inputs with live claims and XBRL facts, stub TabPFN factories, and stub 2.5 / 3.5 checkpoint files."""
    paths = synthetic_inputs(tmp_path)
    live, fin = live_and_fin(tmp_path)
    write_labels(paths["labels"], pq.read_table(paths["labels"]).to_pylist() + live)
    fin.to_parquet(tmp_path / "proc" / "fin_periods.parquet")
    log = tmp_path / "heldout_access.jsonl"
    log.write_text("")
    monkeypatch.setattr(split, "ACCESS_LOG", log)
    monkeypatch.setattr(fm, "tabpfn_classifier", StubTabPFN)
    monkeypatch.setattr(fm, "large_tabpfn_classifier", lambda variant, cat_idx, seed: StubTabPFN(cat_idx, seed))
    ckpt = {"tpfn25": tmp_path / "tabpfn-v2.5-classifier-v2.5_default.ckpt", "tpfn35": tmp_path / "tabpfn-v3.5-20260909.safetensors"}
    for v, f in ckpt.items():
        f.write_bytes(b"stub checkpoint " + v.encode())
    inputs = ["--labels", str(paths["labels"]), "--non-numeric", str(paths["nn"]), "--nongaap-full", str(paths["ng_full"]),
              "--nongaap-direction", str(paths["ng_dir"]), "--processed-dir", str(tmp_path / "proc")]
    return paths, inputs, ckpt


def test_fit_bundle_unified_tabpfn35_and_predict(tmp_path, monkeypatch):
    paths, inputs, ckpt = _unified_case(tmp_path, monkeypatch)
    common = [*inputs, "--tabpfn", "--tabpfn35-checkpoint", str(ckpt["tpfn35"])]
    run_dir, bdir = tmp_path / "m415_test_r5", tmp_path / "m415_bundle_unified"
    with pytest.raises(SystemExit):                                          # tpfn25 without its checkpoint stops before any fit
        fm.main(["run", *common, "--unified", "tpfn25", "--out", str(tmp_path / "nope_run")])
    assert not (tmp_path / "nope_run" / "metrics.json").exists()
    assert fm.main(["run", *common, "--unified", "lgbm", "tpfn35", "--out", str(run_dir), "--bootstrap", "40"]) == 0
    run = json.loads((run_dir / "run.json").read_text())
    large = run["unified"]["large_tabpfn"]
    assert run["unified"]["variants"] == ["lgbm", "tpfn35"] and list(large) == ["tpfn35"]
    assert large["tpfn35"]["checkpoint"] == ckpt["tpfn35"].name and large["tpfn35"]["weights"] == "v3.5"
    assert large["tpfn35"]["checkpoint_sha256"] == hashlib.sha256(ckpt["tpfn35"].read_bytes()).hexdigest()
    M = json.loads((run_dir / "metrics.json").read_text())
    assert {"unified_lgbm_fplatt", "unified_tpfn35_raw"} <= set(M["all_families"]["models"])
    assert fm.main(["fit-bundle", *common, "--metrics", str(run_dir / "metrics.json"), "--variant", "unified_tpfn35_fplatt",
                    "--out", str(bdir)]) == 0
    B = json.loads((bdir / "run.json").read_text())
    g = B["groups"]["pooled"]
    assert list(B["groups"]) == ["pooled"] and g["kind"] == "tabpfn35" and g["tabpfn_weights"] == "v3.5"
    assert g["calibration"] == "fplatt" and set(g["calibration_map"]) == set(fm.FAMILIES) and g["platt"] is None
    assert (bdir / g["file"]).exists()
    assert B["selection_run"]["kept_model"] == "unified_tpfn35_fplatt" and B["selection_run"]["chosen_by"] == "--variant"
    for f, v in B["families"].items():
        assert v["shown"] == (M["by_family"][f]["models"]["unified_tpfn35_fplatt"]["brier_minus_b0 [mean, 95% low, high]"][2] < 0)
    base = ["predict", "--bundle", str(bdir), "--labels", str(paths["labels"]), "--processed-dir", str(tmp_path / "proc")]
    for wrong in ([], ["--tabpfn25-checkpoint", str(ckpt["tpfn25"])]):        # TabPFN 3.5 needs its own checkpoint
        with pytest.raises(SystemExit):
            fm.main([*base, *wrong, "--out", str(tmp_path / "nope")])
    out = tmp_path / "pred"
    assert fm.main([*base, "--tabpfn35-checkpoint", str(ckpt["tpfn35"]), "--out", str(out)]) == 0
    p = pd.read_parquet(out / "predictions_families.parquet")
    assert list(p.columns) == fm.PREDICT_COLUMNS and p.p_fulfilled.between(0, 1).all()
    assert json.loads((out / "run.json").read_text())["fit_by_family"]["revenue"] == "tabpfn35"
    out2 = tmp_path / "pred2"
    fm.main([*base, "--tabpfn35-checkpoint", str(ckpt["tpfn35"]), "--out", str(out2)])
    pd.testing.assert_frame_equal(p, pd.read_parquet(out2 / "predictions_families.parquet"))
    bdir2 = tmp_path / "m415_bundle_default"                                 # without --variant: the performance rule's choice
    assert fm.main(["fit-bundle", *common, "--metrics", str(run_dir / "metrics.json"), "--out", str(bdir2)]) == 0
    B2 = json.loads((bdir2 / "run.json").read_text())
    assert B2["selection_run"]["kept_model"] == M["selection_by_performance"]["best"]
    assert B2["selection_run"]["chosen_by"] == "selection_by_performance (M4-15.10)"


def test_combine_evaluates_parallel_runs_together(tmp_path, monkeypatch):
    """Run A (TabPFN per family, unified lgbm and tpfn10k) and run B (LightGBM per family, unified tpfn25 and tpfn35) on the same
    table: `combine` takes A's other columns and both runs' unified columns; A's metrics are unchanged; mismatched runs stop."""
    paths, inputs, ckpt = _unified_case(tmp_path, monkeypatch)
    monkeypatch.setattr(fm, "UNIFIED_TPFN_ROWS", 600)
    ra, rb, rc = tmp_path / "run_a", tmp_path / "run_b", tmp_path / "run_c"
    assert fm.main(["run", *inputs, "--tabpfn", "--unified", "lgbm", "tpfn10k", "--out", str(ra), "--bootstrap", "40"]) == 0
    assert fm.main(["run", *inputs, "--tabpfn25-checkpoint", str(ckpt["tpfn25"]), "--tabpfn35-checkpoint", str(ckpt["tpfn35"]),
                    "--unified", "tpfn25", "tpfn35", "--out", str(rb), "--bootstrap", "40"]) == 0
    assert fm.main(["combine", "--runs", str(ra), str(rb), "--out", str(rc), "--bootstrap", "40"]) == 0
    A, Bp = pd.read_parquet(ra / "predictions.parquet"), pd.read_parquet(rb / "predictions.parquet")
    C = pd.read_parquet(rc / "predictions.parquet")
    assert set(fm.UNIFIED_MODELS.values()) <= set(C.columns)
    pd.testing.assert_frame_equal(C[list(A.columns)], A)                       # A's columns, untouched
    for c in [c for c in Bp.columns if c.startswith("p_uni_")]:
        np.testing.assert_array_equal(C[c].to_numpy(), Bp[c].to_numpy())
    assert not np.allclose(A.p_fam_raw, Bp.p_fam_raw)                         # B's per-family models (LightGBM) are not used
    MA, MC = (json.loads((r / "metrics.json").read_text()) for r in (ra, rc))
    for m in ("family_platt", "pooled_platt", "unified_lgbm_fint", "unified_tpfn10k_raw"):
        assert MC["all_families"]["models"][m] == MA["all_families"]["models"][m]
    s = MC["selection_by_performance"]
    assert {f"unified_{v}_{k}" for v in fm.UNIFIED_VARIANTS for k in fm.UNIFIED_CALIBRATIONS} <= set(s["brier_all_families"])
    assert s["best"] == min(sorted(s["brier_all_families"]), key=s["brier_all_families"].get)
    assert set(MC["folds"]["2024"]["unified"]) == set(fm.UNIFIED_VARIANTS)
    rec = json.loads((rc / "run.json").read_text())
    assert [r["unified"] for r in rec["runs"]] == [["lgbm", "tpfn10k"], ["tpfn25", "tpfn35"]] and rec["non_unified_columns_from"] == "run_a"
    assert set(rec["unified"]["large_tabpfn"]) == {"tpfn25", "tpfn35"}
    with pytest.raises(SystemExit):                                          # a variant in two runs
        fm.main(["combine", "--runs", str(ra), str(ra), "--out", str(tmp_path / "nope1")])
    rd = tmp_path / "run_d"                                                   # another run's inputs
    shutil.copytree(rb, rd)
    r = json.loads((rd / "run.json").read_text())
    r["inputs_sha256"]["labels"] = ["0" * 64]
    (rd / "run.json").write_text(json.dumps(r))
    with pytest.raises(SystemExit):
        fm.main(["combine", "--runs", str(ra), str(rd), "--out", str(tmp_path / "nope2")])


def test_calibration_fit_and_apply():
    rng = np.random.default_rng(7)
    fam = pd.Series(rng.choice(["revenue", "capex", "directional"], 600, p=[0.6, 0.35, 0.05]))
    raw = rng.uniform(0.05, 0.95, 600)
    base = fam.map({"revenue": 0.8, "capex": -1.2, "directional": 0.3}).to_numpy()
    y = (rng.uniform(size=600) < 1 / (1 + np.exp(-(0.9 * fm._logit(raw) + base)))).astype(int)
    ca = pd.DataFrame({"family": fam, "y": y})
    assert fm.calibration_fit("raw", raw, ca) is None
    np.testing.assert_allclose(fm.calibration_apply("raw", raw, fam, None), raw)
    fi = fm.calibration_fit("fint", raw, ca)
    assert fi["family"]["capex"] < fi["family"]["revenue"]                   # the family intercepts follow the base rates
    p = fm.calibration_apply("fint", raw, fam, fi)
    assert ((p > 0) & (p < 1)).all()
    fp = fm.calibration_fit("fplatt", raw, ca)
    assert fp["directional"] is None or fp["directional"]["coef"] == fp["directional"]["coef"]   # few claims: may keep raw p
    assert fm.calibration_fit("fint", raw[:10], ca.head(10)) is None          # under MIN_FIT: raw p kept
    for k in fm.UNIFIED_CALIBRATIONS:                                         # an unseen family keeps a finite p
        q = fm.calibration_apply(k, raw[:3], pd.Series(["gross_margin"] * 3), fm.calibration_fit(k, raw, ca))
        assert np.isfinite(q).all()
