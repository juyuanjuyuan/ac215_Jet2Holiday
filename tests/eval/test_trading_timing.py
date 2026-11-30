"""M4-04.7: leakage and timing rules of Test 1 and Test 2 (`src/eval/trading_tests.py`), on the committed event table and on synthetic
inputs. No price file is needed: the rules are about which rows and which dates a test may use.

  evidence rows   only claims issued from 2025-01-01; a development run never holds one, and a held-out run holds nothing else
  entry           the first return a claim earns is on the session after its entry day, and the entry day opens after acceptance
  probability     a development probability is its issue year's fold; breakpoints come from development rows only
  controls        nothing that became public after t0; a held-out claim's track record holds no held-out outcome
  labels          the module reads no label row of a held-out claim
"""
import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.eval import sessions
from src.eval import trading_events as te
from src.eval import trading_tests as tt

REPO = Path(__file__).resolve().parents[2]
EVIDENCE = REPO / "docs" / "evidence" / "ms4" / "trading"
T = pd.Timestamp
CAL = sessions.Sessions()
OPEN = pd.Timedelta(hours=9, minutes=30)


@pytest.fixture(scope="module")
def table():
    if not (EVIDENCE / "events.parquet").is_file():
        pytest.skip("docs/evidence/ms4/trading/events.parquet is not in this checkout")
    return tt.read_events(EVIDENCE / "events.parquet", EVIDENCE / "manifest.json")


def test_evidence_rows_are_the_claims_issued_from_2025(table):
    ev, _ = table
    held, dev = tt.rows_of(ev, "heldout"), tt.rows_of(ev, "development")
    assert len(held) + len(dev) == len(ev) and (held.t0_date >= T("2025-01-01")).all() and (dev.t0_date < T("2025-01-01")).all()
    assert held.p.notna().all() and held.p_families.isna().all() and (held.family == te.REGISTERED_FAMILY).all()
    # a row moved across the split date stops the run, whichever way
    for which, other in (("heldout", "development"), ("development", "heldout")):
        moved = ev.assign(split=ev.split.where(ev.claim_id != ev.claim_id[ev.split == other].iloc[0], which))
        with pytest.raises(tt.Stop, match="wrong side of 2025-01-01"):
            tt.rows_of(moved, which)


def test_the_first_return_of_a_position_is_after_its_entry_and_its_entry_after_acceptance(table):
    ev, _ = table
    d = ev[ev.status == "ok"]
    first = pd.DatetimeIndex([CAL.shift(x, 1) for x in d.entry_day])
    assert (d.entry_day + OPEN > d.t0_at).all()                       # the entry day opens after the guidance filing was accepted
    assert (first > d.entry_day).all()                                # the entry is at that day's close: no return of the entry day
    held = d.hold_sessions > 0
    assert (d.day2[held] >= first[held]).all() and (d.day0 + OPEN > d.release_at).all() and (d.release_at > d.t0_at).all()
    assert (d.est_last < d.day0).all()                                # the beta window ends before the event


def test_probabilities_are_out_of_sample_and_breakpoints_are_from_development_rows(table):
    ev, m = table
    dev = ev[ev.split == "development"]
    fold = "fold_" + dev.t0_date.dt.year.astype(str)
    assert (dev.p_source[dev.p.notna()] == fold[dev.p.notna()]).all() and (dev.p_families_source == fold).all()
    assert te.breakpoints(dev.p) == m["tercile_breakpoints"]
    assert (ev.p_source[ev.split == "heldout"] == te.HELDOUT_SOURCE).all()


def test_controls_never_use_a_number_public_after_t0():
    known = [dt.date(2022, 1, 31) + dt.timedelta(days=91 * i) for i in range(12)]
    fin = pd.DataFrame({"cik": "0000000001", "period_type": "Q", "period_status": "ok", "revenue_concept_suspect": False,
                        "period_end": [k - dt.timedelta(days=30) for k in known], "known_date_revenue": known,
                        "revenue_first_reported": [100.0 * (i + 1) for i in range(12)]})
    history = pd.DataFrame({"cik": "0000000001", "resolved_at": pd.to_datetime(known[:11]), "target": np.arange(11.0), "fulfilled": 1})
    t0 = pd.to_datetime(sorted(np.random.default_rng(0).choice(pd.date_range("2022-01-01", "2026-06-30"), 200, replace=False)))
    rows = pd.DataFrame({"cik": "0000000001", "t0_date": t0, "quantity": "level", "guided_low": 1.0, "guided_high": 2.0})
    z = tt.controls(rows, fin, history)
    for t, size, track in zip(t0, z.log_revenue_q, z.track_mean_surprise):
        seen = [r for k, r in zip(known, fin.revenue_first_reported) if k <= t.date()]              # public on or before t0
        assert (np.isnan(size) and not seen) or size == pytest.approx(np.log(seen[-1]))
        before = history.target[history.resolved_at < t]                                           # resolved strictly before t0
        assert (np.isnan(track) and before.empty) or track == pytest.approx(before.mean())
    assert z.track_mean_surprise[t0 >= T("2025-01-01")].nunique() == 1                               # a held-out claim: development outcomes only


def test_the_module_reads_no_label_row_of_a_heldout_claim():
    src = (REPO / "src" / "eval" / "trading_tests.py").read_text()
    assert "final_evaluation" not in src.replace("`final_evaluation`", "") and "read_split(" not in src and "verdict" not in src.replace("its verdict", "")


@pytest.mark.parametrize("which", ["development", "heldout"])
def test_committed_results_are_of_the_committed_table(table, which):
    path = EVIDENCE / "tests" / f"results_{which}.json"
    if not path.is_file():
        pytest.skip(f"{path.name} is not in this checkout")
    ev, m = table
    r = json.loads(path.read_text())
    assert r["split"] == which and r["evidence"] is (which == "heldout") and r["inputs"]["events"]["sha256"] == m["events"]["sha256"]
    assert r["heldout_access_log_lines"]["before"] == r["heldout_access_log_lines"]["after"]
    d = ev[(ev.split == which) & ev.p.notna()]
    reg = r["registered"]
    assert reg["counts"]["claims"] == len(d) and reg["tercile_breakpoints"] == {k: m["tercile_breakpoints"][k] for k in ("low", "high", "n")}
    assert set(reg["test1"]) == {"V1", "V2"} and {"V1", "V3", "V4"} <= set(reg["test2"])              # every registered variant is reported
    assert reg["test1"]["V1"]["claims"] == int((d.t1_cov == "covered").sum())
    pos = reg["test2"]["positions"]
    assert pos["claims"] == len(d) and pos["no_event"] == int((d.status != "ok").sum())
    assert pos["held"]["long"] + pos["held"]["short"] + pos["middle_tercile"] + sum(pos["not_held"].values()) == int((d.status == "ok").sum())
    if which == "heldout":
        assert r["families"] == {} and r["code"]["uncommitted_under_src"] == []                      # V5 has no held-out row; committed code
    else:
        assert sorted(r["families"]) == sorted(ev.family[ev.split == which].unique())
        for f, x in r["families"].items():
            g = ev[(ev.split == which) & (ev.family == f)]
            assert x["probability"] == "p_families" and x["counts"]["claims"] == len(g) and x["tercile_breakpoints"]["n"] == len(g)
        # V6, the families in one test: the one sort uses the manifest's breakpoints of all the development probabilities; the
        # within-family form uses each family's own (V5's), and holds exactly the positions the families hold on their own
        one, within = r["pooled"]["one_sort"], r["pooled"]["within_family"]
        n = int(((ev.split == which) & ev.p_families.notna()).sum())
        assert one["counts"]["claims"] == within["counts"]["claims"] == n == sum(x["counts"]["claims"] for x in r["families"].values())
        assert one["tercile_breakpoints"] == {k: m["tercile_breakpoints_families"][k] for k in ("low", "high", "n")}
        assert within["tercile_breakpoints"] == {f: x["tercile_breakpoints"] for f, x in r["families"].items()}
        for leg in ("long", "short"):
            assert within["test2"]["positions"]["held"][leg] == sum(x["test2"]["positions"]["held"][leg] for x in r["families"].values())
        assert one["test1"]["V1"]["claims"] == within["test1"]["V1"]["claims"] == sum(x["test1"]["V1"]["claims"] for x in r["families"].values())
    text = path.read_text().replace("no_permno", "")                                                # a count's name, not an identifier
    assert not any(word in text for word in ("permno", "dlyret", "claim_id", "\"cik\""))            # statistics only (ADR-0003)
