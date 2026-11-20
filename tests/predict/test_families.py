"""M4-15.2-15.5 (src/predict/families.py): the multi-family development table, its t0 features, the rolling models and the metrics.
Offline: a synthetic label store and evidence tables in a temp dir (no GCS, no gitignored inputs)."""
import datetime as dt
import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.predict import families as fm
from src.predict import predictor
from src.resolve import split

D = dt.date
LSCHEMA = pa.schema([
    ("proposition_id", pa.string()), ("cik", pa.string()), ("accession", pa.string()), ("doc_type", pa.string()), ("section", pa.string()),
    ("t0_date", pa.date32()), ("target_label", pa.string()), ("comparison_type", pa.string()), ("op", pa.string()),
    ("magnitude_source", pa.string()), ("conditionality", pa.string()), ("verdict", pa.string()), ("reason", pa.string()),
    ("quantity", pa.string()), ("guided_low", pa.float64()), ("guided_high", pa.float64()), ("realized", pa.float64()),
    ("period_type", pa.string()), ("fact_accession", pa.string()), ("resolved_at", pa.date32()), ("label_run_id", pa.string()),
    ("metric_family", pa.string()), ("metric_basis", pa.string()), ("direction", pa.string()), ("extractor_tier", pa.int64()),
    ("company_group", pa.string()), ("dir_verdict", pa.string()), ("dir_reason", pa.string()), ("dir_quantity", pa.string()),
    ("dir_direction", pa.string()), ("dir_window", pa.string()), ("dir_resolved_at", pa.date32()),
])
NG_COLUMNS = ["proposition_id", "cik", "t0_date", "target", "measure", "quantity", "op", "low", "high", "release_accession", "release_t0",
              "raw_span", "verdict", "reason", "realized", "within_range", "actual_period", "actual_basis", "computed", "quote", "note"]
NN_COLUMNS = ["proposition_id", "cik", "t0_date", "stratum", "sentence", "checkable", "not_checkable_reason", "event_type", "event",
              "deadline", "deadline_basis", "verdict", "verdict_source", "source_kind", "outcome", "rule", "evidence_accession",
              "resolved_at", "sec_quote", "purged", "reason"]


def lab(pid, cik, t0, *, fam="revenue", verdict="indeterminate", resolved=None, reason=None, acc=None, label="FY2019", quantity="level",
        op="between", lo=100.0, hi=110.0, tier=3, basis="GAAP", direction="increase", dir_verdict="indeterminate", dir_resolved=None,
        dir_reason=None, dir_quantity=None, dir_direction=None, dir_window=None, realized=None, doc="8-K"):
    """One label-store row (the columns families.py reads, plus a few outcome-side ones that must never matter)."""
    return {"proposition_id": pid, "cik": cik, "accession": acc or f"acc-{pid}", "doc_type": doc, "section": "press_release_outlook",
            "t0_date": t0, "target_label": label, "comparison_type": "level", "op": op, "magnitude_source": "stated",
            "conditionality": "unconditional", "verdict": verdict, "reason": reason, "quantity": quantity, "guided_low": lo,
            "guided_high": hi, "realized": realized, "period_type": "FY" if resolved else None, "fact_accession": "f-1" if resolved else None,
            "resolved_at": resolved, "label_run_id": "labels_fixture_r1", "metric_family": fam, "metric_basis": basis,
            "direction": direction, "extractor_tier": tier, "company_group": "original_50", "dir_verdict": dir_verdict,
            "dir_reason": dir_reason, "dir_quantity": dir_quantity, "dir_direction": dir_direction, "dir_window": dir_window,
            "dir_resolved_at": dir_resolved}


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


def write_inputs(tmp_path, label_rows, ng_rows, nd_rows, nn_rows):
    lp = tmp_path / "labels.parquet"
    pq.write_table(pa.Table.from_pylist(label_rows, schema=LSCHEMA), lp)
    paths = {"labels": lp}
    for name, rows, cols in (("ng_full", ng_rows, NG_COLUMNS), ("ng_dir", nd_rows, NG_COLUMNS + ["direction"]),
                             ("nn", nn_rows, NN_COLUMNS)):
        p = tmp_path / f"{name}.csv"
        pd.DataFrame(rows, columns=cols).to_csv(p, index=False)
        paths[name] = p
    return paths


A, B = "0000000001", "0000000002"


def table_case(tmp_path):
    L = [
        # revenue: r1 (also a directional verdict: one claim, kept in revenue), r1b the same guidance in a later filing (first issue r1)
        lab("r1", A, D(2018, 2, 1), verdict="fulfilled", resolved=D(2019, 2, 1), acc="A1", label="FY2018", realized=111.0,
            dir_verdict="fulfilled", dir_resolved=D(2019, 2, 1), dir_quantity="yoy_pct", dir_direction="increase", dir_window="FY2018"),
        lab("r1b", A, D(2018, 5, 1), verdict="fulfilled", resolved=D(2019, 2, 1), acc="A2", label="FY2018", realized=111.0),
        lab("r2", A, D(2019, 3, 1), verdict="withdrawn", resolved=D(2020, 4, 1), label="FY2019"),
        lab("r3", A, D(2019, 3, 2), reason="fact_missing"),
        # a key whose mentions disagree: dropped
        lab("c1", B, D(2019, 1, 10), verdict="fulfilled", resolved=D(2020, 2, 1), label="FY2019", lo=50.0, hi=60.0),
        lab("c1b", B, D(2019, 4, 10), verdict="not_fulfilled", resolved=D(2020, 2, 1), label="FY2019", lo=50.0, hi=60.0),
        lab("g1", A, D(2019, 2, 1), fam="gross_margin", verdict="not_fulfilled", resolved=D(2020, 2, 1), quantity="gm_level_pct",
            lo=40.0, hi=41.0),
        # directional only (tier 2; no numeric verdict)
        lab("d1", B, D(2019, 4, 1), tier=2, quantity=None, op=None, lo=None, hi=None, reason="tier_below_3", dir_verdict="fulfilled",
            dir_resolved=D(2020, 3, 1), dir_quantity="yoy_pct", dir_direction="increase", dir_window="FY2019"),
        lab("d2", B, D(2019, 5, 1), tier=2, quantity=None, op=None, lo=None, hi=None, reason="tier_below_3",
            dir_reason="target_period_not_reported"),
        # purged (outcome public from 2025) and held-out rows: never in the table (sentinel company 9999999999)
        lab("p1", A, D(2024, 6, 1), verdict="fulfilled", resolved=D(2025, 2, 1), label="FY2024"),
        lab("h1", "9999999999", D(2025, 2, 1), verdict="fulfilled", resolved=D(2025, 9, 1), label="FY2025", realized=1e12),
        # rows the evidence tables verdict (indeterminate in the label store)
        lab("n1", A, D(2019, 5, 1), fam="other", basis="non_GAAP", reason="non_gaap_basis", quantity=None),
        lab("n2", B, D(2019, 6, 1), fam="other", basis="non_GAAP", tier=2, reason="non_gaap_basis", quantity=None, op=None),
        lab("n3", B, D(2019, 7, 1), fam="other", basis="non_GAAP", reason="non_gaap_basis", quantity=None),
        lab("n4", B, D(2024, 3, 1), fam="other", basis="non_GAAP", reason="non_gaap_basis", quantity=None),
        lab("x1", A, D(2019, 1, 15), fam="none", tier=0, reason="tier_below_3", quantity=None, op=None, lo=None, hi=None,
            label=None, direction="none"),
        lab("x2", A, D(2019, 1, 16), fam="none", tier=0, reason="tier_below_3", quantity=None, op=None, lo=None, hi=None, label=None),
        lab("x3", A, D(2019, 1, 17), fam="none", tier=0, reason="tier_below_3", quantity=None, op=None, lo=None, hi=None, label=None),
        lab("x4", A, D(2019, 1, 18), fam="none", tier=0, reason="tier_below_3", quantity=None, op=None, lo=None, hi=None, label=None),
    ]
    ng = [ngrow("n1", "2019-05-01", "fulfilled", "2019-08-01", cik="896878"),     # the cik of the evidence table is never used
          ngrow("n3", "2019-07-01", "indeterminate", "2020-01-15"),
          ngrow("n4", "2024-03-01", "fulfilled", "2025-01-15")]                    # release from 2025: dropped
    nd = [{**ngrow("n2", "2019-06-03", "not_fulfilled", "2020-02-01", quantity="yoy_pct", op="direction", lo="", hi=""),
           "direction": "increase"}]                                             # t0 differs from the label store's: the label store's wins
    nn = [nnrow("x1", "2019-01-15", "fulfilled", "2019-09-01"), nnrow("x2", "2019-01-16", "fulfilled", "2025-03-01", purged=True),
          nnrow("x3", "2019-01-17", "unscorable", ""), nnrow("x4", "2019-01-18", "open", "")]
    return write_inputs(tmp_path, L, ng, nd, nn)


def build(paths):
    return fm.build_table(paths["labels"], paths["nn"], paths["ng_full"], paths["ng_dir"])


def test_build_table_families_labels_overlaps_and_first_issue(tmp_path):
    T, counts = build(table_case(tmp_path))
    by = {f: sorted(T.loc[T.family == f, "proposition_id"]) for f in fm.FAMILIES}
    assert by == {"revenue": ["r1", "r2"], "gross_margin": ["g1"], "nongaap": ["n1", "n2"], "directional": ["d1"], "non_numeric": ["x1"]}
    y = dict(zip(T.proposition_id, T.y))
    assert (y["r1"], y["r2"], y["g1"], y["d1"], y["n1"], y["n2"], y["x1"]) == (1, 0, 0, 1, 1, 0, 1)   # withdrawn counts as not fulfilled
    assert not T.proposition_id.duplicated().any()
    assert counts["overlaps"]["propositions_in_more_than_one_family"] == 1
    assert counts["overlaps"]["by_families"] == {"revenue + directional": 1}
    assert counts["conflicting_keys"]["revenue"] == 1 and counts["mentions_collapsed"]["revenue"] == 1
    assert counts["non_numeric_purged_decided"] == 1
    assert counts["dropped_t0_or_outcome_from_2025_or_missing"]["nongaap"] == 1
    assert counts["evidence_t0_differs_from_label_store"] == 1
    row = T.set_index("proposition_id")
    assert row.loc["n1", "cik"] == A and row.loc["n2", "t0_date"] == pd.Timestamp(2019, 6, 1)      # label store's cik and t0
    assert row.loc["n1", "resolved_at"] == pd.Timestamp(2019, 8, 1) and row.loc["d1", "resolved_at"] == pd.Timestamp(2020, 3, 1)
    assert row.loc["n1", "measure"] == "eps" and row.loc["x1", "stratum"] == "deal_closing" and row.loc["d1", "quantity"] == "yoy_pct"
    # nothing from the held-out or purged rows, and every row is a development claim
    assert "9999999999" not in set(T.cik) and not {"h1", "p1"} & set(T.proposition_id)
    assert (T.t0_date < pd.Timestamp(2025, 1, 1)).all() and (T.resolved_at < pd.Timestamp(2025, 1, 1)).all()
    assert (T.resolved_at > T.t0_date).all()


def test_build_table_stops_on_evidence_row_without_label_row(tmp_path):
    paths = table_case(tmp_path)
    nn = pd.read_csv(paths["nn"], dtype=str)
    nn.loc[len(nn)] = {**nnrow("zz", "2019-02-01", "fulfilled", "2019-10-01")}
    nn.to_csv(paths["nn"], index=False)
    with pytest.raises(SystemExit, match="non_numeric rows have no development row"):
        build(paths)


def test_features_never_read_outcome_side_columns(tmp_path):
    paths = table_case(tmp_path)
    cats, nums = fm.feature_lists(processed=True)
    assert not (set(cats) | set(nums) | {"family"}) & fm.OUTCOME_SIDE
    assert {"event_type", "deadline", "deadline_basis", "checkable", "outcome", "realized", "release_accession", "reason",
            "period_type"} <= fm.OUTCOME_SIDE
    X1 = fm.features(build(paths)[0])
    # scramble every outcome-side column of the inputs (except the verdicts and outcome dates, which define y and the track record)
    for name, cols in (("ng_full", ["release_accession", "reason", "realized", "within_range", "actual_period", "quote", "note"]),
                       ("ng_dir", ["release_accession", "reason", "realized", "quote", "note"]),
                       ("nn", ["checkable", "not_checkable_reason", "event_type", "event", "deadline", "deadline_basis", "outcome",
                               "rule", "source_kind", "sec_quote", "reason"])):
        d = pd.read_csv(paths[name], dtype=str)
        for c in cols:
            d[c] = "SCRAMBLED"
        d.to_csv(paths[name], index=False)
    t = pq.read_table(paths["labels"]).to_pandas()
    t["realized"], t["period_type"], t["fact_accession"] = -1e9, "Q", "SCRAMBLED"
    pq.write_table(pa.Table.from_pandas(t, schema=LSCHEMA, preserve_index=False), paths["labels"])
    X2 = fm.features(build(paths)[0])
    pd.testing.assert_frame_equal(X1[cats[:-1] + nums[:-1]], X2[cats[:-1] + nums[:-1]])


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
    """A feature table of five families, 2016-2024, where y depends on `range_width` and the family (so the models can learn)."""
    rng = np.random.default_rng(seed)
    rows = []
    size = {"revenue": 800, "gross_margin": 250, "nongaap": 400, "directional": 25, "non_numeric": 500}
    rate = {"revenue": 0.75, "gross_margin": 0.6, "nongaap": 0.8, "directional": 0.7, "non_numeric": 0.72}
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
    X["quantity"] = rng.choice(["level", "yoy_pct", None], len(X))      # noise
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
    big = P[X.loc[P.index, "family"] == "revenue"]
    assert (big.fam_fit == "lightgbm").all() and info[2024]["pooled"]["fit"] == "lightgbm"
    for c in fm.MODELS.values():
        v = P[c].dropna()
        assert ((v > 0) & (v < 1)).all()


def test_evaluate_metrics_selection_and_determinism():
    X = synthetic_X(seed=4)
    P, _ = fm.rolling(X, list(fm.CATS), list(fm.NUMS))
    M = fm.evaluate(X, P, n_boot=60, seed=11)
    assert M["all_families"]["n"] == int(P.p_b0.notna().sum()) == sum(b["n"] for b in M["by_family"].values())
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
    """Label store and evidence tables large enough for the folds to fit; plus purged and held-out rows."""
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
                v = "fulfilled" if fulfilled else ("withdrawn" if rng.uniform() < 0.1 else "not_fulfilled")
                if out >= D(2025, 1, 1):          # read_split purges these
                    L.append(lab(f"r{k}", cik, t0, verdict=v, resolved=out, label=f"FY{year}", lo=lo, hi=hi))
                    continue
                L.append(lab(f"r{k}", cik, t0, verdict=v, resolved=out, label=f"FY{year}", lo=lo, hi=hi,
                             dir_verdict=v, dir_resolved=out, dir_quantity="yoy_pct", dir_direction="increase", dir_window=f"FY{year}"))
                L.append(lab(f"g{k}", cik, t0, fam="gross_margin", verdict=v if rng.uniform() < 0.5 else "indeterminate", resolved=out,
                             label=f"FY{year}Q2", quantity="gm_level_pct", lo=lo / 3, hi=hi / 3))
                L.append(lab(f"d{k}", cik, t0, tier=2, quantity=None, op=None, lo=None, hi=None, label=None,
                             dir_verdict="fulfilled" if rng.uniform() < 0.7 else "not_fulfilled", dir_resolved=out,
                             dir_quantity="window_4q_yoy_pct", dir_direction="increase", dir_window=f"W{k}"))
                L.append(lab(f"n{k}", cik, t0, fam="other", basis="non_GAAP", reason="non_gaap_basis", quantity=None))
                ng.append(ngrow(f"n{k}", t0.isoformat(), "fulfilled" if rng.uniform() < 0.8 else "not_fulfilled", out.isoformat(),
                                lo=str(lo / 100), hi=str(hi / 100), target=f"FY{year}"))
                L.append(lab(f"x{k}", cik, t0, fam="none", tier=0, quantity=None, op=None, lo=None, hi=None, label=None))
                nn.append(nnrow(f"x{k}", t0.isoformat(), "fulfilled" if rng.uniform() < 0.7 else "not_fulfilled", out.isoformat(),
                                stratum=str(rng.choice(["deal_closing", "other_event"]))))
    L.append(lab("held", "9999999999", D(2025, 3, 1), verdict="not_fulfilled", resolved=D(2025, 10, 1), label="FY2025", realized=-1e9))
    L.append(lab("nd1", "0000000001", D(2019, 6, 1), fam="other", basis="non_GAAP", tier=2, reason="non_gaap_basis", quantity=None))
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
    out = tmp_path / "m415_test_r1"
    rc = fm.main(["run", "--labels", str(paths["labels"]), "--non-numeric", str(paths["nn"]), "--nongaap-full", str(paths["ng_full"]),
                  "--nongaap-direction", str(paths["ng_dir"]), "--processed-dir", str(tmp_path / "proc"), "--out", str(out),
                  "--bootstrap", "50"])
    assert rc == 0
    run = json.loads((out / "run.json").read_text())
    M = json.loads((out / "metrics.json").read_text())
    assert run["heldout_access_log"]["lines_before"] == run["heldout_access_log"]["lines_after"] == 1
    assert run["run_id"] == "m415_test_r1" and set(run["inputs_sha256"]) == {"labels", "non_numeric", "nongaap_full", "nongaap_direction"}
    assert "sic2" in run["features"]["categorical"] and "horizon_q" in run["features"]["numeric"]
    assert run["counts"]["claims"]["nongaap"] > 0 and run["counts"]["overlaps"]["by_families"].get("revenue + directional", 0) > 0
    assert M["selection"]["decision"] in ("pooled", "per_family") and set(M["by_family"]) <= set(fm.FAMILIES)
    pred = pd.read_parquet(out / "predictions.parquet")
    assert "held" not in set(pred.proposition_id) and (pred.t0_date < pd.Timestamp(2025, 1, 1)).all()
    assert len(pred) == M["all_families"]["n"] + M["no_support"]["claims_without_b0"]
    X = fm.features(fm.build_table(paths["labels"], paths["nn"], paths["ng_full"], paths["ng_dir"])[0],
                    pd.read_parquet(tmp_path / "proc" / "dim_company.parquet"))
    assert X.loc[X.target_label == "FY2019Q2", "horizon_q"].notna().all() and X.loc[X.target_label.isna(), "horizon_q"].isna().all()
