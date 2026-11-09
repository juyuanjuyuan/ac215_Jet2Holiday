"""M3-03 Vertex AI pipeline definition (deploy/vertex/pipeline/pipeline.py), offline: it compiles, the DAG is prepare -> train -> evaluate ->
export, every step runs src.predict.steps in the given image on CPU, caching is off and export writes under models/<run_id>.
Run: uv run --project deploy/vertex/pipeline pytest tests/vertex -q"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pipeline", ROOT / "deploy/vertex/pipeline/pipeline.py")
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


def test_compiles_to_the_four_step_dag(tmp_path):
    d = json.loads(pipeline.compile_to("example/predict-train:abc", tmp_path / "p.json").read_text())
    tasks = d["root"]["dag"]["tasks"]
    assert set(tasks) == {"prepare", "train", "evaluate", "export"}
    assert "dependentTasks" not in tasks["prepare"]
    assert tasks["train"]["dependentTasks"] == ["prepare"] and tasks["evaluate"]["dependentTasks"] == ["train"]
    assert set(tasks["export"]["dependentTasks"]) == {"prepare", "train", "evaluate"}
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
