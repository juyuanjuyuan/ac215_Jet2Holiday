"""API SKELETON (M2-01): /health and /version. The claim endpoints (companies, claims, verdicts) are M2-07.2.

Config by environment variables (skills/4-service-and-deploy.md 4.1): GIT_COMMIT (set at build), DATA_VERSION_API (the container's
start-up line from data_versions.yaml, passed by compose), STAGE_STATUS_DIR (where the batch stages wrote their stage_status.json).
Every response carries data_version. No verdict is served yet.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI

app = FastAPI(title="Claim Ledger API (skeleton)", version="0.1.0")


def _data_version() -> str:
    return os.environ.get("DATA_VERSION_API", "unknown")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "data_version": _data_version()}


@app.get("/version")
def version() -> dict:
    status_dir = Path(os.environ.get("STAGE_STATUS_DIR", "out"))
    stages = {}
    for p in sorted(status_dir.glob("*/stage_status.json")):
        s = json.loads(p.read_text())
        stages[s["stage"]] = {"implemented": s["implemented"], "note": s.get("note", "")}
    return {
        "code_commit": os.environ.get("GIT_COMMIT", "unknown"),
        "data_version": _data_version(),
        "stages": stages,
        "note": "skeleton (M2-01): no verdicts or predictions are served yet; endpoints arrive with M2-07.2",
    }
