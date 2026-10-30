"""manifest.json: what produced this run (code, inputs, parameters, seeds) and what it produced (tables + hashes)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path

import lxml
import numpy
import pandas
import pyarrow
import yaml

from . import auditrun, gcs, lex
from .common import CODE_VERSION, INVENTORY, REPO, SEED, RunDir, sha256_file
from .gates import Gates, max_held_share

PUBLISHED_TABLES = ["dim_company", "filings", "sentences", "fin_periods", "filing_context"]


def _git(*args) -> str:
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def code_tree_sha256() -> tuple[str, int]:
    """Hash of every code / config / doc file under src/process (virtualenv and caches excluded)."""
    h = hashlib.sha256()
    files = sorted(p for p in (REPO / "src" / "process").rglob("*")
                   if p.is_file() and ".venv" not in p.parts and "__pycache__" not in p.parts
                   and (p.suffix in (".py", ".yaml", ".toml", ".md", ".lock") or p.name == "Dockerfile"))
    for p in files:
        h.update(str(p.relative_to(REPO)).encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest(), len(files)


def input_summary() -> dict:
    inv = [json.loads(line) for line in open(INVENTORY)]
    by = Counter()
    size = Counter()
    for r in inv:
        k = r["metadata"].get("source_type", "?")
        by[k] += 1
        size[k] += r["size"]
    h = hashlib.sha256()
    for r in sorted(inv, key=lambda r: r["name"]):
        h.update(f"{r['name']}|{r['generation']}|{r['sha256']}|{r['size']}\n".encode())
    gens = [r["generation"] for r in inv]
    return {"bucket": "gs://claimledger", "prefix": "raw/", "objects": len(inv), "bytes": sum(r["size"] for r in inv), "by_source_type": dict(by),
            "bytes_by_source_type": dict(size), "digest_sha256_of_name_generation_sha256_size": h.hexdigest(),
            "raw_edgar_digest": {"prefixes": list(auditrun.EDGAR_PREFIXES), "digest_sha256_of_name_generation_sha256_size": auditrun.raw_edgar_digest(inv)},
            "generation_min": min(gens), "generation_max": max(gens),
            "note": "every object was downloaded once into a local cache and its sha256 checked against the object's own sha256 metadata"}


def table_info(run: RunDir) -> dict:
    import pyarrow.parquet as pq

    out = {}
    for name in PUBLISHED_TABLES:
        p = run.table(name)
        if p.exists():
            md = pq.ParquetFile(p).metadata
            out[name] = {"rows": md.num_rows, "columns": md.num_columns, "bytes": p.stat().st_size, "sha256": sha256_file(p)}
    return out


def text_tree_info(run: RunDir, filings) -> dict:
    h = hashlib.sha256()
    for path, sha in sorted(zip(filings.text_path, filings.text_sha256)):
        h.update(f"{path}\t{sha}\n".encode())
    return {"files": int(len(filings)), "bytes": int(filings.n_chars.sum()) if "n_chars" in filings else None, "tree_sha256_of_path_and_file_sha256": h.hexdigest()}


def build_manifest(run: RunDir, gates: Gates, filings, universe_facts: dict, summaries: dict, extra: dict | None = None) -> dict:
    tree, nfiles = code_tree_sha256()
    status = _git("status", "--porcelain", "--", "src/process", "tests/process", "data/universe")
    m = {
        "run_id": run.run_id,
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "code": {"code_version": CODE_VERSION, "git_commit": _git("rev-parse", "HEAD"), "git_branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
                 "git_dirty_paths_in_scope": status.splitlines(), "src_process_tree_sha256": tree, "src_process_files": nfiles,
                 "note": "nothing was committed or pushed by this run; src/process is untracked/uncommitted, so the tree hash identifies the exact code"},
        "environment": {"python": sys.version.split()[0], "platform": platform.platform(), "pandas": pandas.__version__, "pyarrow": pyarrow.__version__,
                        "numpy": numpy.__version__, "lxml": lxml.__version__, "libxml2": ".".join(map(str, lxml.etree.LIBXML_VERSION)),
                        "pyyaml": yaml.__version__},
        "universe": universe_facts,
        "inputs": input_summary(),
        "gcs_bytes_read": gcs.meter(),
        "parameters": {
            "random_seed": SEED, "seed_used_for": ["annotation seed sampling", "qc sample selection (mdna_samples, 200-sentence sample)"],
            "mdna": {"min_span_chars": 1500, "short_flag_below_chars": 15000},
            "t0": "America/New_York day of SEC's acceptance time per filing: 8-K SGML header, 10-K/10-Q stored filing-index page (ADR-0019)",
            "audit_run": auditrun.current().summary(),
            "holds": {"rule": "ADR-0017 D2: a gate failure that belongs to some companies holds only them (src/process/gates.py, holds.py)",
                      "max_held_share": max_held_share()},
            "expectations": auditrun.expectations(auditrun.current())[0],
            "expectations_evidence": auditrun.expectations(auditrun.current())[1],
            "scope": yaml.safe_load((Path(__file__).parent / "config" / "scope.yaml").read_text()),
            "lexicons": lex.lexicon_versions(),
            "xbrl": {"duration_classes": {"Q": [84, 98], "H1_YTD": [176, 191], "M9_YTD": [266, 283], "FY": [363, 372]}, "restate_tolerance": 0.005,
                     "revenue_suspect_ratio": 1.5, "gm_overall_unresolvable_threshold": 0.5, "window_start": "2016-01-01"},
        },
        "tables": table_info(run),
        "text": text_tree_info(run, filings),
        "gates": {"passed": sum(1 for i in gates.items if i["ok"] and i["kind"] == "gate"), "failed": [i["gate"] for i in gates.failed()],
                  "contained": [i["gate"] for i in gates.items if not i["ok"] and i["kind"] == "gate" and i.get("held")],
                  "total": sum(1 for i in gates.items if i["kind"] == "gate")},
        "held_companies": summaries.get("held_companies", []),
        "summaries": summaries,
    }
    if extra:
        m.update(extra)
    (run.root / "manifest.json").write_text(json.dumps(m, indent=1, sort_keys=True, default=str))
    return m
