"""src/predict/ci.py (M5-03 in GitHub Actions): offline, with the bucket replaced by local files."""
import hashlib
import json

import pytest

from src.predict import ci


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_newest_labels_is_the_newest_current_label_run(tmp_path):
    layers = {"labels": ("labels_20261106_r1", "current"), "labels_20261122_r2": ("labels_20261122_r2", "current"),
              "labels_20261123_r2": ("labels_20261123_r2", "current"), "labels_20261120_r10": ("labels_20261120_r10", "current"),
              "labels_20261124_r1": ("labels_20261124_r1", "superseded"), "processed": ("proc_20261130_r1", "current")}
    text = "layers:\n" + "".join(f"  {k}:\n    id: {i}\n    status: {s}\n" for k, (i, s) in layers.items())
    (tmp_path / "dv.yaml").write_text(text)
    assert ci.newest_labels(tmp_path / "dv.yaml") == "labels_20261123_r2"
    (tmp_path / "none.yaml").write_text("layers:\n  labels:\n    id: labels_20261106_r1\n    status: superseded\n")
    with pytest.raises(SystemExit):
        ci.newest_labels(tmp_path / "none.yaml")


def _bucket(root):
    """A fake bucket: one label run with its manifest, a processed run and two record files of two extraction runs."""
    files = {"labels/L/labels.parquet": b"labels", "processed/P/dim_company.parquet": b"dim", "processed/P/filing_context.parquet": b"ctx",
             "processed/P/fin_periods.parquet": b"fin", "processed/P/sentences.parquet": b"sent",
             "extractions/ext_a/shard_1/shard_1.records.jsonl": b"r1", "extractions/ext_b/shard_2/shard_2.records.jsonl": b"r2"}
    for k, v in files.items():
        (root / k).parent.mkdir(parents=True, exist_ok=True)
        (root / k).write_bytes(v)
    h = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    manifest = {"processed_run": "P", "outputs": {"labels.parquet": h(b"labels")},
                "processed_inputs": {"dim_company.parquet": h(b"dim"), "fin_periods.parquet": h(b"fin")},
                "extraction_inputs": {"ext_b": {"shard_2.records.jsonl": h(b"r2")}, "ext_a": {"shard_1.records.jsonl": h(b"r1")}}}
    (root / "labels/L/manifest.json").write_text(json.dumps(manifest))
    return manifest


def _cp(root):
    def cp(src, dst):
        dst.write_bytes((root / src.removeprefix(ci.BUCKET + "/")).read_bytes())
    return cp


def test_inputs_downloads_what_the_manifest_lists_and_checks_it(tmp_path):
    bucket = tmp_path / "bucket"
    m = _bucket(bucket)
    r = ci.inputs("L", tmp_path / "in", cp=_cp(bucket))
    assert r["processed_run"] == "P" and r["files_checked"] == 5               # labels, two processed tables with hashes, two records
    assert r["records"] == [str(tmp_path / "in/extractions/ext_a/shard_1.records.jsonl"), str(tmp_path / "in/extractions/ext_b/shard_2.records.jsonl")]
    assert ci.record_objects(m)[0] == ("ext_a", "shard_1.records.jsonl", m["extraction_inputs"]["ext_a"]["shard_1.records.jsonl"])
    (bucket / "processed/P/fin_periods.parquet").write_bytes(b"changed")
    with pytest.raises(SystemExit, match="sha256 differs"):
        ci.inputs("L", tmp_path / "in2", cp=_cp(bucket))


def test_current_follows_the_newest_pointer_and_retrain_compares_label_files(tmp_path):
    bucket = tmp_path / "bucket"
    for run in ("m1", "m2"):
        (bucket / f"models/{run}").mkdir(parents=True)
        for name in ("run.json", "metrics.json"):
            (bucket / f"models/{run}/{name}").write_text(json.dumps({"run": run}))
    ptrs = {f"{ci.POINTERS}20261123T193907Z_m1.json": {"run_id": "m1", "labels_sha256": "aaa"},
            f"{ci.POINTERS}20261124T010000Z_m2.json": {"run_id": "m2", "labels_sha256": "bbb"}}
    listing = "\n".join(reversed(list(ptrs))) + "\n"
    rec = ci.current(tmp_path / "cur", ls=lambda url: listing, cat=lambda url: json.dumps(ptrs[url]), cp=_cp(bucket))
    assert rec["run_id"] == "m2" and json.loads((tmp_path / "cur/run.json").read_text()) == {"run": "m2"}
    assert ci.should_retrain("ccc", rec) and not ci.should_retrain("bbb", rec)
    with pytest.raises(SystemExit, match="no pointer"):
        ci.current(tmp_path / "x", ls=lambda url: "", cat=None, cp=None)
    assert ci.newest_pointer("") is None


def test_budget_counts_pipeline_runs_of_the_last_seven_days(tmp_path):
    """M5-03.8: the retrain job stops when the 7-day cap of Vertex AI pipeline submissions is used up."""
    import datetime as dt
    root = "gs://claimledger/runs/vertex_pipelines/663206877183/"
    listing = "\n".join(root + f"claimledger-predictor-train-{t}/" for t in
                        ("20261124001712", "20261127171507", "20261201183831", "20261203090000", "20261204090000"))
    now = dt.datetime(2026, 12, 5, 12, 0, tzinfo=dt.timezone.utc)
    lim = tmp_path / "ml_workflow.yaml"
    lim.write_text("max_pipeline_runs_per_7_days: 4\n")
    r = ci.budget(listing, now, lim)
    assert r["runs_last_7_days"] == 3 and r["allowed"]                # 11-24 is older than 7 days
    lim.write_text("max_pipeline_runs_per_7_days: 3\n")
    assert not ci.budget(listing, now, lim)["allowed"]
    assert ci.budget("", now, lim)["runs_last_7_days"] == 0
    assert ci.budget(root + "something-else-20261204090000/", now, lim)["runs_last_7_days"] == 0
