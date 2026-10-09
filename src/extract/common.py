"""Paths, config and provenance helpers for the extract stage."""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from importlib import metadata
from pathlib import Path

import yaml

CODE_VERSION = "extract-0.1.0"
REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config" / "extract.yaml"
SCHEMA = HERE / "schema" / "proposition.schema.json"
CACHE_ROOT = REPO / "ingest_outputs" / "extract_cache"     # gitignored local copy of processed/<run_id>/ (see README)
RUNS_ROOT = REPO / "ingest_outputs" / "extract_runs"       # gitignored run outputs


def load_config(path: Path = CONFIG) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def code_record() -> dict:
    """What code produced a run: commit, branch, and the uncommitted paths of this stage (a dirty tree is reported, not hidden)."""
    tree = hashlib.sha256()
    files = sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    for p in files:
        tree.update(str(p.relative_to(REPO)).encode() + b"\0" + p.read_bytes() + b"\0")
    return {"code_version": CODE_VERSION, "git_commit": git("rev-parse", "HEAD"), "git_branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "git_dirty_paths_in_scope": git("status", "--porcelain", "--", "src/extract").splitlines(),
            "src_extract_tree_sha256": tree.hexdigest(), "src_extract_files": len(files)}


def environment_record() -> dict:
    env = {"python": platform.python_version(), "platform": platform.platform()}
    for dist in ("numpy", "pandas", "pyarrow", "jsonschema", "torch", "transformers", "tokenizers", "huggingface-hub"):
        try:
            env[dist] = metadata.version(dist)
        except metadata.PackageNotFoundError:
            pass
    return env


def dumps(obj) -> str:
    """Deterministic JSON line: sorted keys, no NaN."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)
