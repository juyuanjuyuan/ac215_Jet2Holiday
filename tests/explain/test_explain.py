"""M4-10.9: offline tests of the explain stage: schema, point-in-time retrieval, validators, strategies with a fake LLM, the
Explanation object, occlusion drivers, the bake-off sample, the cascade and the selection rule."""
import json

import jsonschema
import numpy as np
import pandas as pd
import pytest

from src.explain import drivers, generate, index, run, schema, template, validate

from .conftest import REPO, sentences

GOOD = ("The probability is 81%, the base rate of revenue claims (n = 3562). ACME met 7 of 10 scored revenue claims for this "
        "horizon (70%); other companies met 300 of 400 (75%). Revenue grew 9% in the third quarter [P1].")


# ---- schema ---------------------------------------------------------------------------------------------------------------------
def test_committed_schema_is_the_contract():
    assert schema.load() == schema.from_openapi()


def test_template_explanation_is_schema_valid_and_copies_numbers(facts, cfg):
    res = {"kind": "template", "text": template.text(facts), "llm": None}
    e = generate.explanation(facts, res, cfg, {"prompt": "p"})
    jsonschema.validate(e, schema.load())
    assert e["probability"] == {k: facts["probability"][k] for k in ("p_fulfilled", "interval", "source", "as_of")}
    assert e["threshold"] == facts["threshold"] and e["track_record"]["company"] == facts["track_record"]["company"]
    assert e["drivers"] == [] and e["versions"]["llm"] is None


# ---- retrieval: point in time ------------------------------------------------------------------------------------------------
def _corpus():
    return sentences([
        {"sent_id": "old", "cik": "1", "accession": "A1", "t0_date": "2022-10-01", "text": "revenue guidance raised for fiscal 2023"},
        {"sent_id": "own", "cik": "1", "accession": "A2", "t0_date": "2023-02-01", "text": "revenue outlook for fiscal 2023 confirmed"},
        {"sent_id": "claim", "cik": "1", "accession": "A2", "t0_date": "2023-02-01", "text": "we expect revenue for fiscal 2023"},
        {"sent_id": "sameday", "cik": "1", "accession": "A3", "t0_date": "2023-02-01", "text": "revenue fiscal 2023 other filing"},
        {"sent_id": "later", "cik": "1", "accession": "A4", "t0_date": "2023-05-01", "text": "revenue for fiscal 2023 was below guidance"},
        {"sent_id": "other", "cik": "2", "accession": "B1", "t0_date": "2022-01-01", "text": "revenue fiscal 2023 guidance"},
    ])


def test_retrieval_never_returns_later_same_day_other_company_or_the_claim():
    c = index.build(_corpus())["1"]
    got = {p["sent_id"] for p in index.retrieve(c, "revenue fiscal 2023 guidance", "2023-02-01", "A2", "claim", k=10, max_jaccard=1.0)}
    assert got == {"old", "own"}


def test_later_documents_do_not_change_the_ranking():
    S = _corpus()
    a = index.retrieve(index.build(S)["1"], "revenue guidance", "2023-02-01", "A2", "claim", k=10, max_jaccard=1.0)
    more = sentences([{"sent_id": f"x{i}", "cik": "1", "accession": "A9", "t0_date": "2024-01-01", "text": "guidance guidance"}
                      for i in range(20)])
    b = index.retrieve(index.build(pd.concat([S, more]))["1"], "revenue guidance", "2023-02-01", "A2", "claim", k=10, max_jaccard=1.0)
    assert a == b


def test_boilerplate_is_not_eligible():
    S = sentences([{"sent_id": "h", "cik": "1", "accession": "A", "t0_date": "2022-01-01", "text": "x y", "is_heading": True},
                   {"sent_id": "s", "cik": "1", "accession": "A", "t0_date": "2022-01-01", "text": "x y", "is_safe_harbor": True},
                   {"sent_id": "b", "cik": "1", "accession": "A", "t0_date": "2022-01-01", "text": "x y", "boilerplate_score": 0.9},
                   {"sent_id": "k", "cik": "1", "accession": "A", "t0_date": "2022-01-01", "text": "x y"}])
    assert index.eligible(S, {}).sent_id.tolist() == ["k"]


def test_no_licensed_or_label_input_in_the_stage():
    for p in (REPO / "src/explain").glob("*.py"):
        src = p.read_text()
        assert "raw/crsp" not in src and "crsp_dir" not in src, p.name


# ---- validators ---------------------------------------------------------------------------------------------------------------
def test_good_text_passes(facts):
    assert validate.check(GOOD, generate.numbers_view(facts), facts["passages"]) == []


def test_template_text_passes(facts, dyn_facts):
    for f in (facts, dyn_facts):
        assert validate.check(template.text(f), generate.numbers_view(f), f["passages"]) == []


@pytest.mark.parametrize("text,kind", [
    ("The probability is 91%.", "numbers"),
    ("Revenue grew 9% [P3].", "citations"),
    ("By 2024 the company had grown.", "after_as_of"),
    ("The company later reported revenue of $1.3 billion.", "after_as_of"),
    ("Investors should buy the stock.", "advice"),
    ("Management misled investors.", "bad_faith"),
    ("", "length"),
])
def test_validator_failures(facts, text, kind):
    fails = validate.check(text, generate.numbers_view(facts), facts["passages"])
    assert any(f.startswith(kind) for f in fails), fails


def test_scaled_guidance_and_notice_are_allowed(facts):
    t = "Guidance of $1.2 billion to $1.3 billion; this is not investment advice."
    assert validate.check(t, generate.numbers_view(facts), facts["passages"]) == []


def test_target_year_after_as_of_is_allowed_when_named(dyn_facts):
    dyn_facts["target_period"] = "FY2026"
    assert validate.check("Guidance for fiscal 2026.", generate.numbers_view(dyn_facts), []) == []


# ---- strategies -------------------------------------------------------------------------------------------------------------
def test_single_regenerates_once_then_template(facts, cfg, fake):
    llm = fake(["The probability is 99%.", "The probability is 98%."])
    r = generate.run_strategy("single:claude-sonnet-5-5", facts, llm, cfg)
    assert [m for m, *_ in llm.calls] == ["claude-sonnet-5-5"] * 2 and "failed these checks" in llm.calls[1][2]
    assert r["kind"] == "template" and r["text"] == template.text(facts) and not r["first_pass"]


def test_cascade_uses_the_second_model_on_a_failure(facts, cfg, fake):
    llm = fake(["The probability is 99%.", GOOD])
    r = generate.run_strategy("cascade:claude-sonnet-5-5,claude-opus-5-5", facts, llm, cfg)
    assert [m for m, *_ in llm.calls] == ["claude-sonnet-5-5", "claude-opus-5-5"]
    assert r["kind"] == "llm" and r["llm"] == "claude-opus-5-5" and r["tokens"] == 200


def test_cascade_stops_at_the_first_model_when_it_passes(facts, cfg, fake):
    llm = fake([GOOD])
    r = generate.run_strategy("cascade:claude-sonnet-5-5,claude-opus-5-5", facts, llm, cfg)
    assert len(llm.calls) == 1 and r["llm"] == "claude-sonnet-5-5" and r["first_pass"]


def test_edit_sends_the_draft_and_the_failures_to_the_editor(facts, cfg, fake):
    llm = fake(["The probability is 99%.", GOOD])
    r = generate.run_strategy("edit:claude-sonnet-5-5,claude-opus-5-5", facts, llm, cfg)
    assert llm.calls[1][0] == "claude-opus-5-5" and "Draft:" in llm.calls[1][2] and "numbers" in llm.calls[1][2]
    assert r["kind"] == "llm" and r["llm"] == "claude-opus-5-5"


def test_model_input_holds_no_verdict(facts):
    facts["verdict"] = "fulfilled"
    s = json.dumps(generate.llm_input(facts))
    assert "fulfilled" not in s and "verdict" not in s


def test_explanation_citations_and_markers(facts, cfg):
    res = {"kind": "llm", "text": "Backlog was high [P2]; revenue grew 9% [P1] [P2].", "llm": "claude-sonnet-5-5"}
    e = generate.explanation(facts, res, cfg, {"prompt": "p"})
    jsonschema.validate(e, schema.load())
    assert [c["sent_id"] for c in e["citations"]] == ["s_claim", "p2", "p1"]
    assert e["text"] == "Backlog was high [2]; revenue grew 9% [3] [2]."
    assert e["versions"]["llm"] == "claude-sonnet-5-5"


def test_dynamic_explanation_lists_only_listed_drivers(dyn_facts, cfg):
    e = generate.explanation(dyn_facts, {"kind": "template", "text": template.text(dyn_facts), "llm": None}, cfg, {})
    assert e["drivers"] == [{"feature": "reported_so_far", "label": DRV_LABEL, "sign": "raises"}]
    assert any("occlusion" in c for c in e["caveats"])


DRV_LABEL = "what the company had already reported for the period"


# ---- drivers ------------------------------------------------------------------------------------------------------------------
def test_occlusion_signs_and_typical_values():
    ctx = pd.DataFrame({"context_year": [2025] * 4, "point": ["90"] * 4, "target_is_fy": [True] * 4,
                        "o_gap": [0.0, 0.0, 0.0, 0.0], "days_since_t0": [10, 20, 30, 40], "quantity": ["level", "level", "yoy", "level"]})
    cols = ["o_gap", "days_since_t0", "quantity"]
    fill = drivers.typical(ctx, cols, ["quantity"])
    assert fill.loc[0, "days_since_t0"] == 25 and fill.loc[0, "quantity"] == "level"
    S = pd.DataFrame({"year": [2025, 2025], "point": ["90", "90"], "target_is_fy": [True, True], "o_gap": [0.5, -0.5],
                      "days_since_t0": [25, 25], "quantity": ["level", "level"]})

    def predict(X):
        return 0.5 + 0.4 * X.o_gap.to_numpy(dtype=float)

    R = drivers.occlude(S, predict, fill, cols, min_effect=0.02)
    g = R[R.group == "reported_so_far"].sort_values("row")
    assert g.sign.tolist() == ["raises", "lowers"] and np.allclose(g.effect, [0.2, -0.2]) and g.listed.all()
    t = R[R.group == "time"]
    assert (t.effect.abs() < 1e-12).all() and not t.listed.any()


def test_every_model_feature_has_a_group():
    from src.explain.drivers import group_of
    names = ["days_since_t0", "g_n_reaffirm", "o_gap", "pq_n_s1", "xg_impl_rel", "quantity", "conditionality"]
    assert all(group_of(c) for c in names)


# ---- bake-off --------------------------------------------------------------------------------------------------------------------
def _row(cid, source, fam="revenue", split="development"):
    return {"claim_id": cid, "probability": {"source": source}, "metric_family": fam, "split": split}


def test_sample_is_stratified_and_development_or_dynamic(cfg):
    rows = ([_row(f"d{i}", "dynamic", split="live") for i in range(20)]
            + [_row(f"r{i}", "base_rate") for i in range(30)] + [_row(f"g{i}", "base_rate", "gross_margin") for i in range(30)]
            + [_row(f"l{i}", "base_rate", split="live") for i in range(30)])
    s = run.sample(rows, cfg)
    assert len(s) == 30 and sum(r["probability"]["source"] == "dynamic" for r in s) == 10
    base = [r for r in s if r["probability"]["source"] == "base_rate"]
    assert all(r["split"] == "development" for r in base) and {r["metric_family"] for r in base} == {"revenue", "gross_margin"}
    assert [r["claim_id"] for r in run.sample(rows, cfg)] == [r["claim_id"] for r in s]


def test_derived_cascade():
    a = lambda m, ok: {"model": m, "text": "t", "fails": [] if ok else ["numbers"], "seconds": 2.0, "tokens": 10}  # noqa: E731
    att = [{"claim_id": "c1", "source": "base_rate", "strategy": "single:claude-sonnet-5-5", "attempts": [a("s", False)], "kind": "template",
            "text": "x"},
           {"claim_id": "c1", "source": "base_rate", "strategy": "single:claude-opus-5-5", "attempts": [a("o", True)], "kind": "llm", "text": "t"},
           {"claim_id": "c2", "source": "base_rate", "strategy": "single:claude-sonnet-5-5", "attempts": [a("s", True)], "kind": "llm", "text": "t"},
           {"claim_id": "c2", "source": "base_rate", "strategy": "single:claude-opus-5-5", "attempts": [a("o", True)], "kind": "llm", "text": "t"}]
    d = {r["claim_id"]: r for r in run.derived(att)}
    assert d["c1"]["llm"] == "o" and d["c1"]["seconds"] == 4.0 and not d["c1"]["first_pass"]
    assert d["c2"]["llm"] == "s" and d["c2"]["seconds"] == 2.0 and d["c2"]["tokens"] == 10


def test_report_rule(tmp_path, cfg, facts, monkeypatch):
    rows = [{**facts, "claim_id": f"c{i}"} for i in range(2)]
    (tmp_path / "inputs.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    bo = tmp_path / "bakeoff"
    bo.mkdir()
    att, judged = [], []
    for s, secs, score in (("single:claude-sonnet-5-5", 5, 4.5), ("single:claude-opus-5-5", 12, 4.7),
                           ("edit:claude-sonnet-5-5,claude-opus-5-5", 17, 4.8)):
        for r in rows:
            text = GOOD + (" " * len(s))   # a distinct text per strategy
            att.append({"claim_id": r["claim_id"], "source": "base_rate", "strategy": s, "first_pass": True, "kind": "llm",
                        "text": text, "llm": "m", "seconds": secs, "tokens": 100, "attempts": [{"text": text, "model": "m", "fails": [], "seconds": secs, "tokens": 100}]})
            judged.append({"claim_id": r["claim_id"], "text_sha256": generate.sha(text),
                           "scores": {"faithfulness": score, "support": score, "clarity": score, "wording": score}})
    (bo / "attempts.jsonl").write_text("\n".join(json.dumps(x) for x in att))
    (bo / "judged.jsonl").write_text("\n".join(json.dumps(x) for x in judged))
    a = type("A", (), {"run_dir": str(tmp_path)})()
    _, prov = run.load_config(run.DEFAULT_CONFIG)
    assert run.report(a, cfg, prov) == 0
    rep = json.loads((bo / "report.json").read_text())
    # Sonnet alone and the cascade (Sonnet passed every time, so it never called Opus) are within 0.3 of the best and the fastest
    assert rep["picked"] in ("single:claude-sonnet-5-5", "cascade:claude-sonnet-5-5,claude-opus-5-5")
    assert rep["ships"] == rep["picked"]          # the template text is not judged here
    # the template arm is reported, never picked; judged more faithful than every LLM strategy, it ships instead
    tpl = template.text(rows[0])
    judged += [{"claim_id": r["claim_id"], "text_sha256": generate.sha(template.text(r)),
                "scores": {"faithfulness": 5, "support": 1, "clarity": 1, "wording": 1}} for r in rows]
    (bo / "judged.jsonl").write_text("\n".join(json.dumps(x) for x in judged))
    assert run.report(a, cfg, prov) == 0
    rep = json.loads((bo / "report.json").read_text())
    assert tpl and "template" in {t["strategy"] for t in rep["table"]} and rep["picked"] != "template"
    assert rep["ships"] == "template" and set(rep["by_source"]) == {"base_rate"}


def test_a_count_is_not_a_year(facts):
    facts["track_record"]["peer"] = {**facts["track_record"]["peer"], "n": 2083, "k": 1830}
    t = "Other companies met 1830 of 2083."
    assert validate.check(t, generate.numbers_view(facts), []) == []


# ---- seed (M5-01.8): carry the earlier explanations that still hold ----------------------------------------------------------
def _line(f, cfg, text=GOOD, kind="llm"):
    e = generate.explanation(f, {"kind": kind, "text": text, "llm": "claude-sonnet-5-5"}, cfg, {"prompt": "p"})
    return {"claim_id": f["claim_id"], "as_of": f["probability"]["as_of"], "first_pass": True, "explanation": e}


def test_seed_keeps_what_holds_and_leaves_the_rest_to_batch(tmp_path, facts, dyn_facts, cfg):
    dyn_facts["claim_id"] = "dyn#1"
    gone = {**facts, "claim_id": "gone#1"}
    moved = {**facts, "claim_id": "moved#1"}
    new_in = [facts, moved, dyn_facts]
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "inputs.jsonl").write_text("\n".join(json.dumps(r) for r in new_in))
    old_dyn = json.loads(json.dumps(dyn_facts))
    old_dyn["probability"]["as_of"] = "2025-11-17"                          # the weekly run moved as_of
    old_moved = json.loads(json.dumps(moved))
    old_moved["probability"]["p_fulfilled"] = 0.8124                        # a probability moved in the 4th decimal
    old = [_line(facts, cfg), _line(old_moved, cfg), _line(old_dyn, cfg), _line(gone, cfg)]
    src = tmp_path / "old.jsonl"
    src.write_text("\n".join(json.dumps(r) for r in old))
    assert run.main(["seed", "--run-dir", str(tmp_path / "run"), "--seed-from", str(src)]) == 0
    kept = run.read_jsonl(tmp_path / "run" / "explanations.jsonl")
    assert [r["claim_id"] for r in kept] == ["abc#1"]
    info = json.loads((tmp_path / "run" / "seed.json").read_text())
    assert info["dropped"] == {"claim_not_in_inputs": 1, "probability_changed": 2}
    assert info["left_for_batch_by_source"] == {"base_rate": 1, "dynamic": 1}
    assert run.main(["check", "--run-dir", str(tmp_path / "run")]) == 0      # what seed keeps passes check
    with pytest.raises(SystemExit, match="already has lines"):               # never seeds over a run's own output
        run.main(["seed", "--run-dir", str(tmp_path / "run"), "--seed-from", str(src)])


def test_seed_drops_a_text_whose_numbers_the_new_inputs_no_longer_hold(tmp_path, facts, cfg):
    (tmp_path / "run").mkdir()
    new = json.loads(json.dumps(facts))
    new["track_record"]["peer"] = {**new["track_record"]["peer"], "n": 401, "k": 301}   # a newer label run scored one more
    tpl = {**facts, "claim_id": "tpl#1"}
    (tmp_path / "run" / "inputs.jsonl").write_text(json.dumps(new) + "\n" + json.dumps(tpl))
    (tmp_path / "old.jsonl").write_text(json.dumps(_line(facts, cfg)) + "\n" +
                                        json.dumps(_line(tpl, cfg, text=template.text(tpl), kind="template")))
    run.main(["seed", "--run-dir", str(tmp_path / "run"), "--seed-from", str(tmp_path / "old.jsonl")])
    info = json.loads((tmp_path / "run" / "seed.json").read_text())
    assert info["kept"] == 0 and info["dropped"] == {"fails_a_validator_on_new_inputs": 1, "not_llm": 1}


def test_a_signed_out_cli_stops_the_batch_instead_of_shipping_templates(monkeypatch):
    out = json.dumps({"type": "result", "subtype": "success", "is_error": True, "api_error_status": None,
                      "result": "Failed to authenticate: this login reached its time limit and cannot be renewed. "
                                "Run `claude auth login` to sign in"})
    monkeypatch.setattr(generate.subprocess, "run",
                        lambda *a, **k: generate.subprocess.CompletedProcess(a, 1, stdout=out, stderr=""))
    call = generate.cli_runner({"models": {"m": {"effort": "low"}}, "runner": {"flags": [], "timeout_s": 5}})
    with pytest.raises(generate.NotSignedIn):
        call("m", "system", "user", {})
    assert issubclass(generate.NotSignedIn, generate.UsageLimit)          # the batch's exit-2 path: nothing written for the claim
