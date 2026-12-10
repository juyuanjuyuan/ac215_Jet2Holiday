"""The shared split and purge (M3-01.6). Offline, inline fixtures only."""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import split as sp  # noqa: E402

D = dt.date


@pytest.mark.parametrize("t0,resolved,reason,expected", [
    (D(2024, 12, 31), D(2024, 12, 31), None, "development"),        # last development day, outcome before the boundary
    (D(2024, 12, 31), D(2025, 1, 1), None, "purged"),               # outcome public on the first held-out day
    (D(2024, 3, 1), D(2025, 10, 30), None, "purged"),               # the plan's case: a 2024 claim resolved in late 2025
    (D(2024, 6, 1), None, "not_yet_reported", "purged"),            # open development-period claim: its outcome can only come later
    (D(2023, 5, 1), None, "tier_below_3", "development"),           # unscored, nothing to wait for
    (D(2025, 1, 1), D(2025, 4, 30), None, "heldout"),               # first held-out day
    (D(2025, 2, 1), None, "tier_below_3", "heldout"),
    (D(2026, 3, 1), None, "not_yet_reported", "live"),
    (D(2025, 8, 1), None, "not_yet_reported", "live"),              # issued in 2025, outcome not public at the data cut-off
    ("2024-12-31", "2025-01-02", None, "purged"),                   # strings and timestamps are accepted
    (pd.Timestamp("2025-01-01 09:30"), pd.NaT, None, "heldout"),
])
def test_split_of(t0, resolved, reason, expected):
    assert sp.split_of(t0, resolved, reason) == expected


def test_split_of_needs_t0():
    with pytest.raises(ValueError):
        sp.split_of(None)


def rows():
    return pd.DataFrame({
        "proposition_id": ["a", "b", "c", "d", "e", "f", "g"],
        "t0_date": [D(2019, 2, 1), D(2024, 11, 5), D(2024, 6, 1), D(2025, 1, 1), D(2025, 5, 2), D(2026, 4, 20), D(2023, 1, 9)],
        "resolved_at": [D(2019, 5, 1), D(2025, 2, 3), None, D(2025, 4, 25), None, None, None],
        "reason": [None, None, "not_yet_reported", None, "tier_below_3", "not_yet_reported", "non_gaap_basis"],
        "verdict": ["fulfilled", "not_fulfilled", "indeterminate", "fulfilled", "indeterminate", "indeterminate", "indeterminate"],
    })


def test_assign_split_matches_split_of_row_by_row():
    df = sp.assign_split(rows())
    assert list(df["split"]) == ["development", "purged", "purged", "heldout", "heldout", "live", "development"]
    for _, r in df.iterrows():
        assert sp.split_of(r.t0_date, r.resolved_at, r.reason) == r.split


def test_assign_split_stops_on_missing_t0():
    bad = rows()
    bad.loc[0, "t0_date"] = None
    with pytest.raises(ValueError, match="without a usable t0_date"):
        sp.assign_split(bad)


def test_split_counts_has_every_split():
    t = sp.split_counts(rows())
    assert list(t.index) == list(sp.SPLITS)
    assert t.loc["development", "total"] == 2 and t.loc["purged", "total"] == 2 and t.loc["live", "total"] == 1
    assert t.loc["heldout", "fulfilled"] == 1


def write(tmp_path, kind):
    df = rows()
    if kind == "date":
        table = pa.Table.from_pandas(df, preserve_index=False)
    elif kind == "timestamp":
        df["t0_date"] = pd.to_datetime(df["t0_date"])
        table = pa.Table.from_pandas(df, preserve_index=False)
    else:
        df["t0_date"] = df["t0_date"].astype(str)
        table = pa.Table.from_pandas(df, preserve_index=False)
    p = tmp_path / f"labels_{kind}.parquet"
    pq.write_table(table, p)
    return p


@pytest.mark.parametrize("kind", ["date", "timestamp", "string"])
def test_development_reader_never_loads_a_heldout_row(tmp_path, kind, monkeypatch):
    p = write(tmp_path, kind)
    seen = []
    real = pq.read_table

    def spy(*a, **k):
        t = real(*a, **k)
        seen.append(t.to_pandas()["proposition_id"].tolist())
        return t

    monkeypatch.setattr(sp.pq, "read_table", spy)
    dev = sp.read_split(p, "development")
    assert list(dev["proposition_id"]) == ["a", "g"]
    assert set(seen[0]) <= {"a", "b", "c", "g"}                      # what the reader loaded: development-period rows only
    assert list(sp.read_split(p, "purged")["proposition_id"]) == ["b", "c"]


def test_live_reader_loads_only_open_claims(tmp_path, monkeypatch):
    p = write(tmp_path, "date")
    seen = []
    real = pq.read_table
    monkeypatch.setattr(sp.pq, "read_table", lambda *a, **k: (lambda t: (seen.append(t.to_pandas()["proposition_id"].tolist()), t)[1])(real(*a, **k)))
    live = sp.read_split(p, "live")
    assert list(live["proposition_id"]) == ["f"] and seen == [["f"]]   # no resolved held-out row was loaded


def test_heldout_needs_final_evaluation_and_a_purpose_and_is_logged(tmp_path):
    p = write(tmp_path, "date")
    log = tmp_path / "access.jsonl"
    with pytest.raises(sp.HeldOutAccessError, match="final_evaluation"):
        sp.read_split(p, "heldout", log_path=log)
    with pytest.raises(sp.HeldOutAccessError, match="final_evaluation"):     # a purpose alone is not enough
        sp.read_split(p, "heldout", purpose="just looking", log_path=log)
    with pytest.raises(sp.HeldOutAccessError, match="purpose"):
        sp.read_split(p, "heldout", final_evaluation=True, log_path=log)
    assert not log.exists()
    ho = sp.read_split(p, "heldout", final_evaluation=True, purpose="M4-02 final evaluation (test)", log_path=log)
    assert list(ho["proposition_id"]) == ["d", "e"]
    rec = [json.loads(x) for x in log.read_text().splitlines()]
    assert len(rec) == 1 and rec[0]["rows"] == 2 and rec[0]["purpose"].startswith("M4-02") and rec[0]["caller"].startswith("test_split.py")


def test_unknown_split():
    with pytest.raises(ValueError):
        sp.read_split("x.parquet", "test")


# Files allowed to read held-out rows, each with the decision that allows it. Evaluation entry points (M4-02, M5-05) add themselves in
# their own PR; any other reader needs an accepted ADR (AGENTS.md 6.6) and must name it next to its read.
HELDOUT_READERS = {
    "src/api/bundle.py": "ADR-0025",   # the public API shows held-out claims and verdicts; predictions for them stay withheld
    "src/eval/heldout.py": "M4-02",    # the final evaluation's one entry point, guarded by a frozen protocol (docs/experiments/ms4-heldout-protocol.md)
    "src/eval/selection_scorer.py": "M5-05",   # a scorer of heldout.py (ms5_selection_v1); it reads no rows itself, its docstring names the runner's call
    "src/eval/trading_events.py": "ADR-0043",   # item 8 (amendment of 2026-11-30): predicate columns of the bundle's held-out claims, for the trading test's V5 and V6 (M4-04.9 (c))
}


def _heldout_readers() -> list[str]:
    hits = []
    for f in (REPO / "src").rglob("*.py"):
        if f.name == "split.py" and f.parent.name == "resolve":
            continue
        if re.search(r"final_evaluation\s*=\s*True", f.read_text(errors="ignore")):
            hits.append(str(f.relative_to(REPO)))
    return hits


def test_only_allowed_files_ask_for_heldout_rows():
    """M3-01 acceptance: `final_evaluation=True` appears only in the files of HELDOUT_READERS (evaluation entry points, or a reader an
    accepted ADR allows). The predictor (src/predict) and the Vertex pipeline (src/vertex) must never appear."""
    hits = _heldout_readers()
    assert set(hits) <= set(HELDOUT_READERS), f"held-out rows requested outside the allowed files: {sorted(set(hits) - set(HELDOUT_READERS))}"
    assert not any(h.startswith(("src/predict/", "src/vertex/")) for h in HELDOUT_READERS)


@pytest.mark.parametrize("path,decision", sorted(HELDOUT_READERS.items()))
def test_each_allowed_heldout_reader_names_its_decision(path, decision):
    """An allowed file states its decision where it reads held-out rows, so an entry cannot outlive it."""
    f = REPO / path
    assert f.is_file(), f"{path} is allowed to read held-out rows but does not exist; drop it from HELDOUT_READERS"
    assert decision in f.read_text(errors="ignore"), f"{path} reads held-out rows but does not cite {decision}"


def test_boundary_matches_the_predict_reader():
    text = (REPO / "src" / "predict" / "data.py").read_text()
    assert "DEV_END = dt.date(2025, 1, 1)" in text and sp.HELDOUT_START == dt.date(2025, 1, 1)
