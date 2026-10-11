"""M2-04 annotation tools. Run from the repository root:

    uv run --project src/extract python -m src.extract.annotate sample            # writes data/annotation/m2_04_manifest_v1.json (frozen)
    uv run --project src/extract python -m src.extract.annotate export [--roles prompt_example]   # blank sheets for A and B (pilot first)
    uv run --project src/extract python -m src.extract.annotate import --annotator A --file <filled.xlsx>
    uv run --project src/extract python -m src.extract.annotate compare           # adjudication sheet for disagreeing double reads
    uv run --project src/extract python -m src.extract.annotate import --annotator ADJ --file <adjudicated.xlsx>
    uv run --project src/extract python -m src.extract.annotate report [--out docs/evidence/ms2/annotation_report.md]
    uv run --project src/extract python -m src.extract.annotate score --predictions <records.jsonl> --roles final_audit

Local inputs: ingest_outputs/extract_cache/<processed_run>/ (seed file, qc/seed_strata.json, filings.parquet, dim_company.parquet).
Working files: ingest_outputs/annotation_work/ (gitignored). Nothing is uploaded; publication is M2-04.8 and needs the owner's approval.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

from .. import schema
from . import data, report, sample, sheets
from .fields import to_proposition
from .readings import build_readings, first_labels

READ_ROLES = ("prompt_example", "development_audit", "final_audit")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")


def cmd_sample(a) -> int:
    run = data.CACHE / a.processed_run
    out = Path(a.out)
    new = sample.build(run / "annotations" / "seed_v0" / "seed_candidates.jsonl", run / "qc" / "seed_strata.json", a.processed_run)
    text = json.dumps(new, indent=1, sort_keys=True) + "\n"
    if out.exists():
        if out.read_text(encoding="utf-8") == text:
            print(f"unchanged: {out} (byte-identical rerun)")
            return 0
        print(f"refused: {out} exists and differs; the manifest is frozen (write a new version instead)", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}: {len(new['items'])} items, pool {new['pool']}, per annotator {new['readings_per_annotator']}")
    return 0


def cmd_export(a) -> int:
    m = data.load_manifest(Path(a.manifest))
    items = {s: it for s, it in data.items(m).items() if it["role"] in a.roles}
    set_id = f"{m['manifest_id']}_sheets_{_now()}" + ("" if set(a.roles) >= set(READ_ROLES) else "_" + "+".join(a.roles))
    out = Path(a.work) / set_id
    out.mkdir(parents=True)
    rec = {"sheet_set_id": set_id, "roles": a.roles, "manifest_sha256": _sha(Path(a.manifest)), "files": {}}
    for ann in a.annotators:
        rows = sheets.order_for(items, ann, m["seed"])
        x = out / f"annotator_{ann}.xlsx"
        sheets.write_xlsx(x, rows, ann, set_id, rec["manifest_sha256"])
        sheets.write_csv(out / f"annotator_{ann}.csv", rows)
        rec["files"][ann] = {"xlsx": x.name, "rows": len(rows)}
    (out / "sheets.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(f"wrote {out}: " + ", ".join(f"{k} {v['rows']} rows" for k, v in rec["files"].items()))
    return 0


def cmd_import(a) -> int:
    m = data.load_manifest(Path(a.manifest))
    items = data.items(m, with_context=False)
    f = Path(a.file)
    expected = None if a.annotator == "ADJ" else {s for s, it in items.items() if a.annotator in it["readings"] and it["role"] in a.roles}
    readings, errs = build_readings(sheets.read_rows(f), items, a.annotator, expected)
    if errs:
        print(f"{f.name}: {len(errs)} problem(s); nothing written. Fix the sheet and import again:", file=sys.stderr)
        for e in errs[:200]:
            print("  " + e, file=sys.stderr)
        return 1
    out = Path(a.work) / "readings" / f"{a.annotator}.jsonl"
    if out.exists():  # a later sheet (e.g. the audit after the pilot) adds to the earlier readings; a re-imported item is replaced
        old = {r["sent_id"]: r for r in data.read_jsonl(out)}
    else:
        old = {}
    prov = {"annotator": a.annotator, "source_file": f.name, "source_sha256": _sha(f), "imported_at": _now(),
            "manifest_sha256": _sha(Path(a.manifest))}
    old.update({s: {"sent_id": s, "propositions": p, **prov} for s, p in readings.items()})
    data.write_jsonl(out, [old[s] for s in sorted(old)])
    print(f"imported {len(readings)} items from {f.name} -> {out}")
    return 0


def _load_readings(work: Path) -> dict[str, dict]:
    out = {}
    for ann in ("A", "B", "ADJ"):
        p = work / "readings" / f"{ann}.jsonl"
        if p.exists():
            out[ann] = {r["sent_id"]: r["propositions"] for r in data.read_jsonl(p)}
    return out


def cmd_compare(a) -> int:
    m = data.load_manifest(Path(a.manifest))
    items = data.items(m)
    rd = _load_readings(Path(a.work))
    refs, pending = report.references(rd, items)
    rows = []
    for s in pending:
        la, lb = first_labels(rd["A"][s]), first_labels(rd["B"][s])
        diff = "; ".join(f"{k}: A={la[k]} B={lb[k]}" for k in la if la[k] != lb[k])
        rows.append({**items[s], "props": rd["A"][s], "note": f"prefilled with A; differs: {diff}"})
    out = Path(a.work) / f"adjudication_{_now()}.xlsx"
    sheets.write_xlsx(out, rows, "ADJ", "adjudication", _sha(Path(a.manifest)))
    print(f"{len(pending)} double-read item(s) disagree -> {out}")
    return 0


def cmd_report(a) -> int:
    mp = Path(a.manifest)
    m = data.load_manifest(mp)
    items = data.items(m, with_context=False)
    rd = _load_readings(Path(a.work))
    agree = report.agreement(rd, items)
    refs, pending = report.references(rd, items)
    export_id = f"{m['manifest_id']}_refs_{_now()}"
    recs, bad = [], []
    for s, r in refs.items():
        for p in r["propositions"]:
            rec = to_proposition(items[s], p, export_id, r["from"])
            (bad.append((rec["proposition_id"], schema.errors(rec))) if schema.errors(rec) else recs.append(rec))
    data.write_jsonl(Path(a.work) / f"{export_id}.jsonl", recs)
    md = report.markdown(agree, refs, pending, items, _sha(mp))
    md += f"\nSchema v0: {len(recs)} reference records valid, {len(bad)} invalid" + (f" (e.g. {bad[:2]})" if bad else "") + ".\n"
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
        print(f"wrote {a.out}")
    else:
        print(md)
    return 1 if bad else 0


def cmd_score(a) -> int:
    m = data.load_manifest(Path(a.manifest))
    items = data.items(m, with_context=False)
    refs, _ = report.references(_load_readings(Path(a.work)), items)
    preds: dict[str, list[dict]] = {}
    for r in data.read_jsonl(Path(a.predictions)):
        preds.setdefault(r["source"]["sent_id"], []).append(r)
    print(json.dumps(report.score(preds, refs, items, tuple(a.roles)), indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.extract.annotate", description="M2-04 annotation tools")
    ap.add_argument("--manifest", default=str(data.MANIFEST))
    ap.add_argument("--work", default=str(data.WORK))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--processed-run", default="proc_20261002_r2")
    s.add_argument("--out", default=str(data.MANIFEST))
    e = sub.add_parser("export")
    e.add_argument("--annotators", nargs="+", default=["A", "B"])
    e.add_argument("--roles", nargs="+", default=list(READ_ROLES), choices=list(READ_ROLES),
                   help="e.g. --roles prompt_example for the pilot sheet")
    i = sub.add_parser("import")
    i.add_argument("--annotator", required=True, choices=["A", "B", "ADJ"])
    i.add_argument("--file", required=True)
    i.add_argument("--roles", nargs="+", default=list(READ_ROLES), choices=list(READ_ROLES),
                   help="the roles the sheet was exported with (every assigned row of these roles must be present)")
    sub.add_parser("compare")
    r = sub.add_parser("report")
    r.add_argument("--out")
    sc = sub.add_parser("score")
    sc.add_argument("--predictions", required=True)
    sc.add_argument("--roles", nargs="+", default=["final_audit"], choices=list(sample.SIZES))
    a = ap.parse_args(argv)
    return {"sample": cmd_sample, "export": cmd_export, "import": cmd_import, "compare": cmd_compare, "report": cmd_report,
            "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
