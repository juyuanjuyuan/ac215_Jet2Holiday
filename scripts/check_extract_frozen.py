"""M5-03.3: a frozen extraction configuration is never changed in place. Every `src/extract/config/*.yaml` with `status: frozen` names a
model, prompts, a verifier prompt and an example file; their sha256 (and the record schema's) are locked in
`src/extract/config/frozen.lock.json`. A change to any of them fails this check: a different production extraction is a new
configuration with a new run_id, new prompt or example files, and a regenerated, versioned data layer (extractions/, labels/), never an
edit of the frozen files (ADR-0017 A2; skills/3-model-experiment.md). The extractor has no trained weights to retrain (ADR-0011).

  python scripts/check_extract_frozen.py            # exit 1 on any change, a frozen config missing from the lock, or a missing file
  python scripts/check_extract_frozen.py --add      # lock the frozen configs that are not locked yet (never rewrites an entry)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "src" / "extract" / "config"
LOCK = CONFIGS / "frozen.lock.json"
SCHEMA = "src/extract/schema/proposition.schema.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(cfg_path: Path, root: Path = ROOT) -> dict:
    """What a frozen configuration fixes: its models and the sha256 of every file it reads that shapes the records."""
    c = yaml.safe_load(cfg_path.read_text())
    files = [c["prompt"]["task"], c["prompt"]["rules"], c["prompt"]["examples_header"], c["examples"]["file"], SCHEMA]
    if (c.get("verify") or {}).get("task"):
        files.append(c["verify"]["task"])
    missing = [f for f in files if not (root / f).is_file()]
    if missing:
        raise SystemExit(f"STOP: {cfg_path.name} names missing files {missing}")
    return {"run_id": c["run_id"], "model": c["model"]["id"], "verify_model": (c.get("verify") or {}).get("model"),
            "example_ids": list((c.get("examples") or {}).get("ids") or []),
            "files": {f: _sha(root / f) for f in sorted(set(files))}}


def frozen_configs(configs: Path = CONFIGS) -> list[Path]:
    return sorted(p for p in configs.glob("*.yaml") if (yaml.safe_load(p.read_text()) or {}).get("status") == "frozen")


def check(lock: dict, configs: Path = CONFIGS, root: Path = ROOT) -> list[str]:
    problems = []
    for p in frozen_configs(configs):
        want = lock.get(p.name)
        if want is None:
            problems.append(f"{p.name} is frozen but not in {LOCK.name} (lock it with --add when it is created)")
            continue
        got = fingerprint(p, root)
        for k in ("run_id", "model", "verify_model", "example_ids"):
            if got[k] != want[k]:
                problems.append(f"{p.name}: {k} changed from {want[k]!r} to {got[k]!r}")
        for f, sha in want["files"].items():
            if got["files"].get(f) != sha:
                problems.append(f"{p.name}: {f} changed (frozen sha256 {sha[:12]}, now {str(got['files'].get(f))[:12]})")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--add", action="store_true", help="lock frozen configs not yet in the lock file (existing entries are kept)")
    a = ap.parse_args(argv)
    lock = json.loads(LOCK.read_text()) if LOCK.is_file() else {}
    if a.add:
        new = {p.name: fingerprint(p) for p in frozen_configs() if p.name not in lock}
        LOCK.write_text(json.dumps({**lock, **new}, indent=1, sort_keys=True) + "\n")
        print(f"locked {sorted(new) or 'nothing new'}")
    problems = check(json.loads(LOCK.read_text()) if LOCK.is_file() else {})
    for x in problems:
        print(f"FAIL {x}")
    print(f"{len(frozen_configs())} frozen extraction configs, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
