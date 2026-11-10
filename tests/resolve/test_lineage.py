"""Claim identity and lineage (M3-01.2). Offline, inline records."""
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import lineage as ln  # noqa: E402


def rec(pid, acc, t0, *, low=None, high=None, value=None, cik="1", family="revenue", basis="GAAP", target="FY2020", kind="explicit",
        comparison="level", direction="none", op="between", unit="usd", start=0, reaff=False):
    return {"proposition_id": pid, "cik": cik, "accession": acc, "char_start": start, "char_end": start + 10, "family": family, "basis": basis,
            "target": target, "target_kind": kind, "comparison": comparison, "direction": direction, "op": op, "value": value, "low": low,
            "high": high, "unit": unit, "reaffirmation": reaff, "_t0": t0}


def run(rows):
    df = pd.DataFrame(rows)
    t0 = df.set_index("proposition_id")["_t0"]
    return ln.build(ln.signed(df.drop(columns="_t0")), t0).set_index("proposition_id")


def test_events_through_a_lineage():
    d = run([rec("a", "A1", "2020-01-30", low=10, high=12),
             rec("b", "A2", "2020-04-30", low=10, high=12),            # same range
             rec("c", "A3", "2020-07-30", low=11, high=13),            # midpoint up
             rec("d", "A4", "2020-10-30", low=11.5, high=12.5),        # same midpoint, shorter
             rec("e", "A5", "2020-11-30", low=11, high=13),            # same midpoint, longer
             rec("f", "A6", "2020-12-15", low=9, high=10),             # down
             rec("g", "A7", "2020-12-20", op="none")])                 # no magnitude
    assert list(d.loc[list("abcdefg"), "event"]) == ["initial", "reiterated", "raised", "narrowed", "widened", "lowered", "not_comparable"]
    assert d["lineage_id"].nunique() == 1 and list(d.loc[list("abcdefg"), "lineage_seq"]) == list(range(1, 8))
    assert d.loc["c", "prev_proposition_id"] == "b" and d.loc["c", "days_since_prev"] == 91


def test_in_filing_duplicate_and_alternative():
    d = run([rec("a", "A1", "2020-01-30", low=10, high=12, start=100),
             rec("b", "A1", "2020-01-30", low=10, high=12, start=50),       # earlier in the filing: the first occurrence
             rec("c", "A1", "2020-01-30", low=14, high=15, start=200)])     # another range for the same lineage in the filing
    assert d.loc["a", "duplicate_of"] == "b" and d.loc["b", "duplicate_of"] is None
    assert d.loc["b", "event"] == "initial" and d.loc["c", "event"] == "alternative_in_filing" and pd.isna(d.loc["a", "event"])


def test_order_is_by_t0_not_by_input_and_never_uses_later_filings():
    rows = [rec("late", "Z9", "2021-03-01", low=20, high=22), rec("early", "B1", "2020-06-01", low=10, high=12)]
    d = run(rows)
    assert d.loc["early", "event"] == "initial" and d.loc["late", "event"] == "raised" and d.loc["late", "prev_proposition_id"] == "early"
    only_early = run(rows[1:])                                                  # adding a later filing changes nothing earlier
    assert only_early.loc["early", ["event", "lineage_seq"]].tolist() == d.loc["early", ["event", "lineage_seq"]].tolist()


def test_lineage_key():
    d = run([rec("a", "A1", "2020-01-30", low=1, high=2),
             rec("b", "A2", "2020-04-30", low=1, high=2, basis="non_GAAP"),        # another basis: another lineage
             rec("c", "A3", "2020-04-30", low=1, high=2, comparison="yoy", unit="pct"),
             rec("d", "A4", "2020-04-30", low=1, high=2, cik="2"),
             rec("e", "A5", "2020-04-30", low=1, high=2, kind="vague", target="next year"),     # no explicit period: no lineage
             rec("f", "A6", "2020-04-30", low=1, high=2, family="other"),                       # mixed-metric families: no lineage
             rec("g", "A7", "2020-04-30", low=1, high=2, family="none")])
    assert d.loc[list("abcd"), "lineage_id"].nunique() == 4 and d.loc[list("efg"), "lineage_id"].isna().all()
    assert d.loc[list("fg"), "claim_id"].notna().all()
    assert (d.loc[list("abcd"), "event"] == "initial").all()


def test_decrease_growth_is_signed_like_the_resolver():
    d = run([rec("a", "A1", "2020-01-30", low=2, high=3, comparison="yoy", unit="pct", direction="decrease"),     # down 2-3 %
             rec("b", "A2", "2020-04-30", low=4, high=5, comparison="yoy", unit="pct", direction="decrease")])    # down 4-5 %
    assert d.loc["b", "event"] == "lowered"


def test_vectorised_events_equal_the_reference_compare():
    pairs = [((10, 12), (10, 12)), ((10, 12), (11, 13)), ((10, 12), (9, 11)), ((10, 12), (10.5, 11.5)), ((10, 12), (9, 13))]
    for (a_lo, a_hi), (b_lo, b_hi) in pairs:
        d = run([rec("a", "A1", "2020-01-01", low=a_lo, high=a_hi), rec("b", "A2", "2020-02-01", low=b_lo, high=b_hi)])
        ref = ln.compare(pd.Series({"low": a_lo, "high": a_hi, "value": None, "unit": "usd"}),
                         pd.Series({"low": b_lo, "high": b_hi, "value": None, "unit": "usd"}))
        assert d.loc["b", "event"] == ref


def test_claim_id_is_stable_and_specific():
    a = run([rec("a", "A1", "2020-01-30", low=10, high=12)]).loc["a", "claim_id"]
    assert a == run([rec("a", "A1", "2020-01-30", low=10, high=12)]).loc["a", "claim_id"]
    assert a != run([rec("a", "A1", "2020-01-30", low=10, high=13)]).loc["a", "claim_id"]
    assert a != run([rec("a", "A1", "2020-01-30", low=10, high=12, start=5)]).loc["a", "claim_id"]


def test_reaffirmation_linker():
    d = run([rec("p1", "A1", "2020-01-30", low=10, high=12), rec("p2", "A1", "2020-01-30", family="capex", low=1, high=2),
             rec("q1", "A2", "2020-04-30", low=11, high=12),
             rec("s1", "A3", "2020-05-15", op="none", reaff=True),                          # most recent earlier filing for FY2020: A2
             rec("s2", "A4", "2020-05-15", op="none", reaff=True, target="FY2030"),         # nothing earlier for that period
             rec("s3", "A5", "2020-05-15", op="none", reaff=True, target=None, kind="none")])
    assert d.loc["s1", "reaffirms"] == "q1" and d.loc["s1", "link_status"] == "linked"
    assert d.loc["s2", "link_status"] == "no_earlier_guidance" and d.loc["s3", "link_status"] == "no_target_period"
    assert d.loc[["s1", "s2", "s3"], "lineage_id"].isna().all()


def test_missing_t0_stops():
    df = pd.DataFrame([rec("a", "A1", "2020-01-30", low=1, high=2)]).drop(columns="_t0")
    with pytest.raises(SystemExit, match="no t0"):
        ln.build(df, pd.Series(dtype=object))


def test_a_proposition_extracted_twice_from_one_span_is_one_claim():
    d = run([rec("a", "A1", "2020-01-30", low=10, high=12, start=7), rec("b", "A1", "2020-01-30", low=10, high=12, start=7)])
    assert d.loc["a", "claim_id"] == d.loc["b", "claim_id"] and d.loc["b", "duplicate_of"] == "a" and d.loc["a", "duplicate_of"] is None
