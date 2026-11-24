"""Stage D orchestration."""
from __future__ import annotations

import json

import pandas as pd

from . import auditrun, coverage, filings as filings_mod, holds, manifest, qc_checks, seed
from .common import INVENTORY, RunDir, jdump, sha256_file
from .filings import load_scope
from .gates import Gates


def compare_runs(run: RunDir, other_id: str, gates: Gates) -> dict:
    """Re-run determinism: every published table and every text file must be byte-identical to the other run."""
    other = RunDir(other_id)
    res = {}
    ok_all = True
    for name in manifest.PUBLISHED_TABLES + []:
        a, b = run.table(name), other.table(name)
        same = a.exists() and b.exists() and sha256_file(a) == sha256_file(b)
        res[name] = same
        ok_all &= same
    for extra in ("rejects.csv",):
        a, b = run.root / extra, other.root / extra
        res[extra] = a.exists() and b.exists() and sha256_file(a) == sha256_file(b)
        ok_all &= res[extra]
    n_text, n_diff = 0, []
    for p in sorted(run.text.rglob("*.txt")):
        q = other.text / p.relative_to(run.text)
        n_text += 1
        if not q.exists() or sha256_file(p) != sha256_file(q):
            n_diff.append(str(p.relative_to(run.text)))
    res["text_files_compared"] = n_text
    res["text_files_different"] = len(n_diff)
    ok_all &= not n_diff and n_text == sum(1 for _ in other.text.rglob("*.txt"))
    gates.record("D2.rerun_all_table_and_text_hashes_identical", ok_all, "identical", res, detail=f"compared with run {other_id}")
    return res


def stage_qc(run: RunDir, gates: Gates, workers: int = 10, compare_with: str | None = None) -> None:
    exp = qc_checks.expectations()
    scope = load_scope()
    f = pd.read_parquet(run.table("filings"))
    d = pd.read_parquet(run.table("dim_company"))
    fin = pd.read_parquet(run.table("fin_periods"))
    ctx = pd.read_parquet(run.table("filing_context"))
    inventory = [json.loads(line) for line in open(INVENTORY)]
    S: dict = {}
    S["D1"] = qc_checks.d1_reconcile(run, gates, f, inventory, exp)
    S["D2"] = qc_checks.d2_f7_and_pilot(run, gates, f, exp, raw_names={r["name"] for r in inventory if r["name"].startswith("raw/edgar/")})
    S["D3"] = qc_checks.d3_t0(run, gates, f)
    S["D4"] = qc_checks.d4_mdna(run, gates, f, d, exp)
    S["D5"] = qc_checks.d5_8k(run, gates, f, exp)
    S["D6"] = qc_checks.d6_sentences(run, gates, f, exp)
    S["D7"] = qc_checks.d7_xbrl(run, gates, f, d, fin, ctx, exp)
    S["D9"] = qc_checks.d9_known_gaps(run, gates, f, d, fin, exp, scope)
    S["CAPEX"] = qc_checks.capex_gates(run, gates, d, fin)  # ADR-0044 G1, G2
    # ADR-0017 D2: stop on any uncontained failure or on too many holds; otherwise the held companies leave the published run
    gates.raise_if_failed(n_companies=len(set(d.cik) | set(gates.held())))
    S["held_companies"] = holds.remove(run, gates, set(auditrun.current().held))
    if S["held_companies"]:
        f = pd.read_parquet(run.table("filings"))
        d = pd.read_parquet(run.table("dim_company"))
    S["D8"] = coverage.build(run, f, d, S["D3"])
    S["seed"] = seed.build_seed(run, exp["seed_max_sentences"])
    if compare_with:
        S["D2_rerun"] = compare_runs(run, compare_with, gates)
    # input evidence for the manifest: the raw object list the run was built from
    import csv as _csv
    with open(run.qc / "input_raw_objects.csv", "w", newline="") as fh:
        w = _csv.writer(fh)
        w.writerow(["name", "size", "generation", "sha256", "md5", "crc32c", "time_created", "source_type"])
        for r in sorted(inventory, key=lambda r: r["name"]):
            w.writerow([r["name"], r["size"], r["generation"], r["sha256"], r["md5"], r["crc32c"], r["time_created"], r["metadata"].get("source_type")])
    jdump(S, run.qc / "summary.json")
    manifest.build_manifest(run, gates, f, filings_mod.universe_facts(), S)
    print(json.dumps({"gates_failed": [i["gate"] for i in gates.failed()]}, indent=1))
