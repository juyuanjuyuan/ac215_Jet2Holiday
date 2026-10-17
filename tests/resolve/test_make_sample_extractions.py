"""scripts/make_sample_extractions.py (M2-06.5): keeps the sample companies' records, sorted, deterministic. Offline, tiny inline files."""
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("make_sample_extractions", REPO / "scripts" / "make_sample_extractions.py")
mse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mse)


def _setup(tmp_path: Path) -> tuple[Path, Path]:
    sample = tmp_path / "sample"
    sample.mkdir()
    (sample / "SAMPLE.json").write_text(json.dumps({"companies": [{"cik": "0000000001", "rank": 1, "ticker": "AAA"}]}))
    src = tmp_path / "src"
    src.mkdir()
    (src / "shard_1.records.jsonl").write_text(json.dumps({"cik": "0000000001", "proposition_id": "b#1"}) + "\n"
                                               + json.dumps({"cik": "0000000002", "proposition_id": "c#1"}) + "\n")
    (src / "shard_2.records.jsonl").write_text(json.dumps({"cik": "0000000001", "proposition_id": "a#1"}) + "\n")
    return src, sample


def test_keeps_sample_companies_sorted_and_is_deterministic(tmp_path):
    src, sample = _setup(tmp_path)
    info = mse.build(src, sample)
    out = sample / "extractions" / "ext_doc_v1.records.jsonl"
    first = out.read_bytes()
    assert [json.loads(line)["proposition_id"] for line in first.decode().splitlines()] == ["a#1", "b#1"]
    assert info["records"] == 2 and set(info["source_shards"]) == {"shard_1.records.jsonl", "shard_2.records.jsonl"}
    mse.build(src, sample)
    assert out.read_bytes() == first
    assert json.loads((sample / "extractions" / "EXTRACTIONS.json").read_text())["output_sha256"] == info["output_sha256"]
