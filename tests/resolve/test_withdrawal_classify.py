"""Withdrawal classifier (ADR-0022): context, schema checks, quote grounding, resume, model check. Offline: a fake runner, no LLM call."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import withdrawal_classify as wc  # noqa: E402
from src.resolve import withdrawal_scan as ws  # noqa: E402

MODEL = "claude-sonnet-5-5"
TEXTS = ["Revenue for the quarter was $1.2 billion.",
         "Due to the uncertainty caused by COVID-19, the Company is withdrawing its previously issued guidance for fiscal 2020.",
         "The Company will provide an update when visibility improves.",
         "We are not providing guidance for 2021.",
         "Our board approved a dividend."]


def processed(tmp_path):
    d = tmp_path / "proc"
    d.mkdir()
    n = len(TEXTS)
    pd.DataFrame({"sent_id": [f"s{i}" for i in range(n)], "cik": ["0000000001"] * n, "accession": ["0000000001-20-000010"] * n,
                  "form": ["8-K"] * n, "t0_date": [pd.Timestamp("2020-04-02")] * n, "section": ["press_release"] * n,
                  "source_doc": ["ex99.htm"] * n, "char_start": [i * 200 for i in range(n)], "char_end": [i * 200 + 100 for i in range(n)],
                  "text": TEXTS}).to_parquet(d / "sentences.parquet", index=False)
    pd.DataFrame({"accession": ["0000000001-20-000010"], "cik": ["0000000001"], "form": ["8-K"], "t0_date": [pd.Timestamp("2020-04-02")],
                  "fiscal_year": [2020], "fiscal_quarter": [1], "ticker_2015": ["AAA"]}).to_parquet(d / "filings.parquet", index=False)
    pd.DataFrame({"cik": ["0000000001"], "ticker_2015": ["AAA"], "fye_month": [12]}).to_parquet(d / "dim_company.parquet", index=False)
    (d / "manifest.json").write_text(json.dumps({"run_id": "proc_x"}))
    ws.run(d, tmp_path / "scan")
    return d, tmp_path / "scan" / "candidates.csv"


def yes(quote, metric=("all",), scope="all_open", periods=()):
    return {"is_withdrawal": "yes", "metric_scope": list(metric), "period_scope": scope, "periods": list(periods),
            "evidence_quote": quote, "reason": "withdraws issued guidance"}


def fake(answers, model=MODEL):
    """A runner returning the given answers in turn, shaped like `claude -p --output-format json`."""
    calls = []

    def call(user):
        calls.append(user)
        a = answers[min(len(calls) - 1, len(answers) - 1)]
        return {"is_error": False, "structured_output": a, "modelUsage": {model: {}}}
    call.calls = calls
    return call


def test_scan_gives_one_candidate_and_context_marks_it(tmp_path):
    d, cand = processed(tmp_path)
    c = pd.read_csv(cand, dtype=str, keep_default_na=False)
    assert list(c["candidate_id"]) == ["w00001"] and c["sent_id"][0] == "s1"
    c["char_start"] = pd.to_numeric(c["char_start"])
    ctx = wc.contexts(c, pd.read_parquet(d / "sentences.parquet"), 2)["w00001"]
    assert ctx.splitlines() == [TEXTS[0], f">>> {TEXTS[1]} <<<", TEXTS[2], TEXTS[3]]


def test_grounded_yes_is_ok_with_provenance(tmp_path):
    d, cand = processed(tmp_path)
    call = fake([yes("the Company is withdrawing its previously issued guidance for fiscal 2020", scope="periods", periods=["FY2020"])])
    s = wc.run(cand, d, tmp_path / "out", call=call, log=lambda m: None)
    a = wc.load_answers(tmp_path / "out" / "answers.jsonl")
    assert len(a) == 1 and a["status"][0] == "ok" and a["grounded"][0]
    assert a["model"][0] == MODEL and len(a["prompt_sha256"][0]) == 64 and len(a["config_sha256"][0]) == 64
    assert s["ok_by_answer"] == {"yes": 1} and s["yes_by_period_scope"] == {"periods": 1}
    assert "fiscal year ends in month 12" in call.calls[0] and "the filing reports FY2020Q1" in call.calls[0]


def test_ungrounded_yes_is_retried_then_not_used(tmp_path):
    d, cand = processed(tmp_path)
    call = fake([yes("we withdraw all guidance")])                 # not in the text
    wc.run(cand, d, tmp_path / "out", call=call, log=lambda m: None)
    a = wc.load_answers(tmp_path / "out" / "answers.jsonl")
    assert a["status"][0] == "ungrounded" and a["attempts"][0] == 3 and len(call.calls) == 3


def test_retry_succeeds_after_invalid_answer(tmp_path):
    d, cand = processed(tmp_path)
    bad = yes("withdrawing its previously issued guidance", scope="none")          # a `yes` must have a scope
    call = fake([bad, yes("withdrawing its previously issued guidance")])
    wc.run(cand, d, tmp_path / "out", call=call, log=lambda m: None)
    a = wc.load_answers(tmp_path / "out" / "answers.jsonl")
    assert a["status"][0] == "ok" and a["attempts"][0] == 2


def test_quote_matching_ignores_whitespace_case_and_curly_quotes():
    assert wc.norm("The  Company’s\nGuidance") == wc.norm("the company's guidance")


def test_model_mismatch_is_an_error(tmp_path):
    d, cand = processed(tmp_path)
    wc.run(cand, d, tmp_path / "out", call=fake([yes("withdrawing its previously issued guidance")], model="other-model"),
           log=lambda m: None)
    a = wc.load_answers(tmp_path / "out" / "answers.jsonl")
    assert a["status"][0] == "error" and "model mismatch" in a["error"][0]


def test_rerun_skips_answered_and_refuses_another_prompt(tmp_path):
    d, cand = processed(tmp_path)
    wc.run(cand, d, tmp_path / "out", call=fake([{"is_withdrawal": "no", "metric_scope": [], "period_scope": "none", "periods": [],
                                                   "evidence_quote": "withdrawing", "reason": "x"}]), log=lambda m: None)
    again = fake([yes("withdrawing")])
    wc.run(cand, d, tmp_path / "out", call=again, log=lambda m: None)
    assert again.calls == [] and len(wc.load_answers(tmp_path / "out" / "answers.jsonl")) == 1
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text((REPO / "src/resolve/config/withdrawal_classify_v1.yaml").read_text() + "\n# changed\n")
    with pytest.raises(SystemExit, match="another config"):
        wc.run(cand, d, tmp_path / "out", config=cfg, call=again, log=lambda m: None)


@pytest.mark.parametrize("ans,why", [
    ({"is_withdrawal": "yes"}, "keys"),
    (dict(yes("q"), metric_scope=["all", "revenue"]), "metric_scope for yes"),
    (dict(yes("q"), metric_scope=["ebitda"]), "metric_scope"),
    (dict(yes("q", scope="periods", periods=[])), "period_scope for yes"),
    (dict(yes("q", scope="periods", periods=["2020"])), "periods"),
])
def test_valid_rejects(ans, why):
    assert wc.valid(ans) == why


def test_usage_limit_stops_the_run(tmp_path, monkeypatch):
    d, cand = processed(tmp_path)

    def limited(user):
        raise wc.UsageLimit("You've hit your limit")
    with pytest.raises(wc.UsageLimit):
        wc.run(cand, d, tmp_path / "out", call=limited, log=lambda m: None)
