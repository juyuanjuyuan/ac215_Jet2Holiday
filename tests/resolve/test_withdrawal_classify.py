"""Offline tests for the LLM classification of withdrawal candidates (M3-01.5, ADR-0022). A fake runner replaces `claude -p`."""
import datetime as dt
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


def sentences():
    rows = [
        ("a1", "0000000001", "0000000001-20-000010", "8-K", dt.date(2020, 3, 20), "press_release", "EX-99.1", 0, 40,
         "COVID-19 has disrupted our stores."),
        ("a2", "0000000001", "0000000001-20-000010", "8-K", dt.date(2020, 3, 20), "press_release", "EX-99.1", 41, 120,
         "The Company is withdrawing its full-year 2020 guidance issued on February 5."),
        ("a3", "0000000001", "0000000001-20-000010", "8-K", dt.date(2020, 3, 20), "press_release", "EX-99.1", 121, 160,
         "It will update investors when conditions allow."),
        ("b1", "0000000002", "0000000002-20-000003", "10-Q", dt.date(2020, 5, 1), "mdna", "10-Q", 0, 90,
         "Deposits rose; customers suspended withdrawals and our outlook is unchanged in some respects."),
        ("b2", "0000000002", "0000000002-20-000003", "10-Q", dt.date(2020, 5, 1), "mdna", "10-Q", 91, 150,
         "We may suspend our guidance if conditions worsen."),
    ]
    return pd.DataFrame(rows, columns=ws.SENT_COLS)


@pytest.fixture
def setup(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    sentences().to_parquet(proc / "sentences.parquet", index=False)
    pd.DataFrame({"accession": ["0000000001-20-000010", "0000000002-20-000003"], "ticker_2015": ["AAA", "BBB"]}
                 ).to_parquet(proc / "filings.parquet", index=False)
    (proc / "manifest.json").write_text(json.dumps({"run_id": "proc_x"}))
    scan = tmp_path / "scan"
    ws.run(proc, scan)
    prompt = tmp_path / "prompt.md"
    prompt.write_text("test prompt v1")
    cfg = {"run_id": "cls_test", "status": "frozen", "candidates_dir": str(scan), "processed_dir": str(proc),
           "out_dir": str(tmp_path / "out"), "prompt": str(prompt), "context_sentences": 2,
           "model": {"id": MODEL, "effort": "medium"}, "runner": {"max_attempts": 3}, "limits": {}}
    return cfg, scan


class FakeRunner:
    """Returns queued answers per candidate (matched on the sentence text), like the parsed `claude -p --output-format json` result."""

    def __init__(self, plan):
        self.plan, self.calls = plan, []

    def __call__(self, user):
        self.calls.append(user)
        for key, answers in self.plan.items():
            if key in user.split("SENTENCE:")[1].split("CONTEXT AFTER:")[0]:
                a = answers.pop(0) if len(answers) > 1 else answers[0]
                if a == "LIMIT":
                    return {"is_error": True, "limit": True, "reset_at": None}
                if a == "WRONG_MODEL":
                    return {"structured_output": {}, "modelUsage": {"claude-opus-5-5": {}}, "total_cost_usd": 0.01}
                return {"structured_output": a, "modelUsage": {MODEL: {}}, "total_cost_usd": 0.01}
        raise AssertionError("unexpected call")


def ans(label, evidence, period=None, metric=None):
    return {"is_withdrawal": label, "period_scope": period, "metric_scope": metric, "evidence": evidence, "reason": "r"}


def test_candidates_and_context(setup):
    cfg, scan = setup
    cand = wc.load_candidates(scan)
    assert list(cand["candidate_id"]) == ["w00001", "w00002", "w00003"]        # the checker sheet's ids, in the same order
    ctx = wc.add_context(cand, sentences(), 2).set_index("sent_id")
    assert ctx.loc["a2", "context_before"] == "COVID-19 has disrupted our stores."
    assert ctx.loc["a2", "context_after"] == "It will update investors when conditions allow."
    assert ctx.loc["b1", "context_before"] == "" and ctx.loc["b2", "context_after"] == ""
    full = wc.add_context(cand, sentences(), 2)
    msg = wc.user_message(full[full["sent_id"] == "a2"].iloc[0])
    assert "withdraw" not in msg.split("SENTENCE:")[0].lower()                  # the phrase-list class is not shown


def test_ids_must_match_the_checker_sheet(setup):
    cfg, scan = setup
    sheet = pd.read_csv(scan / "checker_sheet.csv", dtype=str, keep_default_na=False)
    sheet.iloc[::-1].to_csv(scan / "checker_sheet.csv", index=False)
    with pytest.raises(SystemExit, match="same order"):
        wc.load_candidates(scan)


def test_grounding():
    row = pd.Series({"context_before": "Stores closed.", "text": "We are withdrawing our 2020 “guidance”.", "context_after": ""})
    assert wc.grounded(ans("yes", 'withdrawing our 2020 "guidance"'), row)    # curly quotes and spacing normalized
    assert wc.grounded(ans("no", "Stores closed."), row)
    assert not wc.grounded(ans("yes", "we withdraw all guidance"), row)        # not in the text
    assert not wc.grounded(ans("maybe", "Stores closed."), row)
    assert not wc.grounded(ans("yes", ""), row)


def test_run_retries_ungrounded_caches_and_reruns_nothing(setup):
    cfg, _ = setup
    plan = {"is withdrawing": [ans("yes", "quoted from nowhere"), ans("yes", "withdrawing its full-year 2020 guidance", "FY2020", "all")],
            "customers suspended": [ans("no", "customers suspended withdrawals")],
            "We may suspend": [ans("no", "invented")]}                         # never grounded -> failed after 3 attempts
    fake = FakeRunner(plan)
    s = wc.cmd_run(cfg, "cfgsha", runner=fake, log=lambda m: None)
    assert s["status"] == {"ok": 2, "failed": 1, "pending": 0}
    assert s["labels"] == {"yes": 1, "no": 1, "unsure": 0}
    assert len(fake.calls) == 2 + 1 + 3
    res = pd.read_csv(Path(cfg["out_dir"]) / "cls_test" / "results.csv", dtype=str, keep_default_na=False).set_index("candidate_id")
    assert res.loc["w00001", "is_withdrawal"] == "yes" and res.loc["w00001", "period_scope"] == "FY2020"
    assert res.loc["w00003", "status"] == "failed" and res.loc["w00003", "is_withdrawal"] == ""
    # rerun: the two ok answers are cached; only the failed one is tried again
    fake2 = FakeRunner({"We may suspend": [ans("no", "We may suspend our guidance")]})
    s2 = wc.cmd_run(cfg, "cfgsha", runner=fake2, log=lambda m: None)
    assert len(fake2.calls) == 1 and s2["status"] == {"ok": 3, "failed": 0, "pending": 0}
    # a third run makes no call at all
    assert wc.cmd_run(cfg, "cfgsha", runner=FakeRunner({}), log=lambda m: None)["status"]["ok"] == 3


def test_changed_config_or_prompt_reclassifies(setup):
    cfg, _ = setup
    every = {"is withdrawing": [ans("yes", "withdrawing its full-year 2020 guidance")],
             "customers suspended": [ans("no", "customers suspended withdrawals")],
             "We may suspend": [ans("no", "We may suspend our guidance")]}
    wc.cmd_run(cfg, "cfgsha", runner=FakeRunner(every), log=lambda m: None)
    fake = FakeRunner(every)
    s = wc.cmd_run(cfg, "another-config-sha", runner=fake, log=lambda m: None)
    assert len(fake.calls) == 3 and s["config_sha256"] == "another-config-sha"


def test_limit_waits_without_using_an_attempt_and_wrong_model_is_rejected(setup):
    cfg, _ = setup

    class Gate:
        waits = 0

        def wait(self, reset_at):
            Gate.waits += 1

    plan = {"is withdrawing": ["LIMIT", "WRONG_MODEL", ans("yes", "withdrawing its full-year 2020 guidance")],
            "customers suspended": [ans("no", "customers suspended withdrawals")],
            "We may suspend": [ans("no", "We may suspend our guidance")]}
    s = wc.cmd_run(cfg, "cfgsha", runner=FakeRunner(plan), gate=Gate(), log=lambda m: None)
    assert Gate.waits == 1 and s["status"]["ok"] == 3
    rec = json.loads((Path(cfg["out_dir"]) / "cls_test" / "w00001.json").read_text())
    assert [("limit" in a, "model mismatch" in str(a.get("error"))) for a in rec["attempts"]] == [(True, False), (False, True), (False, False)]


def test_limit_option_runs_a_pilot(setup):
    cfg, _ = setup
    fake = FakeRunner({"is withdrawing": [ans("yes", "withdrawing its full-year 2020 guidance")]})
    s = wc.cmd_run(cfg, "cfgsha", limit=1, runner=fake, log=lambda m: None)
    assert len(fake.calls) == 1 and s["status"] == {"ok": 1, "failed": 0, "pending": 2}
