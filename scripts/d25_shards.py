"""D25: build the ext_doc_v1_d25 shards, one per person (ADR-0020 item 5; docs/worklog/juyuanjuyuan/1030.md).

    uv run --project src/extract python scripts/d25_shards.py [--config src/extract/config/extraction_d25.yaml] [--force]

Reads the in-scope filings of the config's processed run with the runner's own `filing_meta` (so the in-scope rule is the runner's) and
assigns each one:
- a company of data/extraction/claims_d25.csv -> the shard of its claimant (`shards.assignees` in the config);
- one of the 50 (data/universe/universe_ingest.csv) whose filing is not in ext_doc_v1's data/extraction/shards_v1.json -> the shard of
  FIFTY_HANDLE below (the 61 release-scan 8-Ks of ADR-0018 and the filings accepted after the r2 raw state);
- one of the 50 already extracted by ext_doc_v1 -> no shard.
Writes the config's shards file (same format as shards_v1.json, plus per-company counts and the claimed companies without filings) and one
CSV per shard. Refuses to change an existing assignment unless --force. No draw, no randomness, no runner change.

    uv run --project src/extract python scripts/d25_shards.py --config src/extract/config/extraction_d25b.yaml \
        --only docs/evidence/d25_run/proc_20261030_r2_held_after_pr97.csv

`--only` builds a later run over companies a processed run brought back (`ext_doc_v1_d25b`, M3-02.8): the CIKs of that CSV with
`after_pr97 = recovered`, one shard (`shards.n: 1`), every in-scope filing of theirs that is not in a `--done` shard file (default
shards_v1.json and shards_d25.json). It stops if an in-scope filing outside those files belongs to any other company: that would be a new or
changed filing of a published company, which this run does not extract.

    uv run --project src/extract python scripts/d25_shards.py --config src/extract/config/extraction_inc20261123.yaml --new \
        --done data/extraction/shards_v1.json data/extraction/shards_d25.json data/extraction/shards_d25b.json \
        data/extraction/shards_d25c.json data/extraction/shards_d25d.json

`--new` (M5-04.5, incremental update): every in-scope filing of the config's processed run that is in no `--done` shard file, any
company, one shard. Those are the filings accepted after the earlier runs' raw states; the earlier filings keep their records.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIFTY_HANDLE = "emilyyyliuu"          # ADR-0020 item 5: the 50's not-yet-extracted filings


def assign(meta: dict, claims: dict, fifty: set, done_v1: set, shard_of: dict) -> tuple[dict, list]:
    """meta: accession -> {cik, ...}; claims: cik -> handle; fifty: the 50's CIKs; done_v1: ext_doc_v1 accessions;
    shard_of: handle -> shard number. Returns ({shard: sorted accessions}, [accessions of CIKs in neither list])."""
    shards = {k: [] for k in sorted(set(shard_of.values()))}
    unknown = []
    for acc in sorted(meta):
        cik = meta[acc]["cik"]
        if cik in claims:
            shards[shard_of[claims[cik]]].append(acc)
        elif cik in fifty:
            if acc not in done_v1:
                shards[shard_of[FIFTY_HANDLE]].append(acc)
        else:
            unknown.append(acc)
    return shards, unknown


def assign_rest(meta: dict, targets: set, done: set) -> tuple[list, list]:
    """`--only`: meta: accession -> {cik, ...}; targets: the CIKs to extract; done: accessions of earlier shard files.
    Returns (sorted accessions of target CIKs not done, sorted accessions not done of CIKs outside targets)."""
    todo, outside = [], []
    for acc in sorted(meta):
        if acc not in done:
            (todo if meta[acc]["cik"] in targets else outside).append(acc)
    return todo, outside


def new_filings(meta: dict, done: set) -> list:
    """`--new`: meta: accession -> {cik, ...}; done: accessions of earlier shard files. Returns the sorted accessions not done."""
    return sorted(acc for acc in meta if acc not in done)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=ROOT / "src/extract/config/extraction_d25.yaml")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", type=Path, help="CSV with cik and after_pr97 columns: extract its `recovered` CIKs only (one shard)")
    ap.add_argument("--new", action="store_true", help="every in-scope filing in no --done shard file, one shard (M5-04.5)")
    ap.add_argument("--done", type=Path, nargs="+", default=[ROOT / "data/extraction/shards_v1.json", ROOT / "data/extraction/shards_d25.json"],
                    help="with --only or --new: shard files whose filings are already extracted")
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    from src.extract.run import filing_meta, load_config

    cfg, _ = load_config(a.config)
    meta = filing_meta(cfg)
    import pandas as pd
    f = pd.read_parquet(ROOT / cfg["cache_dir"] / "filings.parquet", columns=["accession", "cik", "form", "t0_date", "fiscal_year", "in_scope"])
    no_fy = [{"accession": r.accession, "cik": r.cik, "form": r.form, "t0_date": str(r.t0_date)}
             for r in f[f.in_scope & f.fiscal_year.isna()].sort_values("accession").itertuples()]   # left out by filing_meta
    claims = {r["cik"]: r["handle"] for r in csv.DictReader(open(ROOT / "data/extraction/claims_d25.csv"))}
    if a.new:
        return new(a, cfg, meta, no_fy)
    if a.only:
        return only(a, cfg, meta, no_fy, claims)
    fifty = {r["cik"].zfill(10) for r in csv.DictReader(open(ROOT / "data/universe/universe_ingest.csv"))}
    v1 = json.loads((ROOT / "data/extraction/shards_v1.json").read_text())
    done_v1 = {acc for accs in v1["shards"].values() for acc in accs}
    shard_of = {h: int(k) for k, h in cfg["shards"]["assignees"].items()}
    if set(claims.values()) | {FIFTY_HANDLE} != set(shard_of) or len(shard_of) != cfg["shards"]["n"]:
        sys.exit(f"STOP: claimants {sorted(set(claims.values()) | {FIFTY_HANDLE})} do not match shards.assignees {sorted(shard_of)}")
    shards, unknown = assign(meta, claims, fifty, done_v1, shard_of)
    if unknown:
        sys.exit(f"STOP: {len(unknown)} in-scope filings of CIKs in neither claims_d25.csv nor the 50, e.g. {unknown[:3]}")
    present = Counter(meta[acc]["cik"] for accs in shards.values() for acc in accs)
    absent = sorted((cik, h) for cik, h in claims.items() if cik not in present)
    res = {"processed_run": cfg["processed_run"], "seed": None, "n": cfg["shards"]["n"], "filings": sum(len(v) for v in shards.values()),
           "rule": "by company: claims_d25.csv -> the claimant's shard; the 50's in-scope filings not in shards_v1.json -> "
                   f"{FIFTY_HANDLE}'s shard (ADR-0020 item 5)",
           "counts": {str(k): dict(Counter(meta[acc]["form"] for acc in v)) for k, v in shards.items()},
           "companies": {str(k): len({meta[acc]["cik"] for acc in v}) for k, v in shards.items()},
           "claimed_without_filings": [{"cik": cik, "handle": h} for cik, h in absent],
           "not_extracted_no_fiscal_year": no_fy,
           "shards": {str(k): v for k, v in shards.items()}}
    write(a, cfg, meta, res, shards)
    if absent:
        print(f"claimed companies without in-scope filings in {cfg['processed_run']}: {len(absent)}, e.g. {absent[:10]}")
    if no_fy:
        print(f"in-scope filings without a fiscal year, not extracted: {len(no_fy)}, e.g. {[r['accession'] for r in no_fy[:5]]}")
    return 0


def only(a, cfg: dict, meta: dict, no_fy: list, claims: dict) -> int:
    targets = {r["cik"].zfill(10) for r in csv.DictReader(open(a.only)) if r["after_pr97"] == "recovered"}
    if cfg["shards"]["n"] != 1 or len(cfg["shards"]["assignees"]) != 1:
        sys.exit("STOP: --only builds one shard; the config needs shards.n 1 and one assignee")
    done = {acc for p in a.done for accs in json.loads(p.read_text())["shards"].values() for acc in accs}
    todo, outside = assign_rest(meta, targets, done)
    if outside:
        sys.exit(f"STOP: {len(outside)} in-scope filings not in {[p.name for p in a.done]} belong to companies outside --only, "
                 f"e.g. {[(acc, meta[acc]['ticker']) for acc in outside[:5]]}")
    already = sorted(acc for acc in done if acc in meta and meta[acc]["cik"] in targets)
    if already:
        sys.exit(f"STOP: {len(already)} filings of --only companies are already in a --done shard file, e.g. {already[:3]}")
    (k,) = [int(x) for x in cfg["shards"]["assignees"]]
    shards = {k: todo}
    present = {meta[acc]["cik"] for acc in todo}
    absent = sorted((cik, claims.get(cik, "")) for cik in targets if cik not in present)
    no_fy = [r for r in no_fy if r["cik"] in targets]
    res = {"processed_run": cfg["processed_run"], "seed": None, "n": 1, "filings": len(todo),
           "rule": f"--only {a.only.name} (after_pr97 = recovered, {len(targets)} CIKs): their in-scope filings not in "
                   f"{', '.join(p.name for p in a.done)}, one shard",
           "done_files": [p.name for p in a.done],
           "counts": {str(k): dict(Counter(meta[acc]["form"] for acc in todo))},
           "companies": {str(k): len(present)},
           "companies_by_cik": dict(sorted(Counter(meta[acc]["cik"] for acc in todo).items())),
           "claimed_without_filings": [{"cik": cik, "handle": h} for cik, h in absent],
           "not_extracted_no_fiscal_year": no_fy,
           "shards": {str(k): todo}}
    write(a, cfg, meta, res, shards)
    if absent:
        print(f"--only companies without in-scope filings in {cfg['processed_run']}: {len(absent)}: {absent}")
    if no_fy:
        print(f"in-scope filings of --only companies without a fiscal year, not extracted: {len(no_fy)}")
    return 0


def new(a, cfg: dict, meta: dict, no_fy: list) -> int:
    if cfg["shards"]["n"] != 1 or len(cfg["shards"]["assignees"]) != 1:
        sys.exit("STOP: --new builds one shard; the config needs shards.n 1 and one assignee")
    files = [json.loads(p.read_text()) for p in a.done]
    done = {acc for d in files for accs in d["shards"].values() for acc in accs}
    listed = {r["accession"] for d in files for r in d.get("not_extracted_no_fiscal_year", [])}
    todo = new_filings(meta, done)
    (k,) = [int(x) for x in cfg["shards"]["assignees"]]
    shards = {k: todo}
    no_fy = [r for r in no_fy if r["accession"] not in listed]   # the new ones; earlier runs list theirs
    res = {"processed_run": cfg["processed_run"], "seed": None, "n": 1, "filings": len(todo),
           "rule": f"--new: in-scope filings in none of {', '.join(p.name for p in a.done)}, one shard (M5-04.5)",
           "done_files": [p.name for p in a.done],
           "counts": {str(k): dict(Counter(meta[acc]["form"] for acc in todo))},
           "companies": {str(k): len({meta[acc]["cik"] for acc in todo})},
           "companies_by_cik": dict(sorted(Counter(meta[acc]["cik"] for acc in todo).items())),
           "not_extracted_no_fiscal_year": no_fy,
           "shards": {str(k): todo}}
    write(a, cfg, meta, res, shards)
    if no_fy:
        print(f"new in-scope filings without a fiscal year, not extracted: {len(no_fy)}")
    return 0


def write(a, cfg: dict, meta: dict, res: dict, shards: dict) -> None:
    p = ROOT / cfg["shards"]["file"]
    if p.exists() and not a.force and json.loads(p.read_text())["shards"] != res["shards"]:
        sys.exit(f"{p} exists with a different assignment; refusing to change it (--force)")
    p.write_text(json.dumps(res, indent=1) + "\n")
    lists = p.with_suffix("")
    lists.mkdir(exist_ok=True)
    for k, v in shards.items():
        rows = sorted((meta[acc] for acc in v), key=lambda m: (m["ticker"], m["t0_date"], m["accession"]))
        with open(lists / f"shard_{k}.csv", "w") as f:
            f.write("accession,ticker,form,t0_date,filing_reports\n")
            for m in rows:
                f.write(f"{m['accession']},{m['ticker']},{m['form']},{m['t0_date']},{m['filing_reports']}\n")
    print(f"{res['filings']} filings -> " + ", ".join(f"shard {k} ({cfg['shards']['assignees'][k]}): {len(v)} filings, "
                                                      f"{res['companies'][str(k)]} companies" for k, v in shards.items()) + f" -> {p}")


if __name__ == "__main__":
    raise SystemExit(main())
