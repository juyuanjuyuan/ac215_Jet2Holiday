"""Offline tests for the knowledge probe (M2-09.7): synthetic BLS/Fed raw files, no GCS, no network, no model."""
import csv
import io
import json
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from src.predict import probe

REPO = Path(__file__).resolve().parents[2]


def bls_bytes(series: dict[str, dict[str, str]]) -> bytes:
    out = []
    for sid, vals in series.items():
        data = [{"year": m[:4], "period": "M" + m[5:], "value": v} for m, v in sorted(vals.items(), reverse=True)]
        data.append({"year": "2024", "period": "M13", "value": "999"})  # annual average row: ignored
        out.append({"seriesID": sid, "data": data})
    return json.dumps({"status": "REQUEST_SUCCEEDED", "Results": {"series": out}}).encode()


def fed_bytes(member: str, series: dict[str, dict[str, str]], bad_day: str | None = None) -> bytes:
    parts = ['<?xml version="1.0"?><message xmlns:kf="urn:x"><kf:DataSet>']
    for name, vals in series.items():
        parts.append(f'<kf:Series SERIES_NAME="{name}">')
        for d, v in sorted(vals.items()):
            parts.append(f'<frb:Obs xmlns:frb="urn:y" TIME_PERIOD="{d}" OBS_VALUE="{v}" OBS_STATUS="A"/>')
        if bad_day:
            parts.append(f'<frb:Obs xmlns:frb="urn:y" TIME_PERIOD="{bad_day}" OBS_VALUE="-9999" OBS_STATUS="ND"/>')
        parts.append("</kf:Series>")
    parts.append("</kf:DataSet></message>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(member, "".join(parts))
    return buf.getvalue()


def monthly(first: str, last: str, f) -> dict[str, str]:
    return {m: f(i) for i, m in enumerate(probe.months(first, last))}


def daily_month_ends(first: str, last: str, f) -> dict[str, str]:
    """Two business days per month (the 10th and the 28th); the 28th is the month end."""
    out = {}
    for i, m in enumerate(probe.months(first, last)):
        out[f"{m}-10"] = f(i, early=True)
        out[f"{m}-28"] = f(i, early=False)
    return out


@pytest.fixture
def raw(tmp_path):
    cpi = monthly("2021-01", "2026-09", lambda i: f"{260 * (1.003 ** i):.3f}")
    cpi.pop("2025-10")  # a month the agency never published: questions that need it are skipped
    core = monthly("2021-01", "2026-09", lambda i: f"{270 * (1.0025 ** i) + (i % 5) * 0.1:.3f}")
    rates = daily_month_ends("2022-01", "2026-09", lambda i, early: f"{5.33 - 0.05 * max(0, i - 30) + (0.01 if early else 0):.2f}")
    ten = daily_month_ends("2022-01", "2026-09", lambda i, early: f"{3.5 + 0.3 * ((i * 7) % 5) / 4:.2f}")
    jpy = daily_month_ends("2022-01", "2026-09", lambda i, early: f"{130 + (i * 13) % 30 + 0.25:.2f}")
    eur = daily_month_ends("2022-01", "2026-09", lambda i, early: f"{1.05 + ((i * 11) % 9) / 100:.4f}")
    files = {
        "bls": bls_bytes({"CUSR0000SA0": cpi, "CUSR0000SA0L1E": core}),
        "h15": fed_bytes("H15_data.xml", {"RIFSPFF_N.D": rates, "RIFLGFCY10_N.B": ten}, bad_day="2024-03-29"),
        "h10": fed_bytes("H10_data.xml", {"RXI_N.B.JA": jpy, "RXI$US_N.B.EU": eur}),
    }
    paths = {}
    for k, v in files.items():
        paths[k] = tmp_path / f"{k}.bin"
        paths[k].write_bytes(v)
    return paths


def build(raw, out):
    probe.main(["build", "--bls", str(raw["bls"]), "--h15", str(raw["h15"]), "--h10", str(raw["h10"]), "--out-dir", str(out)])
    return probe.read_questions(out / "questions.jsonl"), json.loads((out / "manifest.json").read_text())


def test_build_is_deterministic_and_counts(raw, tmp_path):
    q1, m1 = build(raw, tmp_path / "a")
    q2, m2 = build(raw, tmp_path / "b")
    assert (tmp_path / "a" / "questions.jsonl").read_bytes() == (tmp_path / "b" / "questions.jsonl").read_bytes()
    assert m1["questions_sha256"] == m2["questions_sha256"]
    # 36 public months x 6 series, minus the CPI question published in 2025-11 (October 2025 CPI is missing in the fixture)
    assert m1["n_questions"] == 36 * 6 - 1
    assert [s["qid"] for s in m1["skipped"]] == ["probe_v1:CPI_YOY:2025-11"]
    assert sum(m1["answer_positions"].values()) == m1["n_questions"]
    assert min(m1["answer_positions"].values()) > 0


def test_options_contain_truth_at_fixed_steps(raw, tmp_path):
    qs, _ = build(raw, tmp_path)
    for q in qs:
        vals = [Decimal(v) for v in q["option_values"]]
        assert vals == sorted(vals)
        steps = {vals[i + 1] - vals[i] for i in range(3)}
        assert steps == {Decimal(q["step"])}
        assert vals["ABCD".index(q["answer"])] == Decimal(q["value"])
        assert q["options"]["E"] == "I don't know"


def test_month_end_uses_last_published_value(raw, tmp_path):
    qs, _ = build(raw, tmp_path)
    q = next(q for q in qs if q["qid"] == "probe_v1:DFF:2024-03")
    assert q["observation"] == "2024-03-28"  # the 2024-03-29 observation is not status A
    assert "March 28, 2024" in q["question"]


def test_yoy_matches_hand_computation(raw, tmp_path):
    qs, _ = build(raw, tmp_path)
    q = next(q for q in qs if q["qid"] == "probe_v1:CPI_YOY:2024-07")
    assert q["observation"] == "2024-06" and "June 2024" in q["question"]
    i = probe.month_diff("2024-06", "2021-01")
    expected = (Decimal(f"{260 * 1.003 ** i:.3f}") / Decimal(f"{260 * 1.003 ** (i - 12):.3f}") - 1) * 100
    assert Decimal(q["value"]) == expected.quantize(Decimal("0.1"))


def test_no_universe_company_in_questions(raw, tmp_path):
    qs, _ = build(raw, tmp_path)
    text = " ".join(q["question"] + " " + " ".join(q["options"].values()) for q in qs)
    with open(REPO / "data" / "universe" / "universe.csv") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        name = r["sec_name"].split(",")[0].replace(" Inc.", "").replace(" Inc", "").replace(" Corp", "").strip()
        assert name.lower() not in text.lower(), name
        assert f" {r['ticker_2015']} " not in f" {text} "


def test_no_knowledge_check_flags_a_flat_series(raw, tmp_path):
    cfg = probe.load_config()
    data = {"bls": probe.parse_bls(raw["bls"].read_bytes()), "h15": probe.parse_fed(raw["h15"].read_bytes(), "H15_data.xml"),
            "h10": probe.parse_fed(raw["h10"].read_bytes(), "H10_data.xml")}
    qs, _ = probe.build_questions(cfg, data)
    check = probe.no_knowledge_check(cfg, data, qs)
    # The synthetic fed funds rate is flat until 2024-07, then falls: persistence from 2023-12 is right only while flat.
    by = check["2023-12"]["persistence_by_series"]["DFF"]
    assert 0 < by["accuracy"] < 1
    assert set(check) == set(cfg["check_cutoffs"])
    assert set(check["2024-06"]["drift_by_series"]) == set(cfg["series"])
    assert sum(v["n"] for v in check["2024-06"]["drift_by_series"].values()) == check["2024-06"]["drift"]["n"]


def test_statistics():
    assert probe.binom_sf(0, 10, 0.25) == pytest.approx(1.0)
    lo, hi = probe.clopper_pearson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.30850, abs=1e-4)
    lo, hi = probe.clopper_pearson(5, 10)
    assert lo == pytest.approx(0.18709, abs=1e-4) and hi == pytest.approx(0.81291, abs=1e-4)


@pytest.mark.parametrize("text,letter", [("B", "B"), (" c ", None), ("(D)", "D"), ("E.", "E"), ("A) 4.33%", None), ("", None),
                                         (None, None)])
def test_parse_letter(text, letter):
    assert probe.parse_letter(text) == letter


def fake_answers(qs, cutoff, pre_right, post_right, invalid_every=0):
    out = {}
    for i, q in enumerate(qs):
        right = pre_right(i) if q["public_month"] <= cutoff else post_right(i)
        wrong = "ABCD"[("ABCD".index(q["answer"]) + 1) % 4]
        content = q["answer"] if right else wrong
        if invalid_every and i % invalid_every == 0:
            content = "The answer is probably B"
        out[q["qid"]] = {"qid": q["qid"], "ok": True, "content": content}
    return out


def test_score_verdicts(raw, tmp_path):
    cfg = probe.load_config()
    qs, _ = build(raw, tmp_path)
    # knows everything before the cutoff, guesses after it at 25 % or less: pass
    res = probe.score(cfg, qs, fake_answers(qs, "2024-06", lambda i: True, lambda i: i % 5 == 0), "gpt-oss-120b")
    assert res["verdict"] == "pass" and res["after_cutoff"]["accuracy"] <= 0.25
    # knows everything after the cutoff too: fail
    res = probe.score(cfg, qs, fake_answers(qs, "2024-06", lambda i: True, lambda i: True), "gpt-oss-120b")
    assert res["verdict"] == "fail"
    # knows nothing anywhere: the probe cannot tell
    res = probe.score(cfg, qs, fake_answers(qs, "2024-06", lambda i: i % 5 == 0, lambda i: i % 5 == 0), "gpt-oss-120b")
    assert res["verdict"] == "not_informative"
    # invalid answers count as not correct and are counted
    res = probe.score(cfg, qs, fake_answers(qs, "2024-06", lambda i: True, lambda i: False, invalid_every=7), "gpt-oss-120b")
    assert res["status_counts"]["invalid"] == len(range(0, len(qs), 7))
    # the control model is scored against its own cutoff
    res = probe.score(cfg, qs, fake_answers(qs, "2023-12", lambda i: True, lambda i: False), "llama-3.3-70b")
    assert res["before_cutoff"]["n"] == 6 * 6 and res["verdict"] == "pass"


def test_score_refuses_missing_responses(raw, tmp_path):
    cfg = probe.load_config()
    qs, _ = build(raw, tmp_path)
    with pytest.raises(ValueError, match="no cached response"):
        probe.score(cfg, qs, {}, "gpt-oss-20b")


def test_run_dry_run_makes_no_call(raw, tmp_path):
    cfg = probe.load_config()
    qs, _ = build(raw, tmp_path)

    def boom(*a, **k):
        raise AssertionError("network call in a dry run")

    plan = probe.run_model(cfg, qs, "gpt-oss-20b", tmp_path, "http://localhost:1/v1", "openai/gpt-oss-20b", "test", False,
                           post=boom)
    assert plan["to_call"] == len(qs) and plan["execute"] is False
    assert plan["example_request"]["reasoning_effort"] == "medium" and plan["example_request"]["temperature"] == 0
    assert not (tmp_path / "responses").exists()


def test_run_caches_and_resumes(raw, tmp_path):
    cfg = probe.load_config()
    qs, _ = build(raw, tmp_path / "q")
    calls = []

    def fake_post(url, body, headers):
        calls.append(body)
        assert "Authorization" not in headers
        q = next(q for q in qs if q["question"] in body["messages"][1]["content"])
        return 200, {"choices": [{"message": {"content": q["answer"], "reasoning_content": "..."}, "finish_reason": "stop"}],
                     "usage": {"total_tokens": 10}}

    out = tmp_path / "o"
    p1 = probe.run_model(cfg, qs, "gpt-oss-20b", out, "http://x/v1", "m", "fake", True, limit=5, post=fake_post)
    p2 = probe.run_model(cfg, qs, "gpt-oss-20b", out, "http://x/v1", "m", "fake", True, post=fake_post)
    assert p1["called"] == 5 and p2["called"] == len(qs) - 5 and len(calls) == len(qs)
    rec = json.loads(next((out / "responses" / "gpt-oss-20b").glob("*.json")).read_text())
    assert rec["serving"] == "fake" and rec["prompt_hash"] == probe.prompt_hash(cfg) and "Authorization" not in json.dumps(rec)
    res = probe.score(cfg, qs, probe.load_answers(out / "responses" / "gpt-oss-20b"), "gpt-oss-20b")
    assert res["verdict"] == "fail"  # a model that knows every answer fails the after-cutoff test


def test_run_stops_on_http_error_without_caching(raw, tmp_path):
    cfg = probe.load_config()
    qs, _ = build(raw, tmp_path / "q")
    plan = probe.run_model(cfg, qs, "gpt-oss-20b", tmp_path / "o", "http://x/v1", "m", "fake", True,
                           post=lambda *a: (429, {"error": "rate limited"}))
    assert plan["called"] == 0
    assert not list((tmp_path / "o" / "responses" / "gpt-oss-20b").glob("*.json"))
