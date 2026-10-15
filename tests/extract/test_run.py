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

    def make(answers, cfg_sha="c" * 64):
        fake = Fake(answers)
        ctx = R.make_ctx(cfg, cfg_sha, tmp_path, runner=fake, meta=META, doc_loader=lambda a: {"text": TEXT, "sentences": SPANS}, system="SYSTEM")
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
    recs, rej = R.ground(R.Ctx(**{**ctx.__dict__, "meta": META["0000000001-19-000001"]}), [p], doc, 0, len(doc["text"]), "u", R.Counter(), set())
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
    with pytest.raises(SystemExit):  # no upload without the bucket owner's approval
        R.cmd_upload(cfg, 1)


def test_chunks_overlap_and_cover():
    text = "\n".join("line %d %s" % (i, "x" * (i % 50)) for i in range(3000))
    w = R.chunks(text, 5000, 400)
    assert w[0][0] == 0 and w[-1][1] == len(text) and all(b - a <= 5000 for a, b in w)
    assert all(w[i + 1][0] < w[i][1] and w[i + 1][0] > w[i][0] for i in range(len(w) - 1))


def test_config_pins_model_and_schema_is_valid_json_schema():
    cfg, _ = R.load_config()
    assert cfg["model"]["id"] == "claude-sonnet-5-5" and cfg["upload"]["approved_by"] is None
    from jsonschema import Draft202012Validator
    Draft202012Validator.check_schema(R.OUTPUT_SCHEMA)


def test_shard_file_is_a_partition():
    s = json.loads((R.ROOT / "data/extraction/shards_v1.json").read_text())
    accs = [a for v in s["shards"].values() for a in v]
    assert len(accs) == len(set(accs)) == s["filings"] and len(s["shards"]) == s["n"] == 5
