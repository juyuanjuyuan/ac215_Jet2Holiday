"""M5-04.9: the decisions of the weekly refresh (scripts/weekly_refresh.py), offline."""
import csv
import datetime as dt
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import weekly_refresh as wr  # noqa: E402

BASELINE = yaml.safe_load((ROOT / "deploy" / "refresh" / "baseline.yaml").read_text())
DAY = dt.date(2026, 12, 1)


def test_plan_never_reuses_an_id():
    ids = wr.plan(DAY, set())
    assert ids == {"refresh": "refresh_20261201_r1", "audit": "audit_20261201_r1", "processed": "proc_20261201_r1",
                   "labels": "labels_20261201_r1", "serving": "serving_20261201_r1", "extraction": "ext_doc_v1_vx20261201_r1"}
    again = wr.plan(DAY, set(ids.values()))
    assert all(v.endswith("_r2") for v in again.values()) and not set(again.values()) & set(ids.values())


@pytest.mark.parametrize("n, key, comp, action", [
    (0, True, True, "skip"),          # nothing new
    (40, False, True, "skip"),        # no Claude Code token: go on with the earlier extractions
    (40, True, False, "skip"),        # A2 comparison not passed
    (200, True, True, "stop"),        # 200 x 0.2314 = 46.28 > 30: a person decides
    (100, True, True, "extract"),     # 23.14 <= 30
])
def test_extraction_decision(n, key, comp, action):
    d = wr.extraction(n, BASELINE["usd_per_filing"], BASELINE["extraction_cap_usd"], key, comp)
    assert d["action"] == action and d["estimate_usd"] == round(n * 0.2314, 2)


def test_withdrawals_match_by_accession_and_sent_id():
    answers = [{"accession": "a1", "sent_id": "s1", "candidate_id": "w00001"},
               {"accession": "a2", "sent_id": "s2", "candidate_id": "w00002"}]
    scan = [{"candidate_id": "w00007", "accession": "a2", "sent_id": "s2", "text": "old, renumbered"},
            {"candidate_id": "w00008", "accession": "a3", "sent_id": "s3", "text": "new"},
            {"candidate_id": "w00009", "accession": "a1", "sent_id": "s9", "text": "same filing, new sentence"}]
    new = wr.withdrawals(scan, answers, "inc20261201")
    assert [(r["accession"], r["sent_id"], r["candidate_id"]) for r in new] == [
        ("a3", "s3", "inc20261201_w00003"), ("a1", "s9", "inc20261201_w00004")]
    assert scan[1]["candidate_id"] == "w00008"            # the input rows are not changed


def test_label_args_cover_every_extraction_run():
    dirs = {r: f"/x/{r}" for r in BASELINE["extraction_runs"]} | {"ext_doc_v1_vx20261201_r1": "/x/new/"}
    args = wr.label_args(BASELINE, "/p", "labels_20261201_r1", dirs, "/w/answers.jsonl", "/out")
    assert args[:4] == ["build", "--schema", "label_store_v5", "--capex-rule"]
    ext = [args[i + 1] for i, x in enumerate(args) if x == "--extraction"]
    assert ext[-1] == "ext_doc_v1_vx20261201_r1=/x/new/*.records.jsonl" and len(ext) == len(BASELINE["extraction_runs"]) + 1
    assert args.count("--company-release") == 5 and args.count("--non-numeric") == 3
    with pytest.raises(SystemExit):                       # an earlier run without local records stops the build
        wr.label_args(BASELINE, "/p", "l", {"ext_doc_v1": "/x"}, "/w", "/out")


def test_gate():
    ok = {"heldout_lines_before": 4, "heldout_lines_after": 4, "sha256_ok": True, "smoke_failed": 0, "smoke_total": 11,
          "rows": {"predictions_families.parquet": 1200}}
    prev = {"predictions_families.parquet": 1250}
    assert wr.gate(ok, prev) == {"release": True, "failures": []}
    for bad in ({"heldout_lines_after": 5}, {"sha256_ok": False}, {"smoke_failed": 1}, {"smoke_total": 0},
                {"rows": {"predictions_families.parquet": 500}}, {"rows": {"predictions_families.parquet": 0}}):
        assert wr.gate(ok | bad, prev)["release"] is False


def test_next_state_keeps_the_serving_run_when_not_released():
    ids = wr.plan(DAY, set())
    out = {"ingest_started": "2026-12-01", "audit_run": ids["audit"], "processed_run": ids["processed"], "label_run": ids["labels"],
           "extraction_run": ids["extraction"], "shard_file": "runs/refresh/x/shards.json", "released": False}
    st = wr.next_state(BASELINE, ids, out)
    assert st["processed_run"] == "proc_20261201_r1" and st["extraction_runs"][-1] == ids["extraction"]
    assert st["serving_run"] == BASELINE["serving_run"] and st["ingest_since"] == "2026-12-01"
    assert BASELINE["extraction_runs"][-1] == "ext_doc_v1_inc20261123"   # the input state is not changed


def test_cli_extraction_and_gate_exit_codes(tmp_path):
    shard = tmp_path / "shard_1.csv"
    with open(shard, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["accession"])
        w.writerows([[f"a{i}"] for i in range(10)])
    st = tmp_path / "state.yaml"
    st.write_text(yaml.safe_dump(BASELINE))
    assert wr.main(["extraction", "--shard-csv", str(shard), "--state", str(st), "--token-present", "no", "--comparison-passed", "no"]) == 0
    checks, prev = tmp_path / "c.json", tmp_path / "p.json"
    checks.write_text(json.dumps({"heldout_lines_before": 0, "heldout_lines_after": 1, "sha256_ok": True, "smoke_failed": 0,
                                  "smoke_total": 11, "rows": {}}))
    prev.write_text("{}")
    assert wr.main(["gate", "--checks", str(checks), "--previous-rows", str(prev)]) == 3


def test_model_a0_serves_the_newest_pointer_else_the_state():
    """M5-03.6 (ADR-0047 item 6): the weekly run serves the run the newest promotion pointer names."""
    assert wr.model_a0(BASELINE, [], None) == {"a0": BASELINE["models"]["a0"], "source": "state", "pointer": None}
    names = ["gs://claimledger/models/_pointers/predictor/20261127T224504Z_m503_ci_20261127_1.json",
             "gs://claimledger/models/_pointers/predictor/20261201T190223Z_m503_ci_20261201_2.json", ""]
    r = wr.model_a0(BASELINE, names, {"run_id": "m503_ci_20261201_2", "model_version": "m3-04-v0:m503_ci_20261201_2"})
    assert r["a0"] == "m503_ci_20261201_2" and r["source"] == "pointer" and r["pointer"].startswith("20261201T190223Z")
    with pytest.raises(SystemExit, match="does not end with"):        # a pointer whose content and name disagree stops the run
        wr.model_a0(BASELINE, names, {"run_id": "m503_ci_20261127_1"})
    with pytest.raises(SystemExit, match="not read"):
        wr.model_a0(BASELINE, names, None)


def test_frozen_extraction_configs_are_unchanged():
    """M5-03.3: a frozen extraction configuration's model, prompts, examples and schema match frozen.lock.json."""
    import check_extract_frozen as cf
    lock = json.loads((ROOT / "src" / "extract" / "config" / "frozen.lock.json").read_text())
    assert cf.check(lock) == []
    assert set(lock) == {p.name for p in cf.frozen_configs()}


def test_frozen_extraction_check_catches_an_edit(tmp_path):
    import shutil
    import check_extract_frozen as cf
    for d in ("src/extract/config", "src/extract/prompts", "src/extract/schema", "data/annotation"):
        (tmp_path / d).mkdir(parents=True)
    cfg = ROOT / "src/extract/config/extraction_inc20261123.yaml"
    shutil.copy(cfg, tmp_path / "src/extract/config" / cfg.name)
    for f in ("src/extract/prompts/extract_task_v1.md", "src/extract/prompts/rules_v1.md", "src/extract/prompts/examples_header_v1.md",
              "src/extract/prompts/verify_task_v1.md", "src/extract/schema/proposition.schema.json", "data/annotation/examples_v1.jsonl"):
        shutil.copy(ROOT / f, tmp_path / f)
    lock = {cfg.name: cf.fingerprint(tmp_path / "src/extract/config" / cfg.name, tmp_path)}
    assert cf.check(lock, tmp_path / "src/extract/config", tmp_path) == []
    (tmp_path / "src/extract/prompts/rules_v1.md").write_text("edited")
    assert any("rules_v1.md changed" in p for p in cf.check(lock, tmp_path / "src/extract/config", tmp_path))
