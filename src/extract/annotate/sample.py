"""Select the M2-04 annotation rows from the seed set and write the frozen manifest (docs/annotation/label_set.md, section "Roles").

Pool: seed sentences with t0_date before the held-out start (2025-01-01). The held-out rows are never selected or shown.
Roles are accession-disjoint (no filing in two roles) and take at most one sentence per filing. Each role's quota per stratum
(form | section | rule tier) is proportional to the pool. Weights map a row back to the pre-2025 candidate frame:
seed weight (available/quota of its seed stratum) x pool rows / role rows of its stratum.
Deterministic: the same inputs and seed give a byte-identical manifest.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

HELDOUT_START = "2025-01-01"
SIZES = {"prompt_example": 30, "development_audit": 40, "final_audit": 110, "guideline_example": 8}
DOUBLE_FINAL = 40  # final_audit rows read by both annotators (kappa)
SEED = 20261010
MANIFEST_ID = "m2_04_v1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stratum(row: dict) -> str:
    return f"{row['form']}|{row['section']}|t{row['sampling']['pre_tier']}"


def seed_key(row: dict) -> str:
    s = row["sampling"]
    return f"{s['form']}|{s['section']}|{s['in_scope_metric']}|{s['pre_tier']}"


def allocate(total: int, sizes: dict[str, int]) -> dict[str, int]:
    """Largest-remainder split of `total` proportional to `sizes` (ties broken by key)."""
    n = sum(sizes.values())
    raw = {k: total * v / n for k, v in sizes.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[: total - sum(out.values())]:
        out[k] += 1
    return out


def select(rows: list[dict], strata_json: dict, sizes: dict[str, int] = SIZES, seed: int = SEED, double_final: int = DOUBLE_FINAL) -> dict:
    pool = sorted((r for r in rows if r["t0_date"] < HELDOUT_START), key=lambda r: r["sent_id"])
    heldout = len(rows) - len(pool)
    rng = random.Random(seed)
    by_stratum: dict[str, list[dict]] = defaultdict(list)
    for r in pool:
        by_stratum[stratum(r)].append(r)
    for k in sorted(by_stratum):
        rng.shuffle(by_stratum[k])
    pool_counts = {k: len(v) for k, v in sorted(by_stratum.items())}
    used: set[str] = set()
    chosen: dict[str, list[dict]] = {}
    shortfall = {}
    for role, size in sizes.items():
        quota = allocate(size, pool_counts)
        picked = []
        for k in sorted(quota):
            for r in by_stratum[k]:
                if len([p for p in picked if stratum(p) == k]) >= quota[k]:
                    break
                if r["accession"] not in used:
                    picked.append(r)
                    used.add(r["accession"])
        missing = size - len(picked)
        if missing:  # a thin stratum ran out of unused filings: fill from the strata with the most unused rows
            shortfall[role] = missing
            spare = sorted((r for k in sorted(by_stratum) for r in by_stratum[k] if r["accession"] not in used),
                           key=lambda r: (-sum(1 for x in by_stratum[stratum(r)] if x["accession"] not in used), r["sent_id"]))
            for r in spare:
                if len(picked) == size:
                    break
                if r["accession"] not in used:
                    picked.append(r)
                    used.add(r["accession"])
        chosen[role] = sorted(picked, key=lambda r: r["sent_id"])

    seed_w = {k: v["available"] / v["quota"] for k, v in strata_json["strata"].items() if v.get("quota")}
    items = []
    for role, picked in chosen.items():
        role_counts = Counter(stratum(r) for r in picked)
        order = sorted(picked, key=lambda r: hashlib.sha256(f"{seed}|{r['sent_id']}".encode()).hexdigest())
        for i, r in enumerate(order):
            if role == "prompt_example" or (role == "final_audit" and i < double_final):
                readings = ["A", "B"]
            elif role == "guideline_example":
                readings = []
            else:
                k = i - (double_final if role == "final_audit" else 0)
                readings = ["A"] if k % 2 == 0 else ["B"]
            sw = seed_w[seed_key(r)]
            items.append({"sent_id": r["sent_id"], "accession": r["accession"], "cik": r["cik"], "t0_date": r["t0_date"],
                          "role": role, "stratum": stratum(r), "readings": readings, "seed_weight": round(sw, 6),
                          "weight": round(sw * pool_counts[stratum(r)] / role_counts[stratum(r)], 6)})
    items.sort(key=lambda x: (list(sizes).index(x["role"]), x["sent_id"]))
    per_reader = {a: sum(a in x["readings"] for x in items) for a in ("A", "B")}
    return {"pool": {"rule": f"t0_date < {HELDOUT_START}", "rows": len(pool), "accessions": len({r['accession'] for r in pool}),
                     "excluded_heldout_rows": heldout},
            "sizes": sizes, "double_final_audit": double_final, "shortfall_filled_from_other_strata": shortfall,
            "strata": {k: {"pool": n, **{role: sum(1 for r in chosen[role] if stratum(r) == k) for role in sizes}}
                       for k, n in pool_counts.items()},
            "readings_per_annotator": per_reader, "items": items}


def build(seed_file: Path, strata_file: Path, processed_run: str, out: Path | None = None, seed: int = SEED) -> dict:
    rows = [json.loads(line) for line in seed_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    body = select(rows, json.loads(strata_file.read_text()), seed=seed)
    manifest = {"manifest_id": MANIFEST_ID, "seed": seed, "plan": "M2-04 (docs/plans/milestone2/04-extraction-examples-and-audit.md)",
                "inputs": {"processed_run": processed_run, "seed_file": "annotations/seed_v0/seed_candidates.jsonl",
                           "seed_file_sha256": sha256(seed_file), "seed_strata_sha256": sha256(strata_file)},
                **body}
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return manifest
