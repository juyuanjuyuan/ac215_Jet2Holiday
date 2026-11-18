"""M4-12 pilot: non-GAAP actuals from the company's earnings release (src/resolve/nongaap_pilot.py). Offline: no LLM, no GCS."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import nongaap_pilot as npl  # noqa: E402


def rec(pid="aaa#1", cik="0000000001", t0="2016-01-28", span="We expect adjusted EPS of $3.65 to $3.72", label="FY2016",
        ctype="level", unit="usd", op="between", value=None, low=3.65, high=3.72, basis="non_GAAP", tier=3,
        reason="out_of_scope_metric", family="other", direction="increase", base=None):
    return {"proposition_id": pid, "cik": cik, "raw_span": span, "is_forward_looking": True, "resolvability_tier": tier,
            "unscorable_reason": reason, "direction": direction,
            "source": {"t0_date": t0, "accession": "acc-" + pid, "doc_type": "8-K"},
            "metric": {"family": family, "concept": None, "basis": basis},
            "target_period": {"label": label, "kind": "explicit", "quarters_ahead": None},
            "comparison": {"type": ctype, "base_period": base},
            "magnitude": {"op": op, "value": value, "low": low, "high": high, "unit": unit, "source": "stated"}}


# ---------------------------------------------------------------- selection

def test_claim_row_takes_out_of_scope_non_gaap_eps():
    row, why = npl.claim_row(rec())
    assert why == "ok" and row["measure"] == "eps" and row["quantity"] == "level" and (row["fy"], row["fq"]) == (2016, 4)
    assert (row["op"], row["low"], row["high"]) == ("between", 3.65, 3.72)


@pytest.mark.parametrize("kw,reason", [
    ({"basis": "GAAP"}, "not_non_gaap"),
    ({"tier": 2}, "not_tier3_fls"),
    ({"reason": "no_target_period"}, "unscorable_by_extractor"),
    ({"label": None}, "no_explicit_target"),
    ({"ctype": "level", "unit": "x"}, "quantity_not_read"),
    ({"ctype": "yoy", "unit": "pct", "base": "FY2014"}, "quantity_not_read"),
    ({"op": "between", "low": None}, "no_magnitude"),
    ({"span": "We expect an adjusted tax rate of 25% to 26%"}, "measure_not_read"),
    ({"span": "Adjusted EBITDA for the Industrial segment of $50 million to $55 million"}, "segment_hint"),
])
def test_claim_row_leaves_out_with_a_reason(kw, reason):
    assert npl.claim_row(rec(**kw)) == (None, reason)


def test_measure_order_and_revenue_family():
    assert npl.measure_of(rec(span="adjusted EPS on constant-currency sales growth of 4%")) == "eps"
    assert npl.measure_of(rec(span="Adjusted EBITDA of $1.2 billion")) == "ebitda"
    assert npl.measure_of(rec(span="Net sales growth of 4% to 6% in constant currency", family="revenue")) == "revenue"


def test_a_stated_decline_becomes_negative_growth():
    row, _ = npl.claim_row(rec(span="constant currency sales down 2% to 3%", ctype="yoy", unit="pct", low=2, high=3,
                               direction="decrease"))
    assert (row["quantity"], row["low"], row["high"]) == ("yoy_pct", -3.0, -2.0)


def test_select_keeps_development_first_issues_only():
    recs = [rec(pid="b#1", t0="2016-03-01"), rec(pid="a#1", t0="2016-01-28"), rec(pid="c#1", t0="2025-02-01", label="FY2025"),
            rec(pid="d#1", t0="2016-03-01", low=3.70, high=3.75)]
    c, funnel = npl.select_claims(recs, "2025-01-01")
    assert list(c["proposition_id"]) == ["a#1", "d#1"]          # b#1 restates a#1; c#1 is issued in the test period
    assert funnel["development_records"] == 3 and funnel["eligible_rows"] == 3 and funnel["claims"] == 2


# ---------------------------------------------------------------- releases

def sentences(rows):
    base = {"form": "8-K", "section": "press_release", "source_doc": "ex99", "fiscal_quarter": 4}
    out = []
    for i, r in enumerate(rows):
        out.append({**base, "sent_id": f"s{i}", "char_start": i * 100, **r})
    return pd.DataFrame(out, columns=npl.SENT_COLUMNS)


def test_full_year_claims_take_the_first_q4_release_after_the_claim():
    c = pd.DataFrame([npl.claim_row(rec())[0]])
    s = sentences([
        {"cik": "0000000001", "accession": "old", "t0_date": "2016-01-20", "fiscal_year": 2016, "text": "x"},   # before the claim
        {"cik": "0000000001", "accession": "q3", "t0_date": "2016-10-20", "fiscal_year": 2016, "fiscal_quarter": 3, "text": "x"},
        {"cik": "0000000001", "accession": "late", "t0_date": "2017-03-01", "fiscal_year": 2016, "text": "x"},
        {"cik": "0000000001", "accession": "q4", "t0_date": "2017-01-25", "fiscal_year": 2016, "text": "x"},
    ])
    m = npl.match_releases(c, s)
    assert (m["release_accession"].iloc[0], m["release_t0"].iloc[0]) == ("q4", "2017-01-25")


def test_release_text_is_in_document_order_and_cut_at_a_sentence():
    s = sentences([{"cik": "1", "accession": "a", "t0_date": "2017-01-25", "fiscal_year": 2016, "text": t, "char_start": cs}
                   for t, cs in (("second", 200), ("first", 0), ("third", 400))])
    assert npl.release_text(s, "a", 1000) == ("first\nsecond\nthird", False)
    assert npl.release_text(s, "a", 13) == ("first\nsecond", True)


def test_select_end_to_end_purges_releases_in_the_test_period(tmp_path):
    recs = [rec(pid="a#1", t0="2016-01-28"), rec(pid="b#1", t0="2024-02-01", label="FY2024"), rec(pid="c#1", t0="2017-01-30",
                                                                                                  label="FY2017")]
    (tmp_path / "r.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    proc = tmp_path / "proc"
    proc.mkdir()
    sentences([
        {"cik": "0000000001", "accession": "q4-2016", "t0_date": "2017-01-25", "fiscal_year": 2016, "text": "x"},
        {"cik": "0000000001", "accession": "q4-2024", "t0_date": "2025-01-30", "fiscal_year": 2024, "text": "x"},
    ]).to_parquet(proc / "sentences.parquet")
    funnel = npl.select(tmp_path / "r.jsonl", proc, tmp_path / "out")
    s = pd.read_csv(tmp_path / "out" / "sample.csv", dtype=str, keep_default_na=False)
    assert funnel["purged_release_after_split"] == 1 and funnel["claims_after_purge"] == 2
    assert set(s["proposition_id"]) == {"a#1", "c#1"}                            # b#1's outcome is reported in the test period
    assert dict(zip(s["proposition_id"], s["release_accession"])) == {"a#1": "q4-2016", "c#1": ""}


def test_draw_none_keeps_every_claim_sorted_by_id():
    c = pd.DataFrame({"proposition_id": ["c", "a", "b"]})
    assert list(npl.draw(c, None, 1, "hash")["proposition_id"]) == ["a", "b", "c"]


def test_select_reads_several_record_files(tmp_path):
    (tmp_path / "r1.jsonl").write_text(json.dumps(rec(pid="a#1", t0="2016-01-28")) + "\n")
    (tmp_path / "r2.jsonl").write_text(json.dumps(rec(pid="c#1", t0="2017-01-30", label="FY2017")) + "\n")
    proc = tmp_path / "proc"
    proc.mkdir()
    sentences([{"cik": "0000000001", "accession": "q4-2016", "t0_date": "2017-01-25", "fiscal_year": 2016, "text": "x"}]
              ).to_parquet(proc / "sentences.parquet")
    funnel = npl.select([tmp_path / "r1.jsonl", tmp_path / "r2.jsonl"], proc, tmp_path / "out")
    assert funnel["development_records"] == 2 and funnel["claims_after_purge"] == 2
    assert set(funnel["records_sha256"]) == {str(tmp_path / "r1.jsonl"), str(tmp_path / "r2.jsonl")}


# ---------------------------------------------------------------- reader and verdicts

TEXT = "Adjusted earnings per share rose to $3.78 from $3.48.\nNet sales | $4,412.0 | $4,296.3"


def answer(found=True, value=3.78, period="FY2016", basis="non_GAAP", quote="Adjusted earnings per share rose to $3.78 from $3.48.",
           computed=False):
    return {"found": found, "value": value if found else None, "computed": computed, "period": period, "basis": basis,
            "quote": quote if found else "", "note": ""}


def fake(*answers):
    it = iter(answers)

    def call(user):
        a = next(it)
        return {"structured_output": a, "modelUsage": {"claude-sonnet-5-5": {}}, "total_cost_usd": 0.01}
    return call


def test_read_stops_at_the_first_usage_limit_without_calling_for_the_queued_claims(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    sentences([{"cik": "0000000001", "accession": "q4-2016", "t0_date": "2017-01-25", "fiscal_year": 2016, "text": "x"}]
              ).to_parquet(proc / "sentences.parquet")
    recs = [rec(pid=f"p#{i}", low=3.0 + i / 100, high=4.0) for i in range(30)]
    (tmp_path / "r.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    assert npl.select(tmp_path / "r.jsonl", proc, tmp_path / "out")["sample"] == 30
    calls = []

    def limited(user):
        calls.append(user)
        raise npl.UsageLimit("429 usage_limit_reached")
    with pytest.raises(npl.UsageLimit):
        npl.read(proc, tmp_path / "out", call=limited)
    assert len(calls) <= 6                                                 # the workers' in-flight calls, not all 30
    assert (tmp_path / "out" / "answers.jsonl").read_text() == ""


def test_read_one_accepts_a_grounded_quote_first_time():
    out = npl.read_one(fake(answer()), "u", TEXT, 3, "claude-sonnet-5-5")
    assert (out["status"], out["grounded"], out["attempts"]) == ("ok", True, 1)


def test_read_one_retries_an_ungrounded_quote_then_records_it():
    bad = answer(quote="Adjusted EPS was $3.78.")
    out = npl.read_one(fake(bad, bad, bad), "u", TEXT, 3, "claude-sonnet-5-5")
    assert (out["status"], out["grounded"], out["attempts"]) == ("ungrounded", False, 3)
    out = npl.read_one(fake(bad, answer()), "u", TEXT, 3, "claude-sonnet-5-5")
    assert (out["status"], out["attempts"]) == ("ok", 2)


def test_read_one_takes_not_found_without_a_quote_and_rejects_another_model():
    assert npl.read_one(fake(answer(found=False)), "u", TEXT, 3, "claude-sonnet-5-5")["status"] == "ok"

    def other(user):
        return {"structured_output": answer(), "modelUsage": {"claude-haiku-5-5": {}}}
    assert npl.read_one(other, "u", TEXT, 2, "claude-sonnet-5-5")["status"] == "error"


def row(op="between", low=3.65, high=3.72, quantity="level", target="FY2016", release="q4"):
    return pd.Series({"op": op, "low": low, "high": high, "quantity": quantity, "target": target, "release_accession": release})


def ok(a):
    return {"status": "ok", "answer": a}


@pytest.mark.parametrize("r,a,verdict,reason", [
    (row(), ok(answer()), "fulfilled", None),
    (row(low=3.80, high=3.90), ok(answer()), "not_fulfilled", None),
    (row(op="=", low=3.80, high=3.80), ok(answer()), "fulfilled", None),            # within 1 % of a point amount
    (row(op="=", low=3.90, high=3.90), ok(answer()), "not_fulfilled", None),
    (row(op="<=", low=3.70, high=3.70), ok(answer()), "not_fulfilled", None),
    (row(release=""), None, "indeterminate", "no_release_for_target_period"),
    (row(), None, "indeterminate", "reader_missing"),
    (row(), {"status": "ungrounded", "answer": answer()}, "indeterminate", "reader_ungrounded"),
    (row(), ok(answer(found=False)), "indeterminate", "actual_not_stated"),
    (row(), ok(answer(period="FY2016Q4")), "indeterminate", "period_mismatch"),
    (row(), ok(answer(basis="GAAP")), "indeterminate", "gaap_figure_only"),
    (row(), ok(answer(value=3.87)), "indeterminate", "value_not_in_quote"),
])
def test_verdicts(r, a, verdict, reason):
    v = npl.verdict_of(r, a)
    assert (v["verdict"], v["reason"]) == (verdict, reason)


def test_point_growth_rate_has_half_a_point_of_tolerance():
    a = ok(answer(value=5.6, quote="sales grew 5.6% in constant currency"))
    assert npl.verdict_of(row(op="=", low=6.0, high=6.0, quantity="yoy_pct"), a)["verdict"] == "fulfilled"
    assert npl.verdict_of(row(op="=", low=6.2, high=6.2, quantity="yoy_pct"), a)["verdict"] == "not_fulfilled"


@pytest.mark.parametrize("value,quote,hit", [
    (658000000, "Cash flow from operations grew 12% to a record $658 million", True),
    (4412000000, "Net sales | $4,412.0 | $4,296.3", True),
    (3.78, "adjusted earnings per share rose to $3.78", True),
    (-2.0, "organic sales declined 2%", True),
    (3.87, "adjusted earnings per share rose to $3.78", False),
])
def test_value_in_quote(value, quote, hit):
    assert npl.value_in_quote(value, quote) is hit


def test_auth_errors_stop_the_run():
    assert npl.AUTH_RE.search("this login reached its time limit and cannot be renewed. Run `claude auth login`")


# ---------------------------------------------------------------- v1 changes

def test_operating_expense_claims_are_not_read():
    assert npl.measure_of(rec(span="Operating expense, excluding other operating income, to be up approximately 10%")) is None
    assert npl.measure_of(rec(span="Adjusted operating income is expected to grow 6% to 8%")) == "operating_income"


def test_hash_draw_keeps_a_claims_membership_when_others_leave():
    c = pd.DataFrame({"proposition_id": [f"p{i}#1" for i in range(50)]})
    a = npl.draw(c, 10, 7, "hash")
    gone = sorted(set(c["proposition_id"]) - set(a["proposition_id"]))[:15]          # 15 claims that were not drawn leave
    b = npl.draw(c[~c["proposition_id"].isin(gone)], 10, 7, "hash")
    assert list(a["proposition_id"]) == list(b["proposition_id"])
    assert len(npl.draw(c, 10, 7, "choice")) == 10


def test_longest_release_skips_a_short_pre_announcement():
    c = pd.DataFrame([npl.claim_row(rec())[0]])
    s = sentences([
        {"cik": "0000000001", "accession": "pre", "t0_date": "2017-01-10", "fiscal_year": 2016, "text": "preliminary range"},
        {"cik": "0000000001", "accession": "final", "t0_date": "2017-01-25", "fiscal_year": 2016, "text": "full results " * 20},
    ])
    assert npl.match_releases(c, s, "first")["release_accession"].iloc[0] == "pre"
    m = npl.match_releases(c, s, "longest")
    assert (m["release_accession"].iloc[0], m["n_releases"].iloc[0]) == ("final", 2)


def test_computed_values_only_for_growth_in_v1():
    a = ok(answer(value=18.1, computed=True, quote="Adjusted EBITDA | $80,009 | $57,124"))
    assert npl.verdict_of(row(op="between", low=12, high=14, quantity="level_pct"), a, ["yoy_pct"])["reason"] == "computed_not_allowed"
    assert npl.verdict_of(row(op="between", low=12, high=14, quantity="level_pct"), a, None)["verdict"] == "fulfilled"
    assert npl.verdict_of(row(op="between", low=6, high=9, quantity="yoy_pct"), ok(answer(value=7.0, computed=True)), ["yoy_pct"])[
        "verdict"] == "fulfilled"
