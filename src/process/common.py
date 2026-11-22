"""Paths, constants and small helpers shared by all stages."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

CODE_VERSION = "process-0.5.0"  # 0.5.0: out-of-range gross-margin periods quarantined, D2.f7 evidence (ADR-0046); 0.4.0: capex columns (ADR-0044)
SEED = 20261002  # the only source of randomness: stratified sampling of the annotation seed set

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "ingest_outputs" / "raw_cache"
AUDIT = REPO / "ingest_outputs" / "audit"
LOCAL_ROOT = REPO / "ingest_outputs" / "processed_local"
UNIVERSE_CSV = REPO / "data" / "universe" / "universe.csv"
UNIVERSE_INGEST_CSV = REPO / "data" / "universe" / "universe_ingest.csv"
D25_CSV = REPO / "data" / "universe" / "d25" / "added.csv"  # the 300 added companies (ADR-0020)
INVENTORY = CACHE / "_inventory_raw.jsonl"

# Raw source types (src/ingest/README.md). The 8-K types are all full submissions whose release text is the EX-99* exhibit:
# Item 2.02, or an earnings release / guidance update filed without Item 2.02 (edgar-v0.4, ADR-0018).
EIGHT_K_TYPES = frozenset({"8-K-2.02", "8-K-earnings", "8-K-guidance"})
SOURCE_TYPES = frozenset({"10-K", "10-Q"}) | EIGHT_K_TYPES


def form_of(md: dict) -> str:
    """SEC form of a raw object: its `form` metadata, else derived from the source type."""
    st = md["source_type"]
    return md.get("form") or ("8-K" if st in EIGHT_K_TYPES else st)


# The six audit tables of the r2 build (ADR-0001). Since ADR-0019 part 2, `process` reads the tables of the audit run of its raw state
# (auditrun.py) instead and no longer reads these copies; they stay in git as history.
AUDIT_FILES = {
    "classification": AUDIT / "c2_published_at_classification.csv",
    "report": AUDIT / "audit_report.md",
    "exhibits_8k": AUDIT / "8k_exhibits.csv",
    "outliers": AUDIT / "d1_outliers_perdoc.csv",
    "f2_sweep": AUDIT / "f2_sweep_results.csv",
    "companyfacts_per_filing": AUDIT / "companyfacts_per_filing.csv",
}


class RunDir:
    """ingest_outputs/processed_local/<run_id>/ : published tables at the top, scratch in _work/."""

    def __init__(self, run_id: str):
        self.run_id = run_id
        self.root = LOCAL_ROOT / run_id
        self.text = self.root / "text"
        self.work = self.root / "_work"
        self.blocks = self.work / "blocks"
        self.qc = self.root / "qc"
        for d in (self.root, self.text, self.work, self.blocks, self.qc):
            d.mkdir(parents=True, exist_ok=True)

    def table(self, name: str) -> Path:
        return self.root / f"{name}.parquet"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def need_inputs() -> None:
    """The universe lists and the raw inventory are inputs we must not regenerate: stop when they are missing.
    The audit run is checked separately (auditrun.load)."""
    missing = [str(p) for p in [UNIVERSE_CSV, D25_CSV, INVENTORY] if not p.exists()]
    if missing:
        raise SystemExit(
            "STOP: required input(s) not found (they are gitignored and not regenerated here):\n  "
            + "\n  ".join(missing)
        )


# ----- block sidecar (scratch, not published) ---------------------------------------------------------------

def save_blocks(path: Path, starts: list[int], kinds: list[str], tids: list[int], docs: list[int], text_len: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        starts=np.asarray(starts, dtype=np.int64),
        kinds=np.asarray([0 if k == "para" else 1 for k in kinds], dtype=np.uint8),
        tids=np.asarray(tids, dtype=np.int32),
        docs=np.asarray(docs, dtype=np.int16),
        text_len=np.asarray([text_len], dtype=np.int64),
    )


def load_blocks(path: Path) -> dict:
    z = np.load(path)
    starts = z["starts"].tolist()
    text_len = int(z["text_len"][0])
    ends = [s - 1 for s in starts[1:]] + [text_len]
    return {
        "starts": starts, "ends": ends,
        "kinds": ["para" if k == 0 else "table" for k in z["kinds"].tolist()],
        "tids": z["tids"].tolist(), "docs": z["docs"].tolist(),
    }


def jdump(obj, path: Path) -> None:
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, default=str))


def write_parquet(df, path: Path) -> None:
    """Deterministic parquet: fixed compression, no index, stable row order is the caller's job."""
    df.to_parquet(path, engine="pyarrow", compression="zstd", index=False)


def write_arrow(table, path: Path) -> None:
    import pyarrow.parquet as pq

    pq.write_table(table, path, compression="zstd")
