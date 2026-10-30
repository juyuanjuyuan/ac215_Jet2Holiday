"""The audit run that `process` reads (ADR-0019 Decision 5): the src/audit run whose raw digest equals this inventory's.

* Digest: sha256 over "name|generation|sha256|size\\n" of every object under raw/edgar/, raw/edgar-index/ and raw/edgar-xbrl/, sorted by
  name (the formula of scripts/raw_digest.py and of the audit manifest's `inputs.raw`).
* Which run: every passed run in ingest_outputs/audit/runs/ whose manifest has that digest. `--audit-run` may name one, but it must match;
  no match, or more than one without a name, stops the run.
* Tables: the per-filing tables are in gs://claimledger/audit/<run_id>/ (uploaded create-only by `src/audit upload`), and only the small
  files are in git. A table is read from the run directory when its SHA-256 equals the run's manifest; otherwise it is downloaded
  read-only at the generation `upload.json` records and checked against the manifest.
* Expectations: the run's expectations.yaml. Keys the audit measures (its manifest's `counts`) must equal those counts; every other key
  must equal config/expectations.yaml, the template.
* Held companies (ADR-0017 D2): `held_ciks` of the run's manifest. The audit's tables and counts leave them out, so `process` leaves
  their raw objects out too (rejects.csv, reason `held_by_audit`).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .common import AUDIT, sha256_file

RUNS = AUDIT / "runs"
EDGAR_PREFIXES = ("raw/edgar/", "raw/edgar-index/", "raw/edgar-xbrl/")
TEMPLATE = Path(__file__).parent / "config" / "expectations.yaml"
TABLES = {
    "classification": "c2_published_at_classification.csv",
    "exhibits_8k": "8k_exhibits.csv",
    "outliers": "d1_outliers_perdoc.csv",
    "f2_sweep": "f2_sweep_results.csv",
    "companyfacts_per_filing": "companyfacts_per_filing.csv",
    "t0_acceptance": "t0_acceptance.csv",
}
DIGEST_KEY = "digest_sha256_of_name_generation_sha256_size"


def raw_edgar_digest(inventory: list[dict]) -> str:
    h = hashlib.sha256()
    for r in sorted((r for r in inventory if r["name"].startswith(EDGAR_PREFIXES)), key=lambda r: r["name"]):
        h.update(f"{r['name']}|{r['generation']}|{r['sha256']}|{r['size']}\n".encode())
    return h.hexdigest()


@dataclass
class AuditRun:
    run_id: str
    dir: Path
    manifest: dict
    files: dict[str, Path] = field(default_factory=dict)

    @property
    def digest(self) -> str:
        return self.manifest["inputs"]["raw"][DIGEST_KEY]

    @property
    def held(self) -> dict[str, dict]:
        """{cik: {"ticker", "gates"}}: the companies the audit run held (ADR-0017 D2); its tables and counts leave them out."""
        return self.manifest.get("held_ciks", {})

    def summary(self) -> dict:
        out = {"run_id": self.run_id, "raw_digest": self.digest, "code_version": self.manifest.get("code_version"),
               "git_commit": self.manifest.get("git", {}).get("commit"),
               "tables_sha256": {k: self.manifest["outputs"][TABLES[k]]["sha256"] for k in TABLES}}
        if self.held:
            out["held_ciks"] = self.held
        return out


def _manifests(runs: Path) -> list[tuple[str, Path, dict]]:
    out = []
    for p in sorted(runs.glob("*/manifest.json")):
        m = json.loads(p.read_text())
        if m.get("run_id") == p.parent.name:
            out.append((p.parent.name, p.parent, m))
    return out


def select(digest: str, named: str | None = None, runs: Path = RUNS) -> AuditRun:
    """The passed audit run of this raw digest; SystemExit when there is none, or several and none is named."""
    cands = [(rid, d, m) for rid, d, m in _manifests(runs) if not m.get("gates_failed")]
    if named:
        hit = [c for c in cands if c[0] == named]
        if not hit:
            raise SystemExit(f"STOP: audit run {named} not found under {runs} (or its gates failed)")
        if hit[0][2]["inputs"]["raw"][DIGEST_KEY] != digest:
            raise SystemExit(f"STOP: audit run {named} was made on raw digest {hit[0][2]['inputs']['raw'][DIGEST_KEY][:12]}, "
                             f"this inventory is {digest[:12]}: run the audit stage on this raw state first (ADR-0019)")
        rid, d, m = hit[0]
        return AuditRun(rid, d, m)
    hit = [c for c in cands if c[2]["inputs"]["raw"][DIGEST_KEY] == digest]
    if not hit:
        raise SystemExit(f"STOP: no passed audit run under {runs} has raw digest {digest[:12]}: run the audit stage on this raw state "
                         "(`python -m src.audit.run`) and upload its tables first (ADR-0019)")
    if len(hit) > 1:
        raise SystemExit(f"STOP: several audit runs match raw digest {digest[:12]}: {[c[0] for c in hit]}; name one with --audit-run")
    rid, d, m = hit[0]
    return AuditRun(rid, d, m)


def _download(run: AuditRun, name: str, dest: Path) -> None:
    from . import gcs

    up = json.loads((run.dir / "upload.json").read_text())
    obj = f"audit/{run.run_id}/{name}"
    rec = next((o for o in up["objects"] if o["object"] == obj), None)
    if rec is None:
        raise SystemExit(f"STOP: {obj} is not in {run.dir / 'upload.json'}: the audit run's tables were not uploaded")
    blob = gcs.client().bucket(up["bucket"]).blob(obj, generation=rec["generation"])
    tmp = dest.with_suffix(dest.suffix + ".part")
    blob.download_to_filename(str(tmp))
    gcs._meter_add("audit", tmp.stat().st_size, 1)
    tmp.rename(dest)


def resolve_tables(run: AuditRun, fetch=_download) -> dict[str, Path]:
    """Local paths of the run's tables, each checked against the run's manifest (downloaded when missing or different)."""
    out = {}
    for key, name in TABLES.items():
        want = run.manifest["outputs"][name]["sha256"]
        p = run.dir / name
        if not p.exists() or sha256_file(p) != want:
            fetch(run, name, p)
        got = sha256_file(p)
        if got != want:
            raise SystemExit(f"STOP: {p} has sha256 {got[:12]}, the audit manifest says {want[:12]}")
        out[key] = p
    run.files = out
    return out


def expectations(run: AuditRun, template: Path = TEMPLATE) -> tuple[dict, dict]:
    """(expected counts for the gates, evidence). SystemExit when the run's file disagrees with its counts or with the template."""
    tmpl = yaml.safe_load(template.read_text())
    got = yaml.safe_load((run.dir / "expectations.yaml").read_text())
    measured = run.manifest.get("counts", {})
    probs = []
    if set(got) != set(tmpl):
        probs.append(f"keys differ from the template: {sorted(set(got) ^ set(tmpl))}")
    for k in sorted(set(got) & set(tmpl)):
        ref = measured[k] if k in measured else tmpl[k]
        if got[k] != ref:
            probs.append(f"{k}: {got[k]!r} != {'the audit count' if k in measured else 'the template'} {ref!r}")
    if probs:
        raise SystemExit(f"STOP: {run.dir / 'expectations.yaml'} is inconsistent:\n  " + "\n  ".join(probs))
    changed = {k: [tmpl[k], got[k]] for k in measured if k in tmpl and tmpl[k] != got[k]}
    return got, {"measured_by_audit": sorted(k for k in measured if k in tmpl), "changed_from_template": changed}


_CURRENT: AuditRun | None = None


def load(inventory: list[dict], named: str | None = None) -> AuditRun:
    """Select the run for this inventory and resolve its tables once per process (later calls return the same run)."""
    global _CURRENT
    if _CURRENT is None:
        run = select(raw_edgar_digest(inventory), named)
        resolve_tables(run)
        _CURRENT = run
    return _CURRENT


def current() -> AuditRun:
    if _CURRENT is None:
        raise RuntimeError("auditrun.load() was not called")
    return _CURRENT
