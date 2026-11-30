"""M4-03.1 and .6: the population rules and the command on a synthetic label store (development rows only, held-out rows never read)."""
import datetime as dt
import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.selection import data, run

D = dt.date


def _label_store(path, n=3000, seed=11):
    """Directional columns of label_store_v4 for revenue claims, plus rows the population must drop."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        tier = int(rng.choice([1, 2, 3], p=[0.4, 0.3, 0.3]))
        t0 = D(2016, 1, 1) + dt.timedelta(days=int(rng.integers(0, 365 * 8)))
        scored = rng.random() < [0.1, 0.25, 0.6][tier - 1]
        if scored:
            verdict = "fulfilled" if rng.random() < [0.7, 0.75, 0.9][tier - 1] else "not_fulfilled"
            reason, resolved = None, t0 + dt.timedelta(days=120)
        else:
            verdict = "indeterminate"
            reason = str(rng.choice(["fact_missing", "company_stopped_reporting", "no_direction", "non_gaap_basis"]))
            resolved = None
        rows.append((f"p{i}", f"{int(rng.integers(0, 60)):010d}", t0, str(rng.choice(["8-K", "10-Q"])), "press_release", "revenue",
                     tier, float(rng.integers(0, 5)), verdict, reason, resolved))
    extra = [
        ("w1", "0000000001", D(2018, 3, 1), "8-K", "mdna", "revenue", 3, 1.0, "withdrawn", None, D(2018, 6, 1)),   # scored, not fulfilled
        ("o1", "0000000001", D(2018, 3, 1), "8-K", "mdna", "revenue", 2, 1.0, "indeterminate", "not_forward_looking", None),
        ("t0", "0000000001", D(2018, 3, 1), "8-K", "mdna", "revenue", 0, 1.0, "indeterminate", "tier_0", None),
        ("g1", "0000000001", D(2018, 3, 1), "8-K", "mdna", "gross_margin", 3, 1.0, "indeterminate", "out_of_scope_metric", None),
        ("h1", "0000000002", D(2025, 3, 1), "8-K", "mdna", "revenue", 3, 1.0, "fulfilled", None, D(2025, 8, 1)),       # held-out
        ("h2", "0000000002", D(2025, 6, 1), "8-K", "mdna", "revenue", 3, 1.0, "indeterminate", "not_yet_reported", None),
        ("u1", "0000000003", D(2024, 11, 1), "8-K", "mdna", "revenue", 3, 1.0, "fulfilled", None, D(2025, 2, 1)),      # purged
    ]
    cols = ["proposition_id", "cik", "t0_date", "doc_type", "section", "metric_family", "extractor_tier", "quarters_ahead", "dir_verdict",
            "dir_reason", "dir_resolved_at"]
    df = pd.DataFrame(rows + extra, columns=cols)
    schema = pa.schema([(c, pa.date32() if c in ("t0_date", "dir_resolved_at") else
                         pa.int64() if c == "extractor_tier" else pa.float64() if c == "quarters_ahead" else pa.string()) for c in cols])
    pq.write_table(pa.Table.from_pandas(df, schema=schema, preserve_index=False), path)
    return df


@pytest.fixture
def labels(tmp_path):
    p = tmp_path / "labels_test_r1" / "labels.parquet"
    p.parent.mkdir()
    _label_store(p)
    return p


def test_population_rules(labels):
    raw = data.load(labels)
    assert not raw["proposition_id"].isin(["h1", "h2", "u1"]).any()          # held-out, live and purged rows are not read
    pop = data.population(raw)
    ids = set(pop["proposition_id"])
    assert "w1" in ids and not ids & {"o1", "t0", "g1"}                       # outside N: not forward-looking, tier 0, other metric
    w = pop[pop["proposition_id"] == "w1"].iloc[0]
    assert w["R"] == 1 and w["Y"] == 0.0 and w["kind"] == "scored"            # withdrawn counts as not fulfilled (ADR-0035)
    kinds = pop.groupby("kind")["dir_reason"].agg(lambda s: set(s.dropna()))
    assert kinds["unverifiable"] == {"no_direction", "non_gaap_basis"}
    assert kinds["data_missing"] == {"fact_missing", "company_stopped_reporting"}
    assert set(pop["family"]) == {"revenue"} and pop["Y"].isna().sum() == (pop["R"] == 0).sum()
    mr = data.missing_reasons(pop)
    assert mr["rows"].sum() == (pop["R"] == 0).sum()


def test_run_writes_the_tables(labels, tmp_path, capsys):
    out = tmp_path / "out"
    assert run.main(["--labels", str(labels), "--out-dir", str(out), "--reps", "30"]) == 0
    s = pd.read_csv(out / "summary.csv")
    assert len(s) == 1 and s.loc[0, "family"] == "revenue"
    r = s.iloc[0]
    assert r["manski_low"] <= r["ipw_logistic"] <= r["manski_high"] and r["manski_low"] <= r["ladder"] <= r["naive"]
    assert r["checkable_rows"] == r["rows_N"] - r["unverifiable"] and r["trend_z"] > 0
    for f in ("summary.md", "ladder.csv", "bounds.csv", "ipw.csv", "by_year.csv", "missing_reasons.csv", "diagnostics.json"):
        assert (out / f).exists()
    meta = json.loads((out / "diagnostics.json").read_text())["meta"]
    assert meta["label_run"] == "labels_test_r1" and len(meta["labels_sha256"]) == 64
    md = (out / "summary.md").read_text()
    assert "missing at random given X" in md and "Not investment advice" in md and "| worst-case bounds |" in md
    assert "M4-03 selection correction" in capsys.readouterr().out


def test_run_refuses_a_store_without_directional_verdicts(tmp_path):
    p = tmp_path / "labels_old" / "labels.parquet"
    p.parent.mkdir()
    pq.write_table(pa.table({"proposition_id": ["a"], "cik": ["1"], "t0_date": pa.array([D(2018, 1, 1)]), "metric_family": ["revenue"],
                             "extractor_tier": [0], "dir_verdict": ["indeterminate"], "dir_reason": ["tier_0"],
                             "dir_resolved_at": pa.array([None], pa.date32())}), p)
    assert run.main(["--labels", str(p), "--out-dir", str(tmp_path / "o")]) == 1
