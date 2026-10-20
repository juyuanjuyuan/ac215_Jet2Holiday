"""Offline tests for the LLM outcome baseline (M2-09.3): synthetic resolver rows and XBRL periods, no GCS, no network, no model."""
import datetime as dt
import json

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.predict import llm

D = dt.date
CIK = "0000000001"
TARGET_REALIZED = 104_321_987_654.0
HELD_OUT_REALIZED = 777_777_777_777.0


def row(pid, t0, label, verdict, realized, resolved, lo=100e9, hi=110e9, quantity="level", cik=CIK):
    return {"processed_run": "fx", "rule_version": "resolve_v0", "proposition_id": pid, "cik": cik, "accession": f"acc-{pid}",
            "doc_type": "8-K", "t0_date": t0, "target_label": label, "op": "between", "verdict": verdict, "reason": None,
            "quantity": quantity, "guided_low": lo, "guided_high": hi, "tolerance": 0.0, "realized": realized, "resolved_at": resolved,
            "period_type": "Q", "period_start": None, "period_end": None, "comparison_type": "level" if quantity == "level" else "yoy",
            "unit": "usd" if quantity == "level" else "pct", "conditionality": "unconditional"}


ROWS = [
    row("p1#1", D(2019, 1, 30), "FY2019Q1", "fulfilled", 105e9, D(2019, 4, 30)),
    row("p2#1", D(2019, 4, 30), "FY2019Q2", "not_fulfilled", 98e9, D(2019, 7, 30)),          # resolved on the target's t0: excluded
    row("p3#1", D(2019, 2, 15), "FY2019Q1x", "fulfilled", 101e9, D(2019, 7, 1)),             # resolved before the target's t0
    row("target#1", D(2019, 7, 30), "FY2019Q3", "fulfilled", TARGET_REALIZED, D(2019, 10, 30), lo=102e9, hi=108e9),
    row("growth#1", D(2019, 7, 30), "FY2019Q3", "fulfilled", 9.5, D(2019, 10, 30), lo=5.0, hi=10.0, quantity="yoy_pct"),
    row("held#1", D(2025, 2, 1), "FY2025Q2", "fulfilled", HELD_OUT_REALIZED, D(2025, 7, 30)),
    row("indet#1", D(2019, 5, 1), "FY2019Q4", "indeterminate", None, None),
]


def write_resolved(path):
    df = pd.DataFrame(ROWS)
    schema = pa.schema([(c, pa.date32() if c in ("t0_date", "resolved_at", "period_start", "period_end") else
                         (pa.float64() if c in ("guided_low", "guided_high", "tolerance", "realized") else pa.string()))
                        for c in df.columns])
    pq.write_table(pa.Table.from_pandas(df, schema=schema, preserve_index=False), path)


def fin_frame():
    recs = []
    quarters = [(2018, 4, D(2018, 10, 1), D(2018, 12, 31), D(2019, 1, 30), 90e9),
                (2019, 1, D(2019, 1, 1), D(2019, 3, 31), D(2019, 4, 30), 105e9),
                (2019, 2, D(2019, 4, 1), D(2019, 6, 30), D(2019, 7, 30), 98e9),
                (2019, 3, D(2019, 7, 1), D(2019, 9, 30), D(2019, 10, 30), TARGET_REALIZED)]  # known after the target's t0
    for fy, fq, s, e, known, rev in quarters:
        recs.append({"cik": CIK, "period_type": "Q", "period_status": "ok", "revenue_concept_suspect": False, "fiscal_year": fy,
                     "fiscal_quarter": fq, "period_start": s, "period_end": e, "revenue_first_reported": rev, "revenue_yoy": 0.1,
                     "known_date_revenue": known, "known_date_yoy": known, "known_date_qoq": known, "known_date_gm": known,
                     "known_date_gm_yoy": known, "known_date_gm_qoq": known, "revenue_latest": rev * 1.01})
    return pd.DataFrame(recs)


def dim_frame():
    return pd.DataFrame([{"cik": CIK, "name_universe": "Example Corp", "ticker_2015": "EXMP", "fiscal_year_end": "1231"}])


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "resolved_v0.parquet"
    write_resolved(path)
    cfg = llm.load_config()
    rows = llm.read_dev_rows(path)
    claims = llm.dev_claims(rows)
    return cfg, rows, claims, path


def prompt_for(cfg, rows, claims, pid):
    c = next(c for c in claims.itertuples() if c.proposition_id == pid)
    return llm.build_prompt(cfg, c, rows, fin_frame(), dim_frame())


def test_held_out_rows_are_never_read(setup):
    cfg, rows, claims, _ = setup
    assert (rows["t0_date"] < pd.Timestamp("2025-01-01")).all()
    assert "held#1" not in set(rows["proposition_id"])
    for pid in claims["proposition_id"]:
        p = prompt_for(cfg, rows, claims, pid)
        assert "777777777777" not in p["user"] + p["developer"]


def test_prompt_has_no_outcome_of_its_own_claim(setup):
    cfg, rows, claims, _ = setup
    p = prompt_for(cfg, rows, claims, "target#1")
    text = p["user"] + p["developer"]
    assert "104321987654" not in text and "2019-10-30" not in text
    payload = json.loads(p["user"].split("\n", 1)[1].rsplit("\n\nGive", 1)[0])
    assert set(payload["claim"]) >= {"guided_low", "guided_high", "target_period"}
    assert not {"realized", "verdict", "resolved_at"} & set(payload["claim"])


def test_history_only_resolved_before_t0(setup):
    cfg, rows, claims, _ = setup
    p = prompt_for(cfg, rows, claims, "target#1")
    payload = json.loads(p["user"].split("\n", 1)[1].rsplit("\n\nGive", 1)[0])
    periods = [e["target_period"] for e in payload["earlier_claims"]]
    assert periods == ["FY2019Q1", "FY2019Q1x"]  # FY2019Q2 became public on t0 itself: not before t0
    assert all(e["result_public_on"] < "2019-07-30" for e in payload["earlier_claims"])
    quarters = [(q["fiscal_year"], q["fiscal_quarter"]) for q in payload["revenue_history"]]
    assert quarters == [(2018, 4), (2019, 1), (2019, 2)]  # FY2019Q3 revenue was first reported after t0
    assert all(q["public_on"] <= "2019-07-30" for q in payload["revenue_history"])


def test_harmony_rendering(setup):
    cfg, rows, claims, _ = setup
    p = prompt_for(cfg, rows, claims, "target#1")
    h = llm.harmony(cfg, "gpt-oss-20b", p)
    assert h.startswith("<|start|>system<|message|>You are ChatGPT")
    assert "Knowledge cutoff: 2024-06\nCurrent date: 2019-07-30\n\nReasoning: medium" in h
    assert "<|start|>developer<|message|># Instructions\n\n" in h and h.endswith("<|start|>assistant")
    assert "functions" not in h  # no tools


def test_rule_text_follows_the_resolver_predicate():
    assert "at least the low end of the range, 102,000,000,000 US dollars" in llm.rule_text("between", 102e9, 108e9, 0, "level")
    assert "at least 5 percent" in llm.rule_text(">=", 5.0, 5.0, 0, "yoy_pct")
    assert "at most 3 percent" in llm.rule_text("<=", 3.0, 3.0, 0, "yoy_pct")
    assert "minus a tolerance of 0.5 percent" in llm.rule_text("=", 8.5, 8.5, 0.5, "yoy_pct")


@pytest.mark.parametrize("raw,text,marker", [
    ('<|channel|>analysis<|message|>think<|end|><|start|>assistant<|channel|>final<|message|>{"a": 1}<|return|>', '{"a": 1}', True),
    ('analysisthinking...assistantfinal{"a": 1}', '{"a": 1}', True),
    ('{"a": 1}', '{"a": 1}', False),
])
def test_final_text(raw, text, marker):
    assert llm.final_text(raw) == (text, marker)


@pytest.mark.parametrize("text,ok,err", [
    ('{"predicted_value": 1.5e11, "p_fulfilled": 0.8}', True, None),
    ('Here: {"predicted_value": 7, "p_fulfilled": 1}', True, None),
    ('{"predicted_value": "high", "p_fulfilled": 0.8}', False, "predicted_value not a finite number"),
    ('{"predicted_value": 7, "p_fulfilled": 1.2}', False, "p_fulfilled not in [0, 1]"),
    ("no json", False, "no JSON object"),
    ("", False, "empty"),
])
def test_parse_answer(text, ok, err):
    a, e = llm.parse_answer(text)
    assert (a is not None) == ok and e == err


def test_select_smoke_is_deterministic_and_capped(setup):
    cfg, rows, claims, _ = setup
    a = llm.select_smoke(claims, 2, cfg["seed"])
    b = llm.select_smoke(claims, 2, cfg["seed"])
    assert list(a["proposition_id"]) == list(b["proposition_id"]) and len(a) == 2


def test_dry_run_makes_no_call(setup, tmp_path):
    cfg, rows, claims, _ = setup
    prompts = [prompt_for(cfg, rows, claims, pid) for pid in claims["proposition_id"]]

    def boom(*a, **k):
        raise AssertionError("network call in a dry run")

    plan = llm.run_calls(cfg, prompts, "gpt-oss-20b", "ollama", "http://x", "gpt-oss:20b", "test", tmp_path, False, http=boom)
    assert plan["to_call"] == len(prompts) and plan["example_request"]["raw"] is True
    assert plan["example_request"]["options"]["temperature"] == 1.0 and plan["example_request"]["options"]["top_p"] == 1.0
    assert not (tmp_path / "responses").exists()


def fake_ollama(answer_for):
    calls = []

    def http(url, body, headers=None):
        if url.endswith("/api/version"):
            return 200, {"version": "0.30.0"}
        if url.endswith("/api/tags"):
            return 200, {"models": [{"name": "gpt-oss:20b", "digest": "abc123"}]}
        calls.append(body)
        assert "Authorization" not in (headers or {})
        return 200, {"response": f"analysis...assistantfinal{answer_for(body)}", "done_reason": "stop",
                     "prompt_eval_count": 900, "eval_count": 300}
    return http, calls


def test_execute_caches_resumes_and_reports(setup, tmp_path):
    cfg, rows, claims, _ = setup
    prompts = [prompt_for(cfg, rows, claims, pid) for pid in claims["proposition_id"]]
    http, calls = fake_ollama(lambda b: json.dumps({"predicted_value": 105e9 if "US dollars" in b["prompt"] else 8.0,
                                                    "p_fulfilled": 0.9}))
    p1 = llm.run_calls(cfg, prompts[:1], "gpt-oss-20b", "ollama", "http://x", "gpt-oss:20b", "ollama test", tmp_path, True, http=http)
    p2 = llm.run_calls(cfg, prompts, "gpt-oss-20b", "ollama", "http://x", "gpt-oss:20b", "ollama test", tmp_path, True, http=http)
    assert p1["called"] == 1 and p2["called"] == len(prompts) - 1 and len(calls) == len(prompts)
    recs = {json.loads(f.read_text())["claim_id"]: json.loads(f.read_text())
            for f in (tmp_path / "responses" / "gpt-oss-20b").glob("*.json")}
    r = next(iter(recs.values()))
    assert r["serving_info"]["model_digest"] == "abc123" and r["prompt_hash"] == llm.prompt_hash(cfg)
    rep = llm.smoke_report(cfg, prompts, recs)
    assert rep["valid_json"] == len(prompts) and rep["unit_bad"] == 0 and rep["final_marker_found"] == len(prompts)
    assert "realized" not in json.dumps(rep["rows"])


def test_unit_check_flags_wrong_scale(setup):
    cfg = setup[0]
    assert llm.unit_ok(cfg, "level", 105e9, 105e6) is False      # millions instead of dollars
    assert llm.unit_ok(cfg, "yoy_pct", 7.5, 0.075) is True        # within 25 points, flagged only if far off
    assert llm.unit_ok(cfg, "yoy_pct", 7.5, 75.0) is False


def test_http_error_stops_without_caching(setup, tmp_path):
    cfg, rows, claims, _ = setup
    prompts = [prompt_for(cfg, rows, claims, pid) for pid in claims["proposition_id"]]

    def http(url, body, headers=None):
        if body is None:
            return 200, {}
        return 400, {"error": "bad request"}                       # not retried

    plan = llm.run_calls(cfg, prompts, "gpt-oss-20b", "ollama", "http://x", "gpt-oss:20b", "t", tmp_path, True, http=http,
                         sleep=lambda s: pytest.fail("a 400 must not be retried"))
    assert plan["called"] == 0 and plan["stopped_on"]["http_status"] == 400
    assert not list((tmp_path / "responses" / "gpt-oss-20b").glob("*.json"))


def test_cache_from_other_settings_is_refused(setup, tmp_path):
    cfg, rows, claims, _ = setup
    prompts = [prompt_for(cfg, rows, claims, pid) for pid in claims["proposition_id"]]
    target = tmp_path / "responses" / "gpt-oss-20b"
    target.mkdir(parents=True)
    (target / "old.json").write_text(json.dumps({"claim_id": "x", "prompt_hash": "0000000000000000"}))
    http, _ = fake_ollama(lambda b: "{}")
    with pytest.raises(SystemExit, match="other settings"):
        llm.run_calls(cfg, prompts, "gpt-oss-20b", "ollama", "http://x", "gpt-oss:20b", "t", tmp_path, True, http=http)


# ---------- held-out run (ADR-0015) ----------

def test_heldout_needs_the_recorded_approval():
    with pytest.raises(SystemExit, match="ADR-0015"):
        llm.require_approval(None)
    llm.require_approval("ADR-0015")


def test_heldout_claims_and_prompt(setup):
    cfg, _, _, path = setup
    rows = llm.read_all_rows(path)
    claims, counts = llm.heldout_claims(rows, "2024-06")
    assert list(claims["proposition_id"]) == ["held#1"] and counts["claims"] == 1
    assert (claims["t0_date"] >= pd.Timestamp("2025-01-01")).all()
    c = next(claims.itertuples())
    p = llm.build_prompt(cfg, c, rows, fin_frame(), dim_frame())
    assert "777777777777" not in p["user"] + p["developer"]           # its own outcome never enters the prompt
    payload = json.loads(p["user"].split("\n", 1)[1].rsplit("\n\nGive", 1)[0])
    assert all(e["result_public_on"] < "2025-02-01" for e in payload["earlier_claims"])  # history strictly before t0
    assert len(payload["earlier_claims"]) >= 1                         # development claims resolved earlier are allowed


def test_score_counts_invalid_answers_as_failures():
    claims = pd.DataFrame({
        "proposition_id": ["a", "b", "c", "d"], "cik": ["1", "1", "2", "2"], "quantity": ["level"] * 4, "op": ["between"] * 4,
        "guided_low": [100.0] * 4, "guided_high": [110.0] * 4, "tolerance": [0.0] * 4, "midpoint": [105.0] * 4,
        "realized": [104.0, 99.0, 108.0, 101.0], "fulfilled": [1, 0, 1, 1]})
    recs = {"a": {"answer": {"predicted_value": 104.0, "p_fulfilled": 0.9}},
            "b": {"answer": {"predicted_value": 98.0, "p_fulfilled": 0.2}},
            "c": {"answer": None, "error": "no JSON object"}}            # d has no response at all
    sc = llm.score_heldout(claims, recs, n_boot=50)
    assert sc["n_claims"] == 4 and sc["n_valid"] == 2
    acc = sc["classification"]["llm_p_fulfilled"]["point"]["accuracy"]
    assert acc == 0.5                                                  # a and b right, c and d counted wrong
    assert sc["classification"]["B1_always_fulfilled"]["point"]["accuracy"] == 0.75
    assert sc["numeric"]["level|llm"]["point"]["n"] == 2               # numeric error on valid answers only


def test_heldout_dry_run_records_frozen_settings(setup, tmp_path, monkeypatch):
    _, _, _, path = setup
    proc = tmp_path / "proc"
    proc.mkdir()
    fin_frame().to_parquet(proc / "fin_periods.parquet")
    dim_frame().to_parquet(proc / "dim_company.parquet")
    monkeypatch.setattr(llm, "http_json", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network call in a dry run")))
    out = tmp_path / "out"
    llm.main(["heldout", "--approval", "ADR-0015", "--resolved", str(path), "--processed-dir", str(proc), "--model", "gpt-oss-120b",
              "--backend", "openai", "--base-url", "https://example.invalid/v1", "--request-model", "openai/gpt-oss-120b-maas",
              "--serving", "test", "--out-dir", str(out)])
    plan = json.loads((out / "plan_gpt-oss-120b.json").read_text())
    assert plan["execute"] is False and plan["to_call"] == 1
    assert plan["frozen"]["prompt_hash"] == llm.prompt_hash(llm.load_config()) and plan["input"]["approval"] == "ADR-0015"
    assert "/" not in plan["input"]["processed_dir"] and "/" not in plan["input"]["resolved"]   # no local absolute paths
    assert set(plan["input"]["processed_sha256"]) == {"fin_periods.parquet", "dim_company.parquet"}
    assert plan["example_request"]["reasoning_effort"] == "medium" and "Current date: 2025-02-01" in plan["example_request"]["messages"][0]["content"]


def test_rate_limit_is_retried_with_backoff(setup, tmp_path):
    cfg, rows, claims, _ = setup
    prompts = [prompt_for(cfg, rows, claims, pid) for pid in claims["proposition_id"]][:1]
    replies = iter([(429, {"error": "throttled"}), (503, {"error": "busy"}),
                    (200, {"choices": [{"message": {"content": '{"predicted_value": 1, "p_fulfilled": 0.5}'}, "finish_reason": "stop"}],
                           "usage": {"prompt_tokens": 10, "completion_tokens": 5}})])
    waits = []
    plan = llm.run_calls(cfg, prompts, "gpt-oss-120b", "openai", "http://x", "m", "t", tmp_path, True,
                         http=lambda *a: next(replies), sleep=waits.append)
    assert plan["called"] == 1 and waits == [15, 30] and "stopped_on" not in plan
    rec = json.loads(next((tmp_path / "responses" / "gpt-oss-120b").glob("*.json")).read_text())
    assert rec["http_attempts"] == 3 and rec["answer"]["p_fulfilled"] == 0.5


def test_persistent_rate_limit_stops_and_reports(setup, tmp_path):
    cfg, rows, claims, _ = setup
    prompts = [prompt_for(cfg, rows, claims, pid) for pid in claims["proposition_id"]]
    waits = []
    plan = llm.run_calls(cfg, prompts, "gpt-oss-120b", "openai", "http://x", "m", "t", tmp_path, True,
                         http=lambda *a: (429, {"error": "throttled"}), sleep=waits.append)
    assert plan["called"] == 0 and plan["stopped_on"]["http_status"] == 429 and plan["stopped_on"]["attempts"] == 6
    assert waits == [15, 30, 60, 120, 240]
