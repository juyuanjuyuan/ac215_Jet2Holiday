"""Checks for src/api: /health and /version, offline (M2-01; /version note updated in M2-07; model_version added in M3-05)."""
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.api import main  # noqa: E402
from src.api.main import app  # noqa: E402

client = TestClient(app)


def test_health_carries_data_version(monkeypatch):
    monkeypatch.setenv("DATA_VERSION_API", "DATA_VERSION container=api profile=sample")
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "data_version": "DATA_VERSION container=api profile=sample", "model_version": "baseline"}


def test_version_lists_stage_status_and_says_skeleton(monkeypatch, tmp_path):
    (tmp_path / "resolve").mkdir()
    (tmp_path / "resolve" / "stage_status.json").write_text(json.dumps({"stage": "resolve", "implemented": False, "note": "skeleton"}))
    monkeypatch.setenv("STAGE_STATUS_DIR", str(tmp_path))
    monkeypatch.setenv("GIT_COMMIT", "abc123")
    body = client.get("/version").json()
    assert body["code_commit"] == "abc123"
    assert body["stages"]["resolve"]["implemented"] is False
    assert "M3-05" in body["note"] and body["contract_version"] == main.CONTRACT_VERSION
