"""Directional predicate across tiers (M3-01.3, ADR-0027 proposed). Offline: data/sample/processed (Apple's quarters)."""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import tiers as tr  # noqa: E402

AAPL = "0000320193"


@pytest.fixture(scope="module")
def ctx():
    return tr.load_ctx(REPO / "data/sample/processed")


def rec(tier=2, direction="increase", label="FY2019Q2", kind="explicit", ctype="yoy", t0="2018-11-06", basis="GAAP", family="revenue",
        op="none", low=None, high=None, value=None, unit=None, span="Revenue is expected to grow.", unscorable=None):
    return {"proposition_id": "p#1", "cik": AAPL, "is_forward_looking": True, "source": {"t0_date": t0, "accession": "A"},
            "metric": {"family": family, "basis": basis}, "resolvability_tier": tier, "unscorable_reason": unscorable, "direction": direction,
            "target_period": {"label": label, "kind": kind}, "comparison": {"type": ctype, "base_period": None},
            "magnitude": {"op": op, "low": low, "high": high, "value": value, "unit": unit, "source": "stated" if op != "none" else "none"},
            "raw_span": span}


def test_predicate():
    assert tr.predicate("increase", 0.1) == "fulfilled" and tr.predicate("increase", -0.1) == "not_fulfilled"
    assert tr.predicate("decrease", -3) == "fulfilled" and tr.predicate("increase", 0.0) == "not_fulfilled"
    assert tr.predicate("flat", 1.9) == "fulfilled" and tr.predicate("flat", -2.0) == "fulfilled" and tr.predicate("flat", 2.5) == "not_fulfilled"


@pytest.mark.parametrize("span,second", [
    ("we expect our net sales growth rate to decelerate in Q3 2021", True),
    ("year-over-year revenue growth rates will decelerate sequentially", True),
    ("we expect growth to moderate in the second half", True),
    ("we expect revenue to accelerate", True),
    ("we expect revenue to increase in fiscal 2019", False),
    ("revenue is expected to be between $60 and $62 billion", False),
])
def test_second_order_claims_are_excluded(span, second):
    assert (tr.scope_reason(rec(span=span)) == "second_order_claim") is second


def test_scope_reasons():
    assert tr.scope_reason(rec(basis="non_GAAP")) == "non_gaap_basis"
    assert tr.scope_reason(rec(family="capex")) == "out_of_scope_metric"
    assert tr.scope_reason(rec(tier=0)) == "tier_0"
    assert tr.scope_reason(rec(unscorable="no_comparison_base")) == "unscorable_by_extractor"
    assert tr.scope_reason(rec(tier=2, unscorable="no_direction_or_magnitude")) is None        # tier 2 lacks a magnitude by definition
    assert tr.scope_reason(rec(tier=1, unscorable="no_target_period")) is None                 # tier 1 is scored over the window
    assert tr.scope_reason(rec(tier=2, unscorable="no_target_period")) == "unscorable_by_extractor"
    assert tr.scope_reason(rec(tier=3, unscorable="no_direction_or_magnitude")) == "unscorable_by_extractor"


def test_tier2_yoy_uses_the_target_quarter(ctx):
    out = tr.resolve_direction(rec(direction="increase"), ctx)         # Apple FY2019Q2 revenue fell 5.1 % year over year
    assert out["dir_verdict"] == "not_fulfilled" and abs(out["dir_realized"] - (-5.1066)) < 1e-3
    assert out["dir_resolved_at"] == dt.date(2019, 5, 1) and out["dir_window"] == "FY2019Q2"
    assert tr.resolve_direction(rec(direction="decrease"), ctx)["dir_verdict"] == "fulfilled"
    assert tr.resolve_direction(rec(direction="flat"), ctx)["dir_verdict"] == "not_fulfilled"


def test_tier2_needs_a_directional_comparison(ctx):
    assert tr.resolve_direction(rec(ctype="unspecified"), ctx)["dir_reason"] == "comparison_not_directional"
    assert tr.resolve_direction(rec(direction="none"), ctx)["dir_reason"] == "no_direction"


def test_tier1_window_is_the_next_four_quarters(ctx):
    out = tr.resolve_direction(rec(tier=1, kind="vague", label=None, ctype="unspecified"), ctx)
    new = 84.31e9 + 58.015e9 + 53.809e9 + 64.04e9                     # FY2019 Q1-Q4, the first four quarters ending after t0
    old = 88.293e9 + 61.137e9 + 53.265e9 + 62.9e9                      # FY2018 Q1-Q4
    assert out["dir_window"] == "FY2019Q1-FY2019Q4" and abs(out["dir_realized"] - (new / old - 1) * 100) < 1e-9
    assert out["dir_resolved_at"] == dt.date(2019, 10, 31) and out["dir_verdict"] == "not_fulfilled"


def test_tier3_growth_direction_from_the_guidance_sign(ctx):
    g = dict(tier=3, direction="increase", op="between", low=2.0, high=4.0, unit="pct", span="revenue up 2% to 4%")
    out = tr.resolve_direction(rec(**g), ctx)
    assert out["dir_direction"] == "increase" and out["dir_direction_source"] == "guidance_sign" and out["dir_verdict"] == "not_fulfilled"
    down = tr.resolve_direction(rec(**dict(g, direction="decrease")), ctx)        # "down 2% to 4%": signed -4..-2
    assert down["dir_direction"] == "decrease" and down["dir_verdict"] == "fulfilled"
    assert tr.resolve_direction(rec(**dict(g, direction="flat")), ctx)["dir_reason"] == "direction_conflict"


def test_tier3_level_direction_is_implied_from_the_year_before_as_public_at_t0(ctx):
    lvl = dict(tier=3, direction="none", ctype="level", op="between", unit="usd")
    up = tr.resolve_direction(rec(**lvl, low=69e9, high=71e9), ctx)              # vs FY2018Q2 61.137bn, public 2018-05-02
    assert up["dir_direction"] == "increase" and up["dir_direction_source"] == "implied_from_level" and up["dir_verdict"] == "not_fulfilled"
    flat = tr.resolve_direction(rec(**lvl, low=59e9, high=61e9), ctx)            # -1.9 %: inside the flat band
    assert flat["dir_direction"] == "flat" and flat["dir_verdict"] == "not_fulfilled"   # realized -5.1 %
    early = tr.resolve_direction(rec(**lvl, low=69e9, high=71e9, t0="2018-04-15"), ctx)  # FY2018Q2 not public yet at t0
    assert early["dir_reason"] == "implied_direction_unknown"


def test_point_in_time(ctx):
    assert tr.resolve_direction(rec(t0="2019-04-15", label="FY2019Q1"), ctx)["dir_reason"] == "target_period_ended_before_t0"
    out = tr.resolve_direction(rec(), ctx)
    assert out["dir_resolved_at"] > dt.date(2018, 11, 6)


def test_check_gate():
    d = pd.DataFrame([{"dir_verdict": "fulfilled", "dir_reason": None, "dir_resolved_at": "2019-01-01", "t0_date": "2019-02-01"}])
    with pytest.raises(AssertionError, match="public at t0"):
        tr.check(d)


def test_every_reason_rule_v0_can_pass_through_is_allowed(ctx):
    from src.resolve import rule
    passed = {"no_target_period", "half_year_not_mapped_v0", "comparison_not_supported_v0", "unit_not_supported_v0", "no_magnitude",
              "base_period_not_prior_year"}
    assert passed <= set(rule.REASONS) and passed <= set(tr.DIR_REASONS)
    out = tr.resolve_direction(rec(tier=3, label="FY2019H1", op="between", low=1, high=2, unit="pct"), ctx)
    assert out["dir_reason"] == "half_year_not_mapped_v0"
    tr.check(pd.DataFrame([dict(out, t0_date="2018-11-06")]))


def test_window_with_two_rows_for_one_quarter_is_ambiguous(ctx):
    fin = ctx.fin
    dup = fin[(fin.cik == AAPL) & (fin.period_type == "Q") & (fin.fiscal_year == 2019) & (fin.fiscal_quarter == 2)]
    c2 = tr.Ctx(pd.concat([fin, dup]), ctx.fye_month, ctx.last_known, ctx.stopped)
    out = tr.resolve_direction(rec(tier=1, kind="vague", label=None, ctype="unspecified"), c2)
    assert out["dir_reason"] == "target_period_ambiguous"
