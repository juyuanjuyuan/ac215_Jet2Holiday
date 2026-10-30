"""Offline tests of the team extraction runner (src/extract/run.py) with a fake model runner: no claude CLI, no network, no GCS."""
import json

import pytest

from src.extract import run as R

TEXT = "Business Outlook\nQ4 2019 | GAAP\nRevenue | $19.2 billion\nWe expect to open 30 stores in 2020."
SPANS = [
    {"sent_id": "a" * 20, "start": 0, "end": 16, "section": "press_release_outlook", "char_start": 1000},
    {"sent_id": "b" * 20, "start": 17, "end": 31, "section": "press_release_outlook", "char_start": 1017},
    {"sent_id": "c" * 20, "start": 32, "end": 55, "section": "press_release_outlook", "char_start": 1032},
    {"sent_id": "d" * 20, "start": 56, "end": len(TEXT), "section": "press_release", "char_start": 1056},
]
META = {"0000000001-19-000001": {"accession": "0000000001-19-000001", "cik": "0000000001", "ticker": "TEST", "fye_month": 12, "form": "8-K",
                                 "t0_date": "2019-10-24", "filing_reports": "FY2019Q3"}}


def prop(quote, family="revenue", mag=None, **kw):
    p = {"quote": quote, "context_used": "Q4 2019 | GAAP", "metric_text": "Revenue", "metric_family": family, "basis": "GAAP", "direction": "none",
         "target_period": "FY2019Q4", "target_period_kind": "explicit", "comparison": "level", "base_period": None,
         "magnitude": mag or {"op": "=", "value": 19.2e9, "low": None, "high": None, "unit": "usd", "source": "stated"},
         "conditionality": "unconditional", "general_caveat": None, "reaffirmation_refers_to": None, "unscorable_reason": None}
    p.update(kw)
    return p


NONFIN = prop("We expect to open 30 stores in 2020.", family="none", metric_text="stores", target_period="FY2020",
              mag={"op": "=", "value": 30, "low": None, "high": None, "unit": "count", "source": "stated"}, comparison="level",
              unscorable_reason="out_of_scope_metric")


class Fake:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), 0

    def __call__(self, user):
        self.calls += 1
        a = self.answers.pop(0) if self.answers else {"propositions": []}
        if a == "error":
            return {"is_error": True, "error": "boom"}
        return {"structured_output": a, "total_cost_usd": 0.01, "usage": {"input_tokens": 10}, "modelUsage": {"claude-sonnet-5-5": {}}}



@pytest.fixture
def setup(tmp_path, monkeypatch):
    cfg, _ = R.load_config()
    cfg = json.loads(json.dumps(cfg))
    cfg["out_dir"] = str(tmp_path / "out")
    shard_file = tmp_path / "shards.json"
    shard_file.write_text(json.dumps({"shards": {"1": list(META)}}))
    cfg["shards"]["file"] = str(shard_file)
    monkeypatch.setattr(R, "git_commit", lambda: "deadbeef")

    def make(answers, cfg_sha="c" * 64, reviews=None):
        fake = Fake(answers)
        verifier = Fake(reviews if reviews is not None else [{"reviews": [], "missed": []}] * 10)
        ctx = R.make_ctx(cfg, cfg_sha, tmp_path, runner=fake, meta=META, doc_loader=lambda a: {"text": TEXT, "sentences": SPANS}, system="SYSTEM",
                         verifier=verifier)
        return ctx, fake
    return cfg, make, tmp_path


def test_grounding_schema_and_provenance(setup):
    cfg, make, _ = setup
    ctx, fake = make([{"propositions": [prop("Revenue | $19.2 billion"), NONFIN, prop("not in the text")]}])
    out = R.process(ctx, "0000000001-19-000001")
    assert out["status"] == "ok" and len(out["records"]) == 2 and len(out["rejected"]) == 1
    r = out["records"][0]
    assert r["proposition_id"] == "c" * 20 + "#1" and r["source"]["char_start"] == 1032 and r["resolvability_tier"] == 3
    assert r["extractor"]["model_id"] == "claude-sonnet-5-5" and len(r["extractor"]["input_sha256"]) == 64
    assert out["records"][1]["metric"]["family"] == "none"


def test_retry_when_nothing_grounds_and_on_errors(setup):
    _, make, _ = setup
    ctx, fake = make(["error", {"propositions": [prop("hallucinated")]}, {"propositions": [prop("Revenue | $19.2 billion")]}])
    out = R.process(ctx, "0000000001-19-000001")
    assert fake.calls == 3 and len(out["records"]) == 1 and len(out["chunks"][0]["attempts"]) == 3


def test_all_attempts_fail_marks_failed(setup):
    _, make, _ = setup
    ctx, _ = make(["error", "error", "error"])
    assert R.process(ctx, "0000000001-19-000001")["status"] == "failed"


def test_curly_quote_fallback_keeps_exact_span(setup):
    _, make, _ = setup
    ctx, _ = make([])
    doc = {"text": "We expect “strong” growth.", "sentences": [{"sent_id": "e" * 20, "start": 0, "end": 27, "section": "mdna", "char_start": 0}]}
    p = prop('We expect "strong" growth.', family="none", unscorable_reason="out_of_scope_metric", direction="increase", comparison="unspecified",
             mag={"op": None, "value": None, "low": None, "high": None, "unit": None, "source": "none"})
    recs, rej, _ = R.ground(R.Ctx(**{**ctx.__dict__, "meta": META["0000000001-19-000001"]}), [p], doc, 0, len(doc["text"]), "u", R.Counter(), set())
    assert not rej and recs[0]["raw_span"] == doc["text"]


def test_run_resume_pack_and_guards(setup, monkeypatch):
    cfg, make, tmp = setup
    ctx, fake = make([{"propositions": [prop("Revenue | $19.2 billion")]}])
    with pytest.raises(SystemExit):  # draft config: only --pilot
        R.cmd_run(cfg, "c" * 64, 1, None, pilot=False, ctx=ctx)
    assert R.cmd_run(cfg, "c" * 64, 1, None, pilot=True, ctx=ctx) == 0
    assert R.cmd_run(cfg, "c" * 64, 1, None, pilot=True, ctx=ctx) == 0 and fake.calls == 1  # resumed: nothing redone
    assert R.cmd_pack(cfg, "c" * 64, 1, pilot=True) == 0
    man = json.loads((tmp / "out" / "ext_doc_v1-pilot" / "shard_1.manifest.json").read_text())
    assert man["records"] == 1 and man["filings_ok"] == 1 and man["code_commits"] == ["deadbeef"]
    ctx2, _ = make([], cfg_sha="d" * 64)
    with pytest.raises(SystemExit):  # outputs made under another config are never mixed
        R.cmd_run(cfg, "d" * 64, 1, None, pilot=True, ctx=ctx2)
    with pytest.raises(SystemExit, match="approved_by is empty"):  # no upload without an approval
        R.cmd_upload({**cfg, "upload": {**cfg["upload"], "approved_by": None}}, 1)
    with pytest.raises(SystemExit, match="only a frozen run"):  # and never from a draft (pilot) run
        R.cmd_upload({**cfg, "upload": {**cfg["upload"], "approved_by": "x"}, "status": "draft"}, 1)


def test_chunks_overlap_and_cover():
    text = "\n".join("line %d %s" % (i, "x" * (i % 50)) for i in range(3000))
    w = R.chunks(text, 5000, 400)
    assert w[0][0] == 0 and w[-1][1] == len(text) and all(b - a <= 5000 for a, b in w)
    assert all(w[i + 1][0] < w[i][1] and w[i + 1][0] > w[i][0] for i in range(len(w) - 1))


def test_config_pins_model_and_schema_is_valid_json_schema():
    cfg, _ = R.load_config()
    assert cfg["model"]["id"] == "claude-sonnet-5-5" and cfg["verify"]["model"] == "claude-sonnet-5-5"
    assert cfg["examples"]["file"] == "data/annotation/examples_v1.jsonl" and cfg["examples"]["status"] == "frozen"
    assert sorted((cfg["shards"]["assignees"] or {}).values()) == ["emilyyyliuu", "ewu18", "juyuanjuyuan", "longtimenos", "paranxia919"]
    from jsonschema import Draft202012Validator
    Draft202012Validator.check_schema(R.OUTPUT_SCHEMA)


def test_shard_file_is_a_partition():
    s = json.loads((R.ROOT / "data/extraction/shards_v1.json").read_text())
    accs = [a for v in s["shards"].values() for a in v]
    assert len(accs) == len(set(accs)) == s["filings"] and len(s["shards"]) == s["n"] == 5


def test_verifier_keep_fix_drop_add(setup):
    _, make, _ = setup
    extracted = {"propositions": [prop("Revenue | $19.2 billion"), prop("Business Outlook", family="other", unscorable_reason="out_of_scope_metric")]}
    fixed = prop("Revenue | $19.2 billion", basis="unclear", unscorable_reason="other")
    review = {"reviews": [{"index": 0, "verdict": "fix", "reason": "basis", "fixed": fixed},
                          {"index": 1, "verdict": "drop", "reason": "a heading, not a proposition", "fixed": None}],
              "missed": [NONFIN, prop("not in the text")]}
    ctx, _ = make([extracted], reviews=[review])
    out = R.process(ctx, "0000000001-19-000001")
    assert out["status"] == "ok" and out["review_totals"] == {"fixed": 1, "dropped": 1, "added": 1, "add_rejected": 1}
    assert [r["extractor"]["parameters"]["origin"] for r in out["records"]] == ["fixed", "added"]
    assert out["records"][0]["metric"]["basis"] == "unclear" and out["records"][0]["extractor"]["name"] == "doc_llm_fewshot+verify"
    ch = out["chunks"][0]["review"]["changes"]
    assert ch[0]["verdict"] == "fix" and "basis" in ch[0]["fields"] and ch[1]["verdict"] == "drop"
    assert any("verifier addition rejected" in r["reason"] for r in out["rejected"])


def test_verifier_fix_that_does_not_ground_keeps_the_original(setup):
    _, make, _ = setup
    review = {"reviews": [{"index": 0, "verdict": "fix", "reason": "quote", "fixed": prop("made-up quote")}], "missed": []}
    ctx, _ = make([{"propositions": [prop("Revenue | $19.2 billion")]}], reviews=[review])
    out = R.process(ctx, "0000000001-19-000001")
    assert len(out["records"]) == 1 and out["records"][0]["extractor"]["parameters"]["origin"] == "kept_fix_rejected"


def test_verifier_failure_fails_the_filing_so_it_is_retried(setup):
    _, make, _ = setup
    ctx, _ = make([{"propositions": [prop("Revenue | $19.2 billion")]}], reviews=["error", "error", "error"])
    out = R.process(ctx, "0000000001-19-000001")
    assert out["status"] == "failed" and out["chunks"][0]["verified"] is False


def test_verify_message_lists_the_grounded_propositions():
    msg = R.verify_message(META["0000000001-19-000001"], TEXT, 1, 1, [prop("Revenue | $19.2 billion")])
    assert '"index": 0' in msg and "Revenue | $19.2 billion" in msg and TEXT in msg
    from jsonschema import Draft202012Validator
    Draft202012Validator.check_schema(R.VERIFY_SCHEMA)


def test_limit_messages_are_recognised_with_reset_times():
    from datetime import datetime
    ok, t = R.limit_info({"is_error": True, "result": "Claude AI usage limit reached|1792000000"})
    assert ok and t == 1792000000.0
    now = datetime(2026, 10, 15, 13, 0).astimezone()
    ok, t = R.limit_info({"is_error": True, "result": "5-hour limit reached ∙ resets 4pm"}, now=now)
    assert ok and datetime.fromtimestamp(t).astimezone().hour == 16
    ok, t = R.limit_info({"is_error": True, "result": "You've hit your limit · resets 2am"}, now=now)
    assert ok and t > now.timestamp()
    assert R.limit_info({"is_error": True, "api_error_status": 429}) == (True, None)
    assert R.limit_info({"is_error": True, "result": "invalid JSON"}) == (False, None)


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_gate_waits_until_reset_then_probes_and_the_call_is_retried_without_using_an_attempt(setup):
    cfg, make, tmp = setup
    clock = Clock()
    probes = iter([{"is_error": True, "limit": True}, {"structured_output": {"propositions": []}}])
    gate = R.LimitGate(cfg, lambda: next(probes), tmp / "limits.jsonl", sleep=clock.sleep, clock=clock)
    answers = iter([{"is_error": True, "limit": True, "reset_at": clock.t + 3600},
                    {"structured_output": {"propositions": []}, "modelUsage": {"claude-sonnet-5-5": {}}}])
    got, log = R.call_model(lambda u: next(answers), "u", "claude-sonnet-5-5", 1, gate=gate)
    assert got == {"propositions": []} and log[0]["limit"] and log[1]["accepted"]
    waited = clock.t - 1_000_000.0
    assert 3600 + 3 * 60 <= waited < 3600 + 3 * 60 + 16 * 60  # reset + margin, then one poll interval after a failed probe
    events = [json.loads(l)["event"] for l in (tmp / "limits.jsonl").read_text().splitlines()]
    assert events == ["limit", "resumed"]


def test_gate_gives_up_after_max_wait(setup):
    cfg, _, tmp = setup
    clock = Clock()
    cfg = {**cfg, "limits": {**cfg["limits"], "max_wait_hours": 1}}
    gate = R.LimitGate(cfg, lambda: {"is_error": True, "limit": True}, None, sleep=clock.sleep, clock=clock)
    with pytest.raises(R.LimitExhausted):
        gate.wait(None)


def test_a_shard_runs_only_for_its_assignee(setup):
    cfg, make, _ = setup
    ctx, _ = make([])
    frozen = {**cfg, "status": "frozen", "examples": {**cfg["examples"], "status": "frozen"}}
    with pytest.raises(SystemExit, match="assigned to longtimenos"):
        R.cmd_run(frozen, "c" * 64, 1, None, pilot=False, ctx=ctx, handle="someone_else")
    unassigned = {**frozen, "shards": {**frozen["shards"], "assignees": {**frozen["shards"]["assignees"], "2": None, 2: None}}}
    with pytest.raises(SystemExit, match="no assignee"):
        R.cmd_run(unassigned, "c" * 64, 2, None, pilot=False, ctx=ctx, handle="x")


def test_per_shard_lists_match_the_partition():
    s = json.loads((R.ROOT / "data/extraction/shards_v1.json").read_text())
    for k, accs in s["shards"].items():
        rows = (R.ROOT / f"data/extraction/shards_v1/shard_{k}.csv").read_text().splitlines()[1:]
        assert sorted(r.split(",")[0] for r in rows) == sorted(accs)


def test_start_skips_the_first_filings(setup):
    cfg, make, tmp = setup
    accs = ["0000000001-19-000001", "0000000001-19-000002", "0000000001-19-000003"]
    (tmp / "shards.json").write_text(json.dumps({"shards": {"1": accs}}))
    meta = {a: {**META["0000000001-19-000001"], "accession": a} for a in accs}
    fake = Fake([{"propositions": []}] * 5)
    ctx = R.make_ctx(cfg, "c" * 64, tmp, runner=fake, meta=meta, doc_loader=lambda a: {"text": TEXT, "sentences": SPANS}, system="SYSTEM",
                     verifier=Fake([{"reviews": [], "missed": []}] * 5))
    assert R.cmd_run(cfg, "c" * 64, 1, None, pilot=True, ctx=ctx, start=3) == 0
    assert sorted(p.stem for p in (tmp / "out" / "ext_doc_v1-pilot" / "shard_1").glob("0*.json")) == [accs[2]]


def test_filing_meta_leaves_out_filings_without_a_fiscal_year(tmp_path):
    import pandas as pd
    pd.DataFrame({"accession": ["a1", "a2", "a3", "a4"], "cik": ["0000000001"] * 4, "form": ["10-Q", "10-K", "10-Q", "8-K"],
                  "t0_date": pd.to_datetime(["2016-01-11"] * 4).date,
                  "fiscal_year": pd.array([2016, 2015, None, 2016], dtype="Int64"), "fiscal_quarter": pd.array([1, 4, None, None], dtype="Int64"),
                  "in_scope": [True, True, True, True]}).to_parquet(tmp_path / "filings.parquet")
    pd.DataFrame({"cik": ["0000000001"], "ticker_2015": ["TEST"], "fye_month": [12]}).to_parquet(tmp_path / "dim_company.parquet")
    m = R.filing_meta({"cache_dir": str(tmp_path)})
    assert sorted(m) == ["a1", "a2", "a4"]                              # a3 has no fiscal year (a transition period): left out
    assert [m[a]["filing_reports"] for a in ("a1", "a2", "a4")] == ["FY2016Q1", "FY2015", "FY2016"]
