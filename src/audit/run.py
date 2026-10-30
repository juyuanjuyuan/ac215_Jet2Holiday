"""Audit stage CLI: from a raw state (a saved inventory or a bucket listing) plus SEC's EDGAR index pages, write the per-filing tables
and the expected counts that src/process checks, for any CIK list. `run` only reads the bucket; `upload` is the one write: the tables
of a run whose gates passed, create-only, to gs://claimledger/audit/<run_id>/ (ADR-0019).

    python -m src.audit.run run --run-id audit_YYYYMMDD_rN [--inventory PATH | --list-bucket] [--ciks all|universe|FILE|CIK,...]
                                [--cache DIR ...] [--download-to DIR] [--offline] [--compare-with DIR]
    python -m src.audit.run upload --run-id audit_YYYYMMDD_rN [--dry-run]
    python -m src.audit.run compare DIR_A DIR_B
    python -m src.audit.run seed-referee --from PATH        # one-time import of the 2026-09-29 audit's index-page readings

Run from the repo root with the stage environment: `uv run --project src/audit python -m src.audit.run ...`. README.md has the
read/write contract.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from . import expect, parse, sec, tables
from .common import (ACCEPTANCE, CLASSIFICATION, CODE_VERSION, COMPANYFACTS, DEFAULT_CACHE, EIGHT_K_TYPES, EXHIBITS, EXPECTATIONS,
                     EXPECTATIONS_TEMPLATE, F2_SWEEP, OUTLIERS, PERIODIC_TYPES, REFEREE_CACHE, REPO, REPORT, RUNS_DIR, TABLES, UNIVERSE_CSV,
                     UPLOAD_PREFIX, code_sha256, jdump, load_config, read_csv, sha256_bytes, sha256_file, write_csv)
from .inventory import BUCKET, PROJECT, RawReader, list_bucket, load_jsonl, raw_digest, resolve_ciks, select, select_index_pages

KEYS = {CLASSIFICATION: "accession", EXHIBITS: "accession", OUTLIERS: "name", F2_SWEEP: "accession", COMPANYFACTS: "accession",
        ACCEPTANCE: "accession"}


# ---------------------------------------------------------------------------------------------- per-object work (worker processes)

def analyze(task: tuple) -> tuple[str, dict]:
    kind, name, path, sha, form, extra = task
    data = Path(path).read_bytes()
    out = {"sha_ok": sha256_bytes(data) == sha}
    if kind == "periodic":
        out.update(parse.periodic(data, form, extra))
    elif kind == "8k":
        out.update(parse.eightk(data))
    elif kind == "index":
        text = data.decode("utf-8", "ignore")
        accepted, filing_date = sec.parse_index(text)
        out.update(page_accepted=accepted, page_filing_date=filing_date, page_has_accession=extra in text)
    else:
        out["rows"] = parse.companyfacts_rows(data, extra)
    return name, out


def analyze_all(tasks: list[tuple], workers: int, log=print) -> dict[str, dict]:
    results = {}
    tasks = sorted(tasks, key=lambda t: -Path(t[2]).stat().st_size)  # big first: better load balance
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(analyze, t) for t in tasks]
        for i, fu in enumerate(as_completed(futs), 1):
            name, out = fu.result()
            results[name] = out
            if i % 500 == 0 or i == len(tasks):
                log(f"  analysed {i}/{len(tasks)} objects ({time.time() - t0:.0f}s)")
    return results


# ---------------------------------------------------------------------------------------------- comparison

def compare_dirs(a: Path, b: Path) -> dict:
    """Per table: byte-identical, or the row-level difference keyed by accession (object name for the outliers)."""
    out = {}
    for name in TABLES + (EXPECTATIONS,):
        pa, pb = a / name, b / name
        if not (pa.exists() and pb.exists()):
            out[name] = {"status": "missing", "in_a": pa.exists(), "in_b": pb.exists()}
            continue
        if pa.read_bytes() == pb.read_bytes():
            out[name] = {"status": "identical", "sha256": sha256_file(pa)}
            continue
        if name == EXPECTATIONS:
            import yaml

            ya, yb = yaml.safe_load(pa.read_text()), yaml.safe_load(pb.read_text())
            out[name] = {"status": "differs", "keys_changed": {k: [ya.get(k), yb.get(k)] for k in sorted(set(ya) | set(yb)) if ya.get(k) != yb.get(k)}}
            continue
        ra, rb = read_csv(pa), read_csv(pb)
        k = KEYS[name]
        da, db = {r[k]: r for r in ra}, {r[k]: r for r in rb}
        common_a = [r[k] for r in ra if r[k] in db]
        common_b = [r[k] for r in rb if r[k] in da]
        out[name] = {"status": "differs", "rows_a": len(ra), "rows_b": len(rb),
                     "header_equal": (list(ra[0]) if ra else None) == (list(rb[0]) if rb else None),
                     "only_in_a": sorted(set(da) - set(db)), "only_in_b": sorted(set(db) - set(da)),
                     "changed": sorted(x for x in set(da) & set(db) if da[x] != db[x]),
                     "common_rows_same_order": common_a == common_b}
    return out


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return f"<outside the repo>/{p.name}"


def _git() -> dict:
    try:
        head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", "src/audit"], capture_output=True, text=True).stdout.strip())
        return {"commit": head, "src_audit_dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "src_audit_dirty": None}


# ---------------------------------------------------------------------------------------------- report

def report_md(run_id: str, m: dict, c2: list[dict], gates: list[dict], changed: dict, comparison: dict | None, tickers: dict[str, str]) -> str:
    cls = Counter((r["source_type"], r["class"]) for r in c2)
    b_ciks = m["t0_classes"]["ciks_class_b"]
    w = [f"# Audit run `{run_id}`", "",
         f"Generated by `src/audit` ({CODE_VERSION}, code `{m['code_sha256'][:12]}`); not edited by hand. The findings of the original raw "
         "audit (F1 to F7, how each table was first established) are in `ingest_outputs/audit/audit_report.md` (2026-09-29).", "",
         "## Raw state", "",
         f"- Inventory: {m['inputs']['inventory']['source']}; raw/edgar* objects {m['inputs']['raw']['objects']:,}, "
         f"digest `{m['inputs']['raw']['digest_sha256_of_name_generation_sha256_size'][:12]}`; fetchers {m['inputs']['raw']['fetchers']}.",
         f"- CIKs audited: {m['inputs']['ciks']['n']} ({m['inputs']['ciks']['spec']}); filings {m['counts']['filings_total']:,} "
         f"by source type {m['filings_by_source_type']}.", "",
         "## t0 classification (`c2_published_at_classification.csv`)", "",
         "| source type | class | filings |", "|---|---|---|"]
    w += [f"| {st} | {c} | {n:,} |" for (st, c), n in sorted(cls.items())]
    mixed = m["t0_classes"]["ciks_mixed"]
    other = m["t0_classes"]["not_a_or_b"]
    w += ["", f"CIKs with at least one class (b) filing, Eastern wall clock labelled `Z` ({len(b_ciks)}): "
          + (", ".join(f"{tickers.get(c, '?')} {c}" for c in b_ciks) or "none")
          + ". The classes describe what SEC's submissions API served on each fetch. Since ADR-0019 they are evidence: t0 is SEC's "
          "acceptance time (the 8-K's SGML header, the 10-K/10-Q's stored filing-index page), and `src/process` compares its t0 with "
          "`t0_acceptance.csv`.",
          "",
          f"CIKs with filings of more than one class ({len(mixed)}): " + (", ".join(f"{tickers.get(c, '?')} {c}" for c in mixed) or "none") + ".",
          "",
          f"Filings that are neither (a) nor (b) ({len(other)}): "
          + ("; ".join(f"{o['ticker']} {o['accession']} {o['source_type']}" for o in other) or "none") + ".", "",
          f"Stored filing-index pages (ingest `edgar-v0.5`, ADR-0019): {m['filing_index_pages']['periodic_with_page']:,} of "
          f"{m['filing_index_pages']['periodic']:,} 10-K/10-Q; gate `stored_filing_index_matches_referee` compares each page with this "
          "stage's own reading of SEC's index page.", "",
          "## Tables", "", "| file | rows | sha256 |", "|---|---|---|"]
    w += [f"| `{k}` | {v['rows']:,} | `{v['sha256'][:16]}` |" for k, v in m["outputs"].items() if "rows" in v]
    w += ["", "## Expected counts (`expectations.yaml`)", "",
          "Derived from this raw state: " + ", ".join(f"`{k}` = {json.dumps(v)}" for k, v in m["counts"].items()) + ".", "",
          ("Changed against the template: " + "; ".join(f"`{k}` {json.dumps(a)} -> {json.dumps(b)}" for k, (a, b) in changed.items()) + "."
           if changed else "Equal to the template (`src/process/config/expectations.yaml`)."), "",
          "## Gates", "", "| gate | passed | expected | actual | detail |", "|---|---|---|---|---|"]
    w += [f"| {g['gate']} | {'yes' if g['passed'] else ('held: ' + ', '.join(g['held']) if g.get('held') else '**NO**')} | {g['expected']} "
          f"| {g['actual']} | {str(g['detail'])[:200]} |" for g in gates]
    if m.get("held_ciks"):
        w += ["", "## Held companies (ADR-0017 D2)", "",
              "Their own filings failed the gates named here. They are left out of every table and count above; `src/process` leaves "
              "their raw objects out too (rejects.csv, reason `held_by_audit`).", "", "| CIK | ticker | gates |", "|---|---|---|"]
        w += [f"| {c} | {h['ticker']} | {', '.join(h['gates'])} |" for c, h in m["held_ciks"].items()]
    if comparison is not None:
        w += ["", f"## Compared with `{m['compared_with']}`", ""]
        for name, c in comparison.items():
            if c["status"] in ("identical", "missing"):
                w.append(f"- `{name}`: {c['status']}")
            elif name == EXPECTATIONS:
                w.append(f"- `{name}`: keys changed {json.dumps(c['keys_changed'])}")
            else:
                w.append(f"- `{name}`: rows {c['rows_a']:,} -> {c['rows_b']:,}; only in the other {len(c['only_in_a'])}, only here "
                         f"{len(c['only_in_b'])}, changed {len(c['changed'])}, common rows in the same order: {c['common_rows_same_order']}")
    return "\n".join(w) + "\n"


# ---------------------------------------------------------------------------------------------- run

def cmd_run(args) -> int:
    cfg = load_config()
    out = Path(args.out_root) / args.run_id
    if out.exists() and any(out.iterdir()) and not args.overwrite:
        raise SystemExit(f"STOP: {out} exists; use a new run id (or --overwrite for a scratch directory)")
    out.mkdir(parents=True, exist_ok=True)

    # 1. raw state
    if args.list_bucket:
        print("listing gs://claimledger/raw/edgar*/ (metadata only)", flush=True)
        records = list_bucket()
        work = out / "_work"  # the listing is large and local: rerun offline with --inventory <run>/_work/inventory_raw.jsonl
        work.mkdir(exist_ok=True)
        with open(work / "inventory_raw.jsonl", "w") as f:
            for r in records:
                f.write(json.dumps(r, sort_keys=True) + "\n")
        inv_source = f"bucket listing of gs://claimledger/{{raw/edgar/, raw/edgar-index/, raw/edgar-xbrl/}} (saved as {_rel(work / 'inventory_raw.jsonl')})"
    else:
        records = load_jsonl(Path(args.inventory))
        inv_source = f"saved inventory {_rel(Path(args.inventory))}"
    raw = raw_digest(records)
    ciks = resolve_ciks(args.ciks, records, UNIVERSE_CSV)
    filings, facts, problems = select(records, ciks)
    pages, page_problems = select_index_pages(records, ciks)
    problems = problems + page_problems
    print(f"raw/edgar* objects {raw['objects']:,} digest {raw['digest_sha256_of_name_generation_sha256_size'][:12]}; "
          f"CIKs {len(ciks)}; filings {len(filings):,}; companyfacts {len(facts)}; filing-index pages {len(pages):,}; unusable {len(problems)}",
          flush=True)

    # 2. bytes: local cache first, then read-only downloads pinned to the listed generation
    caches = [Path(c) for c in (args.cache or [str(DEFAULT_CACHE)])]
    reader = RawReader(caches, None if args.offline else Path(args.download_to or caches[0]))
    need = filings + list(facts.values()) + list(pages.values())
    miss = reader.missing(need)
    if miss:
        print(f"{len(miss)} object(s) not in the cache ({sum(int(r['size']) for r in miss) / 1e6:.1f} MB)", flush=True)
        reader.download(miss)

    # 3. read every object once
    per_cik = tables.periodic_by_cik(filings)
    tasks = []
    for f in filings:
        kind = "8k" if f["source_type"] in EIGHT_K_TYPES else "periodic"
        tasks.append((kind, f["name"], str(reader.local_path(f)), f["sha256"], f["form"], cfg["mdna_naive_span_min_chars"]))
    for cik, r in facts.items():
        tasks.append(("facts", r["name"], str(reader.local_path(r)), r["sha256"], None, per_cik.get(cik, [])))
    for acc, r in pages.items():
        tasks.append(("index", r["name"], str(reader.local_path(r)), r["sha256"], None, acc))
    results = analyze_all(tasks, args.workers)

    # 4. the t0 referee (cache first, then SEC)
    cache = sec.RefereeCache(Path(args.referee_cache))
    n_cached = len(cache.rows)
    lacking = [f for f in filings if cache.get(f["accession"]) is None]
    client = None
    if lacking and not args.offline:
        client = sec.SecClient(os.environ.get("SEC_USER_AGENT", ""), max_rps=min(float(cfg["sec_max_rps"]), 10.0))
        print(f"referee: {len(lacking)} filing(s) not in the cache; reading their EDGAR index pages", flush=True)
    still = cache.fill(filings, client, source=args.run_id)
    if client is not None:
        cache.save()
    referee = {f["accession"]: cache.get(f["accession"]) for f in filings}

    # 5. gates on every filing; a company whose own filings fail a gate is held: left out of the tables and counts (ADR-0017 D2)
    c2_all = tables.classification_rows(filings, results, referee)
    gates = tables.gates(filings, results, referee, c2_all, problems, ciks, facts, pages)
    failed = [g["gate"] for g in gates if not g["passed"] and not g.get("held")]
    held = tables.held_companies(gates)
    tickers_all = {f["cik"]: f["ticker"] for f in filings}
    if held:
        n_co = len({f["cik"] for f in filings})
        share = float(cfg["max_held_share"])
        ok = len(held) <= share * n_co
        gates.append({"gate": "held_companies_within_limit", "passed": ok, "expected": f"at most {share:.0%} of {n_co} companies",
                      "actual": len(held), "detail": "; ".join(f"{tickers_all.get(c, '?')} {c} {'+'.join(g)}" for c, g in held.items())[:600]})
        if not ok:
            failed.append("held_companies_within_limit")
        filings = [f for f in filings if f["cik"] not in held]
        facts = {c: r for c, r in facts.items() if c not in held}
        pages = {a: r for a, r in pages.items() if tables.cik_of_object(r["name"]) not in held}
        names = ", ".join(f"{tickers_all.get(c, '')} {c}" for c in held)
        print(f"held {len(held)} companies (ADR-0017 D2): {names}", flush=True)

    # 6. tables (of the companies that are kept)
    c2 = tables.classification_rows(filings, results, referee) if held else c2_all
    exhibits = tables.exhibit_rows(filings, results)
    outliers = tables.outlier_rows(filings, results)
    tickers = {f["cik"]: f["ticker"] for f in filings}
    tickers.update({cik: (r.get("metadata") or {}).get("ticker") or tickers.get(cik, "") for cik, r in facts.items()})
    cf = tables.companyfacts_rows({cik: results[r["name"]]["rows"] for cik, r in facts.items()}, tickers)
    write_csv(out / CLASSIFICATION, c2, tables.C2_FIELDS)
    write_csv(out / EXHIBITS, exhibits, tables.EXHIBIT_FIELDS)
    write_csv(out / OUTLIERS, outliers, tables.OUTLIER_FIELDS)
    write_csv(out / COMPANYFACTS, cf, tables.COMPANYFACTS_FIELDS)
    write_csv(out / ACCEPTANCE, tables.acceptance_rows(filings, results, referee, c2), tables.ACCEPTANCE_FIELDS)
    carried = {}
    for name, src in cfg["carried"].items():
        shutil.copyfile(REPO / src, out / name)
        carried[name] = {"from": src, "sha256": sha256_file(REPO / src)}

    # 7. expected counts
    counts = tables.derived_counts(filings, results, exhibits, outliers)
    assert set(counts) == set(cfg["derived_expectations"]), "config derived_expectations and tables.derived_counts disagree"
    template = Path(args.expectations_template)
    text, changed = expect.render(template.read_text(), counts)
    (out / EXPECTATIONS).write_text(text)

    # 8. manifest, report
    b_ciks = sorted({f["cik"] for f, r in zip(filings, c2) if r["class"] == tables.CLASS_B})
    classes_by_cik = {}
    for f, r in zip(filings, c2):
        classes_by_cik.setdefault(f["cik"], set()).add(r["class"])
    mixed_ciks = sorted(c for c, v in classes_by_cik.items() if len(v) > 1)
    other = [{"cik": f["cik"], "ticker": f["ticker"], "accession": f["accession"], "source_type": f["source_type"], "class": r["class"]}
             for f, r in zip(filings, c2) if r["class"] not in (tables.CLASS_A, tables.CLASS_B)]
    m = {
        "run_id": args.run_id, "code_version": CODE_VERSION, "code_sha256": code_sha256(), "git": _git(),
        "inputs": {
            "inventory": {"source": inv_source},
            "raw": raw,
            "ciks": {"spec": args.ciks if args.ciks in ("all", "universe") else _rel(Path(args.ciks)) if Path(args.ciks).is_file() else "list",
                     "n": len(ciks), "sha256": sha256_bytes("\n".join(ciks).encode())},
            "referee_cache": {"path": _rel(Path(args.referee_cache)), "rows_before": n_cached, "rows_after": len(cache.rows)},
            "expectations_template": {"path": _rel(template), "sha256": sha256_file(template)},
            "carried": carried,
        },
        "filings_by_source_type": dict(sorted(Counter(f["source_type"] for f in filings).items())),
        "counts": counts,
        "expectations_changed": {k: list(v) for k, v in changed.items()},
        "t0_classes": {"by_class": dict(sorted(Counter(r["class"] for r in c2).items())), "ciks_class_b": b_ciks,
                       "ciks_mixed": mixed_ciks, "not_a_or_b": other},
        "filing_index_pages": {"stored": len(pages), "periodic": sum(f["source_type"] in PERIODIC_TYPES for f in filings),
                               "periodic_with_page": sum(f["source_type"] in PERIODIC_TYPES and f["accession"] in pages for f in filings)},
        "outputs": {name: {"sha256": sha256_file(out / name), "rows": len(read_csv(out / name))} for name in TABLES}
                   | {EXPECTATIONS: {"sha256": sha256_file(out / EXPECTATIONS)}},
        "gates_failed": failed,
        "held_ciks": {c: {"ticker": tickers_all.get(c), "gates": g} for c, g in held.items()},
        "acquisition": {"downloaded": reader.downloaded, "sec_requests": client.n_requests if client else 0,
                        "referee_rows_added": len(cache.rows) - n_cached, "referee_missing": still},
    }
    comparison = None
    if args.compare_with:
        comparison = compare_dirs(Path(args.compare_with), out)
        m["compared_with"] = _rel(Path(args.compare_with))
        jdump(comparison, out / "comparison.json")
    (out / REPORT).write_text(report_md(args.run_id, m, c2, gates, changed, comparison, tickers))
    m["outputs"][REPORT] = {"sha256": sha256_file(out / REPORT)}
    jdump(gates, out / "gates.json")
    jdump(m, out / "manifest.json")

    print(json.dumps({"run": _rel(out), "counts": counts, "expectations_changed": m["expectations_changed"], "t0_classes": m["t0_classes"],
                      "gates_failed": failed, "held_ciks": m["held_ciks"], "acquisition": m["acquisition"]}, indent=1, default=str))
    if comparison is not None:
        print(json.dumps({k: {kk: (len(vv) if isinstance(vv, list) else vv) for kk, vv in v.items()} for k, v in comparison.items()}, indent=1))
    return 1 if failed else 0


def cmd_upload(args, client=None) -> int:
    """Create-only upload of a run's tables and manifest to gs://<bucket>/audit/<run_id>/ (ADR-0019). Refuses a run whose gates failed
    or whose files no longer match its manifest. Writes <run>/upload.json (kept in git) with each object's outcome and generation."""
    out = Path(args.out_root) / args.run_id
    m = json.loads((out / "manifest.json").read_text())
    if m["gates_failed"]:
        raise SystemExit(f"STOP: {args.run_id} failed gates {m['gates_failed']}; nothing is uploaded")
    bad = [n for n in TABLES if sha256_file(out / n) != m["outputs"][n]["sha256"]]
    if bad:
        raise SystemExit(f"STOP: {bad} differ from {args.run_id}/manifest.json; nothing is uploaded")
    if client is None and not args.dry_run:
        from google.cloud import storage  # imported here so the offline tests never need the client

        client = storage.Client(project=PROJECT)
    from google.api_core.exceptions import PreconditionFailed

    bucket = client.bucket(args.bucket) if client is not None else None
    raw_dig = m["inputs"]["raw"]["digest_sha256_of_name_generation_sha256_size"]
    objects = []
    for name in TABLES + ("manifest.json",):
        data = (out / name).read_bytes()
        digest = sha256_bytes(data)
        obj = f"{UPLOAD_PREFIX}{args.run_id}/{name}"
        rec = {"object": obj, "sha256": digest, "bytes": len(data), "outcome": "would_create", "generation": None}
        if not args.dry_run:
            blob = bucket.blob(obj)
            blob.metadata = {"sha256": digest, "run_id": args.run_id, "audit_code_sha256": m["code_sha256"], "raw_digest": raw_dig}
            ctype = "text/csv" if name.endswith(".csv") else "application/json"
            try:
                blob.upload_from_string(data, content_type=ctype, if_generation_match=0)
                rec.update(outcome="created", generation=blob.generation)
            except PreconditionFailed:
                existing = bucket.get_blob(obj)
                same = existing is not None and (existing.metadata or {}).get("sha256") == digest
                rec.update(outcome="exists" if same else "conflict", generation=existing.generation if existing is not None else None)
        objects.append(rec)
        print(f"  {rec['outcome']:12s} gs://{args.bucket}/{obj}", flush=True)
    conflicts = [o["object"] for o in objects if o["outcome"] == "conflict"]
    if not args.dry_run:
        jdump({"run_id": args.run_id, "bucket": args.bucket, "prefix": f"{UPLOAD_PREFIX}{args.run_id}/", "raw_digest": raw_dig,
               "uploaded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "objects": objects}, out / "upload.json")
    if conflicts:
        print(f"STOP: {len(conflicts)} object(s) exist with other content and were not overwritten: {conflicts}", file=sys.stderr)
    return 1 if conflicts else 0


def cmd_compare(args) -> int:
    print(json.dumps(compare_dirs(Path(args.a), Path(args.b)), indent=1))
    return 0


def cmd_seed(args) -> int:
    cache = sec.RefereeCache(Path(args.referee_cache))
    n = sec.seed_from_audit(Path(args.source), cache, source=args.label)
    cache.save()
    print(f"seeded {n} readings; cache rows {len(cache.rows)} -> {_rel(Path(args.referee_cache))}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.audit.run", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="audit a raw state and write the tables and expected counts")
    r.add_argument("--run-id", required=True, help="e.g. audit_20261027_r1; output goes to <out-root>/<run-id>/")
    src_ = r.add_mutually_exclusive_group(required=True)
    src_.add_argument("--inventory", help="saved inventory jsonl (src/process/fetch_raw.py writes ingest_outputs/raw_cache/_inventory_raw.jsonl)")
    src_.add_argument("--list-bucket", action="store_true", help="list gs://claimledger/raw/edgar*/ now (read-only, needs gcloud ADC)")
    r.add_argument("--ciks", default="all", help="all (every CIK under raw/edgar/, default) | universe | FILE | CIK,CIK,...")
    r.add_argument("--cache", action="append", help=f"raw cache root(s) searched in order (default {_rel(DEFAULT_CACHE)})")
    r.add_argument("--download-to", help="where missing objects are downloaded (default: the first --cache)")
    r.add_argument("--offline", action="store_true", help="no bucket and no SEC access: stop if anything is missing")
    r.add_argument("--referee-cache", default=str(REFEREE_CACHE))
    r.add_argument("--expectations-template", default=str(EXPECTATIONS_TEMPLATE))
    r.add_argument("--out-root", default=str(RUNS_DIR))
    r.add_argument("--compare-with", help="a directory with the same files (e.g. ingest_outputs/audit or an earlier run)")
    r.add_argument("--workers", type=int, default=8)
    r.add_argument("--overwrite", action="store_true", help="allow writing into an existing run directory (scratch only)")
    u = sub.add_parser("upload", help="create-only upload of a passed run's tables to gs://claimledger/audit/<run_id>/ (ADR-0019)")
    u.add_argument("--run-id", required=True)
    u.add_argument("--out-root", default=str(RUNS_DIR))
    u.add_argument("--bucket", default=BUCKET)
    u.add_argument("--dry-run", action="store_true", help="check the run and list the objects; no bucket access")
    c = sub.add_parser("compare", help="compare the tables of two directories")
    c.add_argument("a")
    c.add_argument("b")
    s = sub.add_parser("seed-referee", help="import index-page readings from the 2026-09-29 audit's c2_referee_results.csv")
    s.add_argument("--from", dest="source", required=True)
    s.add_argument("--label", default="raw_audit_2026-09-30")
    s.add_argument("--referee-cache", default=str(REFEREE_CACHE))
    args = ap.parse_args(argv)
    return {"run": cmd_run, "upload": cmd_upload, "compare": cmd_compare, "seed-referee": cmd_seed}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
