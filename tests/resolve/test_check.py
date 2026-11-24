"""Label store checks (M4-14.4): the committed snapshot of the repository sample's verdicts, and every check of src/resolve/check.py.
Offline: data/sample only, no GCS."""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import check  # noqa: E402
from src.resolve import split as splitmod  # noqa: E402

REGENERATE = "uv run --project src/resolve python -m src.resolve.check snapshot-sample"


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    return check.sample_labels(tmp_path_factory.mktemp("check"))


def _rows(**over):
    base = {"proposition_id": "p#1", "cik": "0000000001", "split": "development", "metric_family": "revenue", "quantity": "level",
            "verdict": "fulfilled", "reason": "within_range", "realized": 100.0, "guided_low": 95.0, "guided_high": 105.0,
            "fact_accession": "0000000001-20-000001", "resolved_at": dt.date(2020, 5, 1), "t0_date": dt.date(2020, 2, 1)}
    base.update(over)
    return base


def frame(*rows):
    return pd.DataFrame(list(rows))


# --- the snapshot -------------------------------------------------------------------------------------------------------------------

def test_sample_snapshot_unchanged(sample):
    """A code change that moves any verdict of the sample fails here. If the change is intended, regenerate the snapshot and say why in
    the PR; the PR diff of the CSV then shows every row that moved."""
    got = check.snapshot_frame(sample)
    want = pd.read_csv(check.SNAPSHOT_PATH, dtype=str, keep_default_na=False)
    assert list(got.columns) == list(want.columns), f"snapshot columns changed; regenerate with: {REGENERATE}"
    assert len(got) == len(want), f"{len(got)} rows against {len(want)} in the snapshot; regenerate with: {REGENERATE}"
    moved = (got != want).any(axis=1)
    assert not moved.any(), (f"{int(moved.sum())} sample row(s) changed, e.g. {got.loc[moved, 'proposition_id'].head(5).tolist()}; "
                             f"if intended, regenerate with: {REGENERATE}")


def test_snapshot_detects_a_one_row_edit(sample):
    got = check.snapshot_frame(sample)
    edited = got.copy()
    i = edited.index[edited["verdict"] == "fulfilled"][0]
    edited.loc[i, "verdict"] = "not_fulfilled"
    assert int((got != edited).any(axis=1).sum()) == 1


def test_snapshot_holds_no_heldout_row():
    snap = pd.read_csv(check.SNAPSHOT_PATH, dtype=str, keep_default_na=False)
    assert set(snap["split"]) <= set(check.VISIBLE_SPLITS)
    assert snap["proposition_id"].is_unique


# --- the whole check on the sample -------------------------------------------------------------------------------------------------

def test_clean_sample_has_no_finding(sample):
    r = check.check(sample)
    assert r["errors"] == 0 and r["warnings"] == 0, r["findings"]
    assert r["rows_checked"] > 0 and r["heldout_rows_not_loaded"] > 0
    assert set(r["rows_by_split"]) <= set(check.VISIBLE_SPLITS)


def test_heldout_is_never_requested(sample, monkeypatch):
    asked = []
    real = splitmod.read_split

    def spy(path, which, **kw):
        asked.append((which, kw.get("final_evaluation", False)))
        return real(path, which, **kw)

    monkeypatch.setattr(splitmod, "read_split", spy)
    check.check(sample, sample)
    assert asked and all(w != "heldout" and not fe for w, fe in asked)


def test_diff_against_itself_is_empty(sample):
    d = check.check(sample, sample)["diff"]
    assert d["changes"] == [] and d["added_rows"] == 0 and d["removed_rows"] == 0 and d["common_rows"] > 0


def _corrupt(sample: Path, out: Path) -> Path:
    df = pd.read_parquet(sample)
    t0 = pd.to_datetime(df["t0_date"])
    dev = df.index[df["verdict"].eq("fulfilled") & (t0 < "2025-01-01") & df["quantity"].eq("level")]
    df.loc[dev[0], "resolved_at"] = dt.date(2010, 1, 1)
    df.loc[dev[1], "realized"] = df.loc[dev[1], "realized"] * 4
    df.loc[dev[2], "fact_accession"] = None
    pd.concat([df, df.loc[[dev[3]]]]).to_parquet(out, index=False)
    return out


def test_cli_exit_codes(sample, tmp_path):
    assert check.main(["labels", "--labels", str(sample), "--out-dir", str(tmp_path / "ok")]) == 0
    assert (tmp_path / "ok" / "check.md").exists() and (tmp_path / "ok" / "check.json").exists()
    bad = _corrupt(sample, tmp_path / "bad.parquet")
    assert check.main(["labels", "--labels", str(bad)]) == 1
    names = {f["check"] for f in check.check(bad)["findings"]}
    assert {"unique_proposition_id", "outcome_after_t0", "scored_has_evidence", "realized_near_guidance"} <= names


def test_strict_fails_on_a_warning(sample, tmp_path):
    df = pd.read_parquet(sample)
    t0 = pd.to_datetime(df["t0_date"])
    i = df.index[df["verdict"].eq("fulfilled") & (t0 < "2025-01-01") & df["quantity"].eq("level")][0]
    df.loc[i, "realized"] = df.loc[i, "realized"] * 3
    warn = tmp_path / "warn.parquet"
    df.to_parquet(warn, index=False)
    assert check.main(["labels", "--labels", str(warn)]) == 0
    assert check.main(["labels", "--labels", str(warn), "--strict"]) == 1


# --- each check on synthetic rows ----------------------------------------------------------------------------------------------------

def _names(findings):
    return {f["check"] for f in findings}


def test_invariants_pass_on_a_good_row():
    assert check.invariants(frame(_rows())) == []


@pytest.mark.parametrize("row, name", [
    (_rows(realized=None), "scored_has_evidence"),
    (_rows(fact_accession=None), "scored_has_evidence"),
    (_rows(resolved_at=dt.date(2020, 1, 1)), "outcome_after_t0"),
    (_rows(split="live", t0_date=dt.date(2025, 3, 1), resolved_at=dt.date(2025, 6, 1)), "live_is_open"),
    (_rows(t0_date=dt.date(2025, 2, 1), resolved_at=dt.date(2025, 5, 1)), "development_before_2025"),
    (_rows(resolved_at=dt.date(2025, 1, 1)), "development_before_2025"),
    (_rows(verdict="indeterminate", reason=splitmod.OPEN_REASON, realized=None, resolved_at=None), "development_before_2025"),
])
def test_invariant_failures(row, name):
    assert name in _names(check.invariants(frame(row)))


def test_evidence_of_a_company_release_verdict_is_its_release():
    """label_store_v5 (ADR-0042): a verdict from another source has no XBRL fact; its document is `evidence_accession`."""
    ok = _rows(fact_accession=None, verdict_source="company_release", evidence_accession="0000000000-20-000001")
    assert "scored_has_evidence" not in _names(check.invariants(frame(ok)))
    assert "scored_has_evidence" in _names(check.invariants(frame({**ok, "evidence_accession": None})))
    xbrl = _rows(fact_accession=None, verdict_source="xbrl", evidence_accession="0000000000-20-000001")
    assert "scored_has_evidence" in _names(check.invariants(frame(xbrl)))


def test_evidence_of_a_non_numeric_verdict_is_its_quote_and_document_or_page():
    """M4-13 in label_store_v5 (ADR-0042 item 8): a verdict from later SEC filing text or the web states an event, so it has a quote and
    no realized value; a web page has its URL and may have no accession."""
    web = _rows(fact_accession=None, realized=None, verdict_source="web", evidence_accession=None,
                evidence_url="https://news.example.com/plant", evidence_quote="The plant opened in May 2020.")
    assert "scored_has_evidence" not in _names(check.invariants(frame(web)))
    assert "scored_has_evidence" in _names(check.invariants(frame({**web, "evidence_url": None})))
    assert "scored_has_evidence" in _names(check.invariants(frame({**web, "evidence_quote": None})))
    sec = {**web, "verdict_source": "sec_filing_text", "evidence_accession": "0000000001-20-000002", "evidence_url": None}
    assert "scored_has_evidence" not in _names(check.invariants(frame(sec)))
    release = {**sec, "verdict_source": "company_release"}          # a numeric source still needs its realized value
    assert "scored_has_evidence" in _names(check.invariants(frame(release)))


def test_repeated_proposition_id():
    assert "unique_proposition_id" in _names(check.invariants(frame(_rows(), _rows())))


def test_indeterminate_rows_need_no_evidence():
    assert check.invariants(frame(_rows(verdict="indeterminate", reason="fact_missing", realized=None, fact_accession=None,
                                        resolved_at=None))) == []


@pytest.mark.parametrize("row, flagged", [
    (_rows(realized=101.0), False),
    (_rows(realized=40.0), True),                                     # below 0.5x the midpoint
    (_rows(realized=250.0), True),                                    # above 2x
    (_rows(realized=150.0, guided_high=None), False),                 # a single guided value is the midpoint
    (_rows(quantity="yoy_pct", realized=12.0, guided_low=5.0, guided_high=10.0), False),
    (_rows(quantity="yoy_pct", realized=45.0, guided_low=5.0, guided_high=10.0), True),     # more than 25 points away
    (_rows(quantity="gm_level_pct", realized=38.2, guided_low=37.5, guided_high=38.5), False),
    (_rows(verdict="indeterminate", realized=1e9), False),            # only scored rows are checked
    # basis points: 1,000 bps (10 points), not 25 (a 2026-11-16 run on labels_20261112_r3 flagged 63 bps rows under the points rule)
    (_rows(quantity="gm_yoy_bps", realized=-900.0, guided_low=50.0, guided_high=50.0), False),
    (_rows(quantity="gm_yoy_bps", realized=-1200.0, guided_low=50.0, guided_high=50.0), True),
    # gross profit in usd: a ratio, like revenue levels
    (_rows(quantity="gp_level_usd", realized=2.2e8, guided_low=2.35e8, guided_high=2.65e8), False),
    (_rows(quantity="gp_level_usd", realized=2.2e7, guided_low=2.35e8, guided_high=2.65e8), True),
    # a usd change: the gap as a share of the base period's revenue
    (_rows(quantity="yoy_usd", realized=7.1e8, guided_low=-1.5e8, guided_high=-1.5e8, base_revenue=8.2e9), False),
    (_rows(quantity="yoy_usd", realized=-2.78e9, guided_low=-1.5e8, guided_high=-1.5e8, base_revenue=9.9e9), True),
    (_rows(quantity="yoy_usd", realized=-2.78e9, guided_low=-1.5e8, guided_high=-1.5e8), False),    # no base: not judged
    (_rows(quantity="something_new", realized=1e12), False),                                          # unknown unit: not judged
])
def test_far_from_guidance(row, flagged):
    assert len(check.far_from_guidance(frame(row))) == int(flagged)


def test_unchecked_quantities_are_counted():
    rows = frame(_rows(proposition_id="a#1", quantity="something_new"),
                 _rows(proposition_id="b#1", quantity="yoy_usd", guided_low=1.0, guided_high=1.0),
                 _rows(proposition_id="c#1"))
    assert check.unchecked_quantities(rows) == {"something_new": 1, "yoy_usd": 1}


def test_flagged_csv_holds_every_flagged_row(sample, tmp_path):
    df = pd.read_parquet(sample)
    t0 = pd.to_datetime(df["t0_date"])
    idx = df.index[df["verdict"].eq("fulfilled") & (t0 < "2025-01-01") & df["quantity"].eq("level")][:12]
    df.loc[idx, "realized"] = df.loc[idx, "realized"] * 5
    path = tmp_path / "many.parquet"
    df.to_parquet(path, index=False)
    check.main(["labels", "--labels", str(path), "--out-dir", str(tmp_path / "out")])
    got = pd.read_csv(tmp_path / "out" / "flagged.csv", dtype=str)
    assert len(got) == 12 and set(got["proposition_id"]) == set(df.loc[idx, "proposition_id"])
    assert "guidance_mid" in got and "accession" in got


def test_share_shift_needs_enough_rows():
    prev = frame(*[_rows(proposition_id=f"p{i}#1", verdict="fulfilled" if i < 80 else "not_fulfilled") for i in range(100)])
    moved = frame(*[_rows(proposition_id=f"p{i}#1", verdict="fulfilled" if i < 60 else "not_fulfilled") for i in range(100)])
    assert _names(check.share_shifts(moved, prev)) == {"fulfilled_share_shift"}
    assert check.share_shifts(moved.head(40), prev.head(40)) == []          # below MIN_SCORED rows: not reported
    assert check.share_shifts(prev, prev) == []


def test_diff_transitions():
    prev = frame(_rows(proposition_id="a#1"), _rows(proposition_id="b#1"), _rows(proposition_id="c#1"))
    cur = frame(_rows(proposition_id="a#1"), _rows(proposition_id="b#1", verdict="not_fulfilled", realized=90.0),
                _rows(proposition_id="d#1"))
    d = check.diff(cur, prev)
    assert d["common_rows"] == 2 and d["added_rows"] == 1 and d["removed_rows"] == 1
    got = {(c["column"], c["old"], c["new"], c["n"]) for c in d["changes"]}
    assert got == {("verdict", "fulfilled", "not_fulfilled", 1), ("realized", "value", "another value", 1)}
    assert "withdrawn_at" not in d["compared_columns"]                      # only columns both runs have
