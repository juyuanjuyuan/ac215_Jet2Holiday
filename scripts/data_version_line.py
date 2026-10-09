"""Print the `DATA_VERSION` start-up line of a container from data_versions.yaml, and check that file (M2-02.2).

    python scripts/data_version_line.py extract --profile full     # one line for one container
    python scripts/data_version_line.py --all --profile sample      # one line per container in that profile
    python scripts/data_version_line.py --env --profile sample      # DATA_VERSION_<CONTAINER>='...' lines for a compose env file
    python scripts/data_version_line.py --check                     # structural check; exit 1 on problems
    python scripts/data_version_line.py --tree data/sample          # tree sha256 of files (how git-tracked layers are hashed)

The line only reports what data_versions.yaml says; it does not verify the data (versions are recorded, not enforced; plan M2-02).
How M2-01 wires it: the Makefile writes the `--env` output to a file that compose passes to every container, and each entrypoint
echoes its variable first. Containers without Python (the nginx frontend) need nothing but `echo`.
Needs PyYAML: `uv run --with pyyaml python scripts/data_version_line.py ...`.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
DEFAULT_FILE = REPO / "data_versions.yaml"
STATUSES = {"current", "superseded", "stale", "local-only", "not-built", "not-fetched", "planned"}
PROFILES = ("sample", "full")
LAYER_KEYS = ("id", "status", "location", "hash_of", "hash")
CONTAINER_KEYS = ("stage", "entrypoint", "image", "status", "profiles")
HEX64 = re.compile(r"[0-9a-f]{64}")
SHORT = 12


def load(path: Path = DEFAULT_FILE) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def check(d: dict) -> list[str]:
    """Problems with the file's structure; empty list = fine."""
    errs = []
    if d.get("schema") != 1:
        errs.append(f"schema must be 1, got {d.get('schema')!r}")
    layers = d.get("layers") or {}
    containers = d.get("containers") or {}
    if not layers:
        errs.append("no layers")
    if not containers:
        errs.append("no containers")
    for name, layer in layers.items():
        missing = [k for k in LAYER_KEYS if k not in (layer or {})]
        if missing:
            errs.append(f"layer {name}: missing {missing}")
            continue
        if layer["status"] not in STATUSES:
            errs.append(f"layer {name}: status {layer['status']!r} not in {sorted(STATUSES)}")
        h = layer["hash"]
        if h is not None and not HEX64.fullmatch(str(h)):
            errs.append(f"layer {name}: hash is not a 64-character lowercase sha256: {h!r}")
        if layer["status"] in ("current", "stale", "superseded") and h is None:
            errs.append(f"layer {name}: status {layer['status']} needs a hash")
        for r in layer.get("reads") or []:
            if r not in layers:
                errs.append(f"layer {name}: reads unknown layer {r!r}")
    for name, c in containers.items():
        missing = [k for k in CONTAINER_KEYS if k not in (c or {})]
        if missing:
            errs.append(f"container {name}: missing {missing}")
            continue
        if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
            errs.append(f"container {name}: name must be lowercase letters, digits and '-'")
        if not c["profiles"]:
            errs.append(f"container {name}: no profiles")
        for prof, io in (c["profiles"] or {}).items():
            if prof not in PROFILES:
                errs.append(f"container {name}: unknown profile {prof!r}")
            for k in ("reads", "writes"):
                if k not in (io or {}):
                    errs.append(f"container {name}/{prof}: missing {k}")
                    continue
                for layer in io[k]:
                    if layer not in layers:
                        errs.append(f"container {name}/{prof}: {k} unknown layer {layer!r}")
    return errs


def token(name: str, layer: dict) -> str:
    """`processed:proc_20261002_r2@4e2ba10f6d35`. Without a hash: `extractions:ext_20261009_r2(local-only)`, or only the status
    (`sample:not-built`) when there is no id either."""
    if layer.get("hash"):
        return f"{name}:{layer['id']}@{str(layer['hash'])[:SHORT]}"
    if layer.get("id") not in (None, "none"):
        return f"{name}:{layer['id']}({layer['status']})"
    return f"{name}:{layer['status']}"


def line(d: dict, container: str, profile: str) -> str | None:
    """The DATA_VERSION line, or None if the container does not run in that profile."""
    c = d["containers"][container]
    io = (c.get("profiles") or {}).get(profile)
    if io is None:
        return None
    layers = d["layers"]
    reads = ",".join(token(n, layers[n]) for n in io["reads"]) or "-"
    writes = ",".join(token(n, layers[n]) for n in io["writes"]) or "-"
    return f"DATA_VERSION container={container} profile={profile} reads={reads} writes={writes} file_updated={d.get('updated')}"


def env_name(container: str) -> str:
    return "DATA_VERSION_" + container.upper().replace("-", "_")


def tree_sha256(paths: list[Path], root: Path = REPO) -> tuple[str, int]:
    """sha256 over "relative/posix/path<TAB>file sha256<LF>" for every file, sorted by path (directories are walked)."""
    files = []
    for p in paths:
        p = p if p.is_absolute() else root / p
        files += [f for f in p.rglob("*") if f.is_file()] if p.is_dir() else [p]
    rel = sorted({f.resolve().relative_to(root.resolve()).as_posix(): f for f in files}.items())
    h = hashlib.sha256()
    for r, f in rel:
        h.update(f"{r}\t{hashlib.sha256(f.read_bytes()).hexdigest()}\n".encode())
    return h.hexdigest(), len(rel)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="DATA_VERSION line per container from data_versions.yaml (M2-02)")
    ap.add_argument("container", nargs="?")
    ap.add_argument("--profile", choices=PROFILES, default="sample", help="compose profile (default: sample, as in M2-01)")
    ap.add_argument("--file", type=Path, default=DEFAULT_FILE)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true", help="one line per container that runs in the profile")
    g.add_argument("--env", action="store_true", help="DATA_VERSION_<CONTAINER>='<line>' per container in the profile")
    g.add_argument("--check", action="store_true", help="check the file's structure")
    g.add_argument("--tree", nargs="+", type=Path, metavar="PATH", help="print the tree sha256 of these files or directories")
    args = ap.parse_args(argv)

    if args.tree:
        h, n = tree_sha256(args.tree)
        print(f"{h}  ({n} files)")
        return 0
    d = load(args.file)
    errs = check(d)
    if args.check or errs:
        for e in errs:
            print(f"data_versions: {e}", file=sys.stderr)
        if not errs:
            print(f"data_versions ok: {len(d['layers'])} layers, {len(d['containers'])} containers")
        return 1 if errs else 0
    if args.all or args.env:
        for name in d["containers"]:
            s = line(d, name, args.profile)
            if s is not None:
                print(f"{env_name(name)}='{s}'" if args.env else s)
        return 0
    if not args.container:
        ap.error("give a container name, or --all / --env / --check / --tree")
    if args.container not in d["containers"]:
        print(f"unknown container {args.container!r}; known: {', '.join(d['containers'])}", file=sys.stderr)
        return 2
    s = line(d, args.container, args.profile)
    if s is None:
        print(f"container {args.container!r} does not run in profile {args.profile!r}", file=sys.stderr)
        return 2
    print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
