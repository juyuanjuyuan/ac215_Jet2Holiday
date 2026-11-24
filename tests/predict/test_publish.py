"""src/predict/publish.py: create-only publication of a predictor run. Offline: gcloud is replaced by an in-memory bucket."""
import json
import subprocess
from pathlib import Path

import pytest

from src.predict import publish


def run_dir(tmp_path: Path) -> Path:
    d = tmp_path / "m304_v0_base_test_r1"
    (d / "model").mkdir(parents=True)
    for name, text in (("predictions.parquet", "p"), ("metrics.json", "{}"), ("model_card.md", "# card"), ("model/q0.50.txt", "tree"),
                       ("rolling.parquet", "development outcomes")):
        (d / name).write_text(text)
    (d / "run.json").write_text(json.dumps({"model_version": "m3-04-v0:m304_v0_base_test_r1", "code_commit": "abc",
                                            "features": {"variant": "base"},
                                            "inputs": {"label_run_id": "labels_x", "processed_run": "proc_x"}}))
    return d


class FakeBucket:
    def __init__(self, objects=None, list_error=None):
        self.objects, self.list_error, self.calls = dict(objects or {}), list_error, []

    def __call__(self, *args):
        self.calls.append(args)
        if args[0] == "ls":
            if self.list_error:
                return subprocess.CompletedProcess(args, 1, "", self.list_error)
            hits = [k for k in self.objects if k.startswith(args[1])]
            if not hits:
                return subprocess.CompletedProcess(args, 1, "", "ERROR: One or more URLs matched no objects.")
            return subprocess.CompletedProcess(args, 0, "\n".join(hits), "")
        src, dst = args[-2], args[-1]
        if dst.startswith("gs://"):
            if "--no-clobber" in args and dst in self.objects:
                return subprocess.CompletedProcess(args, 0, "", "skipped")
            self.objects[dst] = Path(src).read_bytes()
        else:
            Path(dst).write_bytes(self.objects[src])
        return subprocess.CompletedProcess(args, 0, "", "")


def test_a_dry_run_writes_the_manifest_and_uploads_nothing(tmp_path, monkeypatch):
    fake = FakeBucket()
    monkeypatch.setattr(publish, "gcloud", fake)
    out = publish.publish(run_dir(tmp_path), execute=False)
    assert out["destination"] == "gs://claimledger/models/m304_v0_base_test_r1/" and fake.calls == []
    assert set(out["files"]) == {"predictions.parquet", "metrics.json", "run.json", "model_card.md", "model/q0.50.txt"}
    assert "rolling.parquet" not in out["files"]
    assert json.loads((tmp_path / "m304_v0_base_test_r1" / "manifest.json").read_text())["files"] == out["files"]


def test_execute_uploads_every_file_once_and_reads_each_back(tmp_path, monkeypatch):
    fake = FakeBucket()
    monkeypatch.setattr(publish, "gcloud", fake)
    out = publish.publish(run_dir(tmp_path), execute=True)
    dest = out["destination"]
    assert set(fake.objects) == {dest + r for r in [*out["files"], "manifest.json"]}
    assert all("--no-clobber" in c for c in fake.calls if c[0] == "cp" and c[-1].startswith("gs://"))


def test_nothing_is_uploaded_when_the_prefix_holds_an_object_or_cannot_be_listed(tmp_path, monkeypatch):
    d = run_dir(tmp_path)
    taken = FakeBucket({"gs://claimledger/models/m304_v0_base_test_r1/predictions.parquet": b"old"})
    monkeypatch.setattr(publish, "gcloud", taken)
    with pytest.raises(SystemExit, match="already holds"):
        publish.publish(d, execute=True)
    assert taken.objects == {"gs://claimledger/models/m304_v0_base_test_r1/predictions.parquet": b"old"}
    locked = FakeBucket(list_error="ERROR: Reauthentication failed.")
    monkeypatch.setattr(publish, "gcloud", locked)
    with pytest.raises(SystemExit, match="cannot list"):
        publish.publish(d, execute=True)
    assert not any(c[0] == "cp" for c in locked.calls)


def test_a_read_back_that_differs_stops_the_publication(tmp_path, monkeypatch):
    class Corrupting(FakeBucket):
        def __call__(self, *args):
            res = super().__call__(*args)
            if args[0] == "cp" and args[-1].startswith("gs://") and args[-1].endswith("predictions.parquet"):
                self.objects[args[-1]] = b"changed in transit"
            return res
    monkeypatch.setattr(publish, "gcloud", Corrupting())
    with pytest.raises(SystemExit, match="read-back"):
        publish.publish(run_dir(tmp_path), execute=True)


def bundle_dir(tmp_path: Path, model: str = "tpfnt_dyn_xg", **run) -> Path:
    d = tmp_path / "m401_B2p_frozen_test_r1"
    d.mkdir()
    (d / "bundle.json").write_text(json.dumps({"model": model}))
    (d / "context.parquet").write_text("development context rows")
    (d / "run.json").write_text(json.dumps({"model": model, "code_commit": "abc", "withdrawn": "not_fulfilled",
                                            "crsp_last_date": None, "ibes_statpers_max": None,
                                            "inputs": {"labels": "ingest_outputs/labels/labels_x/labels.parquet", "processed_dir": "p/proc_x"},
                                            "inputs_sha256": {"labels": "f" * 64}, **run}))
    return d


def test_a_bundle_is_published_with_its_three_files(tmp_path, monkeypatch):
    fake = FakeBucket()
    monkeypatch.setattr(publish, "gcloud", fake)
    out = publish.publish(bundle_dir(tmp_path), execute=True)
    assert set(out["files"]) == {"bundle.json", "context.parquet", "run.json"}
    assert (out["label_run_id"], out["processed_run"], out["model"]) == ("labels_x", "proc_x", "tpfnt_dyn_xg")
    assert set(fake.objects) == {out["destination"] + r for r in [*out["files"], "manifest.json"]}


@pytest.mark.parametrize("model,run", [("tpfnt_dyn_xg_px_cons", {}), ("tpfnt_dyn_xg", {"crsp_last_date": "2026-09-30"}),
                                       ("tpfnt_dyn_xg", {"ibes_statpers_max": "2024-12-19"})])
def test_a_bundle_built_from_licensed_data_is_never_uploaded(tmp_path, monkeypatch, model, run):
    fake = FakeBucket()
    monkeypatch.setattr(publish, "gcloud", fake)
    with pytest.raises(SystemExit, match="licensed data"):
        publish.publish(bundle_dir(tmp_path, model, **run), execute=True)
    assert fake.calls == [] and not (tmp_path / "m401_B2p_frozen_test_r1" / "manifest.json").exists()
