"""Publish one local directory to gs://claimledger/models/<run_id>/, create-only, and read it back.

    python3 publish_dir.py <local dir> <meta.json> [--execute]

Writes <local dir>/manifest.json: the fields of <meta.json> plus `run_id`, `destination` and, for every file in the directory
(recursively, manifest.json excepted), its sha256 and size. With --execute it stops if anything is stored under the destination
(or the listing fails), uploads every file and the manifest with `gcloud storage cp --no-clobber`, downloads each object again
and compares its sha256 with the local file. Nothing is overwritten or deleted. Same steps as src/predict/publish.py, for
directories that module does not know (the serving tables, M4-15's family bundle).
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

BUCKET = "gs://claimledger/models/"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def gcloud(*args):
    return subprocess.run(["gcloud", "storage", *args], capture_output=True, text=True)


def main():
    d, meta_path = Path(sys.argv[1]), Path(sys.argv[2])
    execute = "--execute" in sys.argv[3:]
    rel = sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file() and p.name != "manifest.json")
    assert rel, f"{d} is empty"
    dest = BUCKET + d.name + "/"
    man = {"run_id": d.name, "destination": dest, **json.loads(meta_path.read_text()),
           "files": {r: {"sha256": sha256(d / r), "bytes": (d / r).stat().st_size} for r in rel}}
    (d / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    if not execute:
        print(json.dumps({"executed": False, **man}, indent=1))
        return 0
    ls = gcloud("ls", dest)
    if ls.returncode == 0 and ls.stdout.strip():
        raise SystemExit(f"{dest} already holds objects; nothing uploaded (create-only)")
    if ls.returncode != 0 and "matched no objects" not in (ls.stderr or ""):
        raise SystemExit(f"cannot list {dest}; nothing uploaded: {(ls.stderr or '').strip()[:300]}")
    for r in rel + ["manifest.json"]:
        res = gcloud("cp", "--no-clobber", str(d / r), dest + r)
        if res.returncode != 0:
            raise SystemExit(f"upload of {r} failed: {(res.stderr or '').strip()[:300]}")
    with tempfile.TemporaryDirectory() as td:
        for r in rel + ["manifest.json"]:
            local = Path(td) / r
            local.parent.mkdir(parents=True, exist_ok=True)
            res = gcloud("cp", dest + r, str(local))
            if res.returncode != 0 or sha256(local) != sha256(d / r):
                raise SystemExit(f"read-back of {dest + r} failed or differs from the local file")
    print(json.dumps({"executed": True, "read_back": "all objects equal to the local files (sha256)",
                      "manifest_sha256": sha256(d / "manifest.json"), **man}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
