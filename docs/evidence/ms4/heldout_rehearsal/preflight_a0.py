"""Rehearsal (1120 entry, step 4): `heldout preflight` on a candidate directory built from A0's real files, and four refusals.
Run from the repo root: PYTHONPATH=. uv run --project src/eval --frozen python <this> <a0 dir> <scratch dir>
Writes only under <scratch dir> and ingest_outputs/scratch/ (gitignored). Reads no held-out row."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import yaml

from src.eval import heldout

a0, scratch = Path(sys.argv[1]), Path(sys.argv[2])
repo = Path.cwd()
labels = repo / "ingest_outputs/labels/labels_20261106_r1/labels.parquet"
access_log = repo / "ingest_outputs/heldout_access.jsonl"
before = sum(1 for _ in open(access_log))

cand = scratch / "cand_a0"
shutil.rmtree(cand, ignore_errors=True)
shutil.copytree(a0 / "model", cand / "model")
shutil.copy(a0 / "run.json", cand / "run.json")
shutil.copytree(repo / "docs/evidence/ms2/llm_heldout/responses/gpt-oss-120b", cand / "llm")

pdir = repo / "ingest_outputs/scratch/heldout_rehearsal"
pdir.mkdir(parents=True, exist_ok=True)
P = yaml.safe_load(open(repo / "src/eval/config/ms4_heldout.yaml"))


def protocol(label_sha: str, artifacts: dict) -> Path:
    Q = json.loads(json.dumps(P))
    Q["labels"] = {"label_run_id": "labels_20261106_r1", "sha256": label_sha}
    Q["candidates"] = {"a0": {"kind": "quantile_model", "role": "rehearsal: A0 (m304_v0_base_20261108_r1)", "artifacts": artifacts}}
    p = pdir / "ms4_heldout.yaml"
    p.write_text(yaml.safe_dump(Q, sort_keys=False))
    return p


def cli(p: Path, lab: Path, cdir: Path) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-m", "src.eval.heldout", "preflight", "--protocol", str(p), "--candidate", "a0",
                        "--labels", str(lab), "--candidate-dir", str(cdir)], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


label_sha = heldout.sha256(labels)
arts = heldout.dir_hashes(cand)
out = {"label_sha256": label_sha, "artifacts": len(arts)}

# 1. the real candidate: must pass
code, text = cli(protocol(label_sha, arts), labels, cand)
out["ok"] = {"exit": code}
try:
    rec = json.loads(text[text.index("{"):])
    out["ok"]["preflight"] = rec["preflight"]
    out["ok"]["candidate_dir_files"] = len(rec["candidate_dir_sha256"])
except ValueError:
    out["ok"]["text"] = text[-3000:]

# 2. another label file than the protocol pins
other = scratch / "labels_resaved.parquet"
pd.read_parquet(labels).to_parquet(other)
code, text = cli(protocol(label_sha, arts), other, cand)
out["wrong_label_file"] = {"exit": code, "text": text[-400:]}

# 3. the protocol pins another label run than the model was trained on
other_sha = heldout.sha256(other)
code, text = cli(protocol(other_sha, arts), other, cand)
out["model_trained_on_other_labels"] = {"exit": code, "text": text[-400:]}

# 4. a model file changed after it was pinned
bad = scratch / "cand_a0_changed"
shutil.rmtree(bad, ignore_errors=True)
shutil.copytree(cand, bad)
with open(bad / "model/q0.50.txt", "a") as fh:
    fh.write("\n")
code, text = cli(protocol(label_sha, arts), labels, bad)
out["changed_model_file"] = {"exit": code, "text": text[-400:]}

# 5. an extra file in model/ that the protocol does not pin
extra = scratch / "cand_a0_extra"
shutil.rmtree(extra, ignore_errors=True)
shutil.copytree(cand, extra)
(extra / "model/q0.99.txt").write_text("tree\n")
code, text = cli(protocol(label_sha, arts), labels, extra)
out["extra_model_file"] = {"exit": code, "text": text[-400:]}

out["access_log_lines"] = {"before": before, "after": sum(1 for _ in open(access_log))}
print(json.dumps(out, indent=1, default=str))
