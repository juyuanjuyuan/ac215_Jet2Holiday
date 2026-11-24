"""M3-03 Vertex AI pipeline definition (deploy/vertex/pipeline/pipeline.py), offline: it compiles, the DAG is prepare -> train -> evaluate ->
gate -> export -> promote (M5-03), every step runs src.predict.steps in the given image on CPU, caching is off and export writes under models/<run_id>.
Run: uv run --project deploy/vertex/pipeline pytest tests/vertex -q"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pipeline", ROOT / "deploy/vertex/pipeline/pipeline.py")
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


def test_compiles_to_the_six_step_dag(tmp_path):
    d = json.loads(pipeline.compile_to("example/predict-train:abc", tmp_path / "p.json").read_text())
    tasks = d["root"]["dag"]["tasks"]
    assert set(tasks) == {"prepare", "train", "evaluate", "gate", "export", "promote"}
    assert "dependentTasks" not in tasks["prepare"]
    assert tasks["train"]["dependentTasks"] == ["prepare"] and tasks["evaluate"]["dependentTasks"] == ["train"]
    assert set(tasks["gate"]["dependentTasks"]) == {"train", "evaluate"}                 # M5-03: the promotion gate after evaluate
    assert set(tasks["export"]["dependentTasks"]) == {"prepare", "train", "evaluate", "gate"}   # nothing exported unless the gate passed
    assert set(tasks["promote"]["dependentTasks"]) == {"train", "gate", "export"}         # the pointer only after the export
    pointers = tasks["promote"]["inputs"]["parameters"]["pointers"]["runtimeValue"]["constant"]
    assert pointers == "/gcs/claimledger/models/_pointers/predictor"
    assert tasks["gate"]["inputs"]["parameters"]["pointers"]["runtimeValue"]["constant"] == pointers
    assert all(t["cachingOptions"].get("enableCache") is not True for t in tasks.values())
    assert "/gcs/claimledger/models/" in tasks["export"]["inputs"]["parameters"]["dest"]["runtimeValue"]["constant"]
    for name, ex in d["deploymentSpec"]["executors"].items():
        c = ex["container"]
        assert c["image"] == "example/predict-train:abc" and c["command"][-1] == "src.predict.steps"
        assert "accelerator" not in c.get("resources", {})          # CPU only (ADR-0026)
        assert c["command"][:3] == ["timeout", "--kill-after=30", "1800"]   # every step stops after 30 minutes (ADR-0026)
    assert d["root"]["inputDefinitions"]["parameters"]["seed"]["parameterType"] == "STRING"   # Vertex formats ints as floats
    assert d["root"]["inputDefinitions"]["parameters"]["labels"]["defaultValue"].endswith("labels_20261106_r1/labels.parquet")


def test_submit_refuses_a_bad_labels_path_or_seed():
    import pytest
    for extra in (["--labels", "gs://claimledger/labels/x.parquet"], ["--seed", "2.0261e+07"]):
        with pytest.raises(SystemExit):
            pipeline.main(["submit", "--image", "example/predict-train:abc", "--run-id", "pipe_x", *extra])


def test_submit_passes_every_override_to_vertex(monkeypatch, capsys):
    # train.sh's PROJECT, REGION, BUCKET, JOB_SA, LABEL_RUN and SEED must reach the pipeline job, not be dropped silently
    import sys
    import types
    calls = {}

    class FakeJob:
        resource_name = "projects/p/locations/r/pipelineJobs/x"

        def __init__(self, **kw):
            calls["job"] = kw

        def submit(self, service_account):
            calls["sa"] = service_account

        def _dashboard_uri(self):
            return "console"

    fake = types.SimpleNamespace(init=lambda **kw: calls.__setitem__("init", kw), PipelineJob=FakeJob)
    import google.cloud
    monkeypatch.setattr(google.cloud, "aiplatform", fake, raising=False)
    monkeypatch.setitem(sys.modules, "google.cloud.aiplatform", fake)
    assert pipeline.main(["submit", "--image", "example/predict-train:abc", "--run-id", "pipe_x", "--project", "proj2",
                          "--region", "europe-west4", "--bucket", "bkt2", "--service-account", "sa2@x", "--seed", "7",
                          "--labels", "/gcs/bkt2/labels/labels_new/labels.parquet"]) == 0
    assert calls["init"] == {"project": "proj2", "location": "europe-west4"} and calls["sa"] == "sa2@x"
    job = calls["job"]
    assert job["pipeline_root"] == "gs://bkt2/runs/vertex_pipelines"
    assert job["parameter_values"] == {"run_id": "pipe_x", "labels": "/gcs/bkt2/labels/labels_new/labels.parquet", "seed": "7",
                                       "processed_dir": "/gcs/bkt2/processed/proc_20261104_r1",
                                       "records": "/gcs/bkt2/extractions/ext_doc_v1*/shard_*/shard_*.records.jsonl",
                                       "withdrawn": "reported_value"}
    assert job["labels"]["model"] == "m3-04-v0"
    spec = json.loads(Path(job["template_path"]).read_text())
    assert spec["root"]["dag"]["tasks"]["export"]["inputs"]["parameters"]["dest"]["runtimeValue"]["constant"].startswith("/gcs/bkt2/models/")


def test_train_step_runs_the_m3_04_predictor_on_its_inputs(tmp_path):
    d = json.loads(pipeline.compile_to("example/predict-train:abc", tmp_path / "p.json").read_text())
    params = d["root"]["inputDefinitions"]["parameters"]
    assert params["processed_dir"]["defaultValue"] == "/gcs/claimledger/processed/proc_20261104_r1"
    assert params["records"]["defaultValue"] == "/gcs/claimledger/extractions/ext_doc_v1*/shard_*/shard_*.records.jsonl"
    args = d["deploymentSpec"]["executors"]["exec-train"]["container"]["args"]
    assert "--processed-dir" in args and "--records" in args       # without them the image trains the placeholder model


def test_submit_refuses_predictor_inputs_outside_the_bucket():
    import pytest
    for extra in (["--processed-dir", "gs://claimledger/processed/proc_x"], ["--records", "/gcs/other/extractions/x.jsonl"]):
        with pytest.raises(SystemExit):
            pipeline.main(["submit", "--image", "example/predict-train:abc", "--run-id", "pipe_x", *extra])
