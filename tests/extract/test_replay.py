"""Offline tests of the sample replay (src/extract/replay.py, M2-01.3). Uses the committed sample only; no network."""
import hashlib
import json
from pathlib import Path

from src.extract import replay

REPO = Path(__file__).resolve().parents[2]
RECORDS = REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"
MANIFEST = REPO / "data/sample/extractions/EXTRACTIONS.json"


def _write(tmp_path: Path, lines: list[str], manifest_patch: dict | None = None) -> tuple[Path, Path]:
    rec = tmp_path / "records.jsonl"
    rec.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    man = {"source_run": "ext_doc_v1", "records": len(lines), "output_sha256": hashlib.sha256(rec.read_bytes()).hexdigest()}
    man.update(manifest_patch or {})
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps(man), encoding="utf-8")
    return rec, mp


def _first_lines(n: int) -> list[str]:
    return RECORDS.read_text(encoding="utf-8").splitlines()[:n]


def test_the_committed_sample_passes():
    s = replay.check(RECORDS, MANIFEST)
    assert s["ok"], s["problems"]
    assert s["records"] == json.loads(MANIFEST.read_text())["records"]


def test_main_writes_status_and_summary(tmp_path):
    rec, man = _write(tmp_path, _first_lines(3))
    assert replay.main(["--records", str(rec), "--manifest", str(man), "--out-dir", str(tmp_path / "out")]) == 0
    st = json.loads((tmp_path / "out/stage_status.json").read_text())
    assert st["stage"] == "extract" and st["implemented"] is True and st["ok"] is True and st["records"] == 3
    assert json.loads((tmp_path / "out/replay_summary.json").read_text())["ok"] is True


def test_hash_mismatch_fails(tmp_path):
    rec, man = _write(tmp_path, _first_lines(2), {"output_sha256": "0" * 64})
    s = replay.check(rec, man)
    assert not s["ok"] and any("sha256" in p for p in s["problems"])
    assert replay.main(["--records", str(rec), "--manifest", str(man), "--out-dir", str(tmp_path / "out")]) == 1
    assert json.loads((tmp_path / "out/stage_status.json").read_text())["ok"] is False


def test_invalid_record_fails(tmp_path):
    r = json.loads(_first_lines(1)[0])
    r["magnitude"]["low"], r["magnitude"]["high"] = 5, 1  # low > high is rejected by schema.errors
    rec, man = _write(tmp_path, [json.dumps(r)])
    s = replay.check(rec, man)
    assert not s["ok"] and any("fail schema" in p for p in s["problems"])


def test_duplicate_ids_and_wrong_run_fail(tmp_path):
    line = _first_lines(1)[0]
    rec, man = _write(tmp_path, [line, line], {"source_run": "ext_doc_v2"})
    s = replay.check(rec, man)
    assert not s["ok"]
    assert any("duplicate" in p for p in s["problems"]) and any("not from ext_doc_v2" in p for p in s["problems"])
