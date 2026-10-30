"""Paths, constants and small helpers of the audit stage. Nothing here imports src/process (ADR-0017 D1: independent code)."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import yaml

CODE_VERSION = "audit-0.3.0"

REPO = Path(__file__).resolve().parents[2]
CONFIG = Path(__file__).parent / "config"
AUDIT_DIR = REPO / "ingest_outputs" / "audit"          # the committed tables src/process reads today (its AUDIT_FILES)
RUNS_DIR = AUDIT_DIR / "runs"                           # one directory per audit run
DEFAULT_CACHE = REPO / "ingest_outputs" / "raw_cache"   # the local raw cache src/process/fetch_raw.py builds (same layout)
REFEREE_CACHE = AUDIT_DIR / "sec_cache" / "edgar_index_accepted.csv"
UNIVERSE_CSV = REPO / "data" / "universe" / "universe.csv"
EXPECTATIONS_TEMPLATE = REPO / "src" / "process" / "config" / "expectations.yaml"

PERIODIC_TYPES = ("10-K", "10-Q")
EIGHT_K_TYPES = ("8-K-2.02", "8-K-earnings", "8-K-guidance")  # src/ingest/README.md "8-K source types"
FILING_TYPES = PERIODIC_TYPES + EIGHT_K_TYPES
RAW_EDGAR_PREFIXES = ("raw/edgar/", "raw/edgar-index/", "raw/edgar-xbrl/")
# EDGAR filing-index pages of the 10-K / 10-Q, stored by ingest edgar-v0.5 (ADR-0019): src/process reads their "Accepted" time as t0.
FILING_INDEX_PREFIX = "raw/edgar-index/filing-index/"
FILING_INDEX_TYPE = "filing-index"
# Where `upload` publishes a run's tables (ADR-0019; create-only, like every pipeline write, ADR-0017 C1).
UPLOAD_PREFIX = "audit/"

# Output files of a run. The first six carry the names and columns of src/process/common.py AUDIT_FILES, so a run
# directory can stand in for ingest_outputs/audit/; expectations.yaml has the keys of src/process/config/expectations.yaml.
CLASSIFICATION = "c2_published_at_classification.csv"
EXHIBITS = "8k_exhibits.csv"
OUTLIERS = "d1_outliers_perdoc.csv"
F2_SWEEP = "f2_sweep_results.csv"
COMPANYFACTS = "companyfacts_per_filing.csv"
REPORT = "audit_report.md"
EXPECTATIONS = "expectations.yaml"
PROCESS_TABLES = (CLASSIFICATION, EXHIBITS, OUTLIERS, F2_SWEEP, COMPANYFACTS)
# SEC's acceptance time and the t0 date of every filing: what src/process compares its t0 with (ADR-0019; read from part 2 of build item 3).
ACCEPTANCE = "t0_acceptance.csv"
TABLES = PROCESS_TABLES + (ACCEPTANCE,)
# The small files of a run, kept in git; the TABLES go to the bucket (ADR-0019). upload.json records the upload.
SMALL_FILES = (EXPECTATIONS, "manifest.json", "gates.json", "comparison.json", REPORT, "upload.json")


def load_config() -> dict:
    return yaml.safe_load((CONFIG / "audit.yaml").read_text())


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_sha256(paths: list[Path], root: Path) -> str:
    """sha256 over "relative/path<TAB>sha256\\n" lines, sorted by path (the formula of scripts/data_version_line.py --tree)."""
    h = hashlib.sha256()
    for p in sorted(paths, key=lambda p: p.relative_to(root).as_posix()):
        h.update(f"{p.relative_to(root).as_posix()}\t{sha256_file(p)}\n".encode())
    return h.hexdigest()


def code_sha256() -> str:
    """Hash of this stage's code and config: a code change makes a run's manifest stale (new run id)."""
    here = Path(__file__).parent
    files = [p for p in here.rglob("*") if p.is_file() and (p.suffix in (".py", ".yaml")) and "__pycache__" not in p.parts]
    return tree_sha256(files, here)


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    """csv module defaults (CRLF line ends), as the 2026-09-29 audit wrote its tables."""
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def jdump(obj, path: Path) -> None:
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, default=str) + "\n")
