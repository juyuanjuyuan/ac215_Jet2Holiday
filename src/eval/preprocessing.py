"""M4-02.4: automated checks of the frozen LLM preprocessing (protocol docs/experiments/ms4-heldout-protocol.md, section 9).

    uv run --project src/eval python -m src.eval.preprocessing \\
        --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \\
        --sentences ingest_outputs/processed_gcs/proc_20261104_r1/sentences.parquet \\
        --run-logs 'ingest_outputs/extractions_gcs_runlogs/ext_doc_v1*/shard_*/*.json' --out docs/evidence/ms4/preprocessing

Per extraction run, period (development: t0 before 2025-01-01; heldout_period: from 2025-01-01) and source type:
  schema       records that pass `src/extract/schema.py` (records the extractor rejected are not in the records files, so every
               published record should pass)
  provenance   records whose extractor version, config, prompt, verifier prompt, examples and schema sha256 equal the run's (one value
               per run: the run was frozen)
  grounding    the record's quote (`raw_span`) found in the text of the processed run's sentences of its filing that overlap its
               character range (whitespace and the extractor's quote and dash normalisation `run.NORM` applied); `sentence_missing` when
               the filing or the range has no sentence; and whether the first of those sentences is the record's `sent_id`
  verifier     the verifier's outcome per record (`extractor.parameters.origin`: extracted, kept, fixed, added)
  calls        from the per-filing run logs, when given: filings, chunks, extraction and verifier call attempts, verified chunks, the
               verifier's totals (kept, fixed, dropped, added), rejected propositions, failed filings
  coverage     whether the run logs cover the records: filings with records but no log, logs whose record count differs from the
               records files, logs with no record (a filing in which the extractor found no forward-looking statement)
No number here is an accuracy: no person checked the output (team decision 2026-11-12; ADR-0010 rejected). It reads extraction
records, sentences and run logs only: no label store row and no outcome, so it touches no held-out verdict; and nothing here feeds back
into the extractor, which is frozen.
"""
from __future__ import annotations

import argparse
import glob
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.extract import schema
from src.extract.run import NORM

HELDOUT_START = "2025-01-01"
PROVENANCE = ("version", "config_sha256", "prompt_sha256", "verify_prompt_sha256", "examples_sha256", "schema_sha256")
BATCH = 2000      # filings per sentence read


def period(t0: str) -> str:
    return "heldout_period" if str(t0) >= HELDOUT_START else "development"


def norm(s: str) -> str:
    return " ".join((s or "").translate(NORM).split())


def _provenance(r: dict) -> dict:
    e = r.get("extractor") or {}
    p = e.get("parameters") or {}
    return {"version": e.get("version"), "config_sha256": p.get("config_sha256"), "prompt_sha256": e.get("prompt_sha256"),
            "verify_prompt_sha256": p.get("verify_prompt_sha256"), "examples_sha256": e.get("examples_sha256"),
            "schema_sha256": e.get("schema_sha256")}


def read_records(paths: list[Path]) -> pd.DataFrame:
    """One row per record: run (the records file's directory name), identity, source, quote, schema errors, provenance, origin."""
    rows = []
    for p in paths:
        run = p.parent.name
        with open(p) as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                src = r.get("source") or {}
                errs = schema.errors(r)
                rows.append({"run": run, "file": p.name, "proposition_id": r.get("proposition_id"), "accession": src.get("accession"),
                             "doc_type": src.get("doc_type"), "t0_date": src.get("t0_date"), "sent_id": src.get("sent_id"),
                             "char_start": src.get("char_start"), "char_end": src.get("char_end"), "raw_span": r.get("raw_span"),
                             "schema_ok": not errs, "schema_error": errs[0].split(":", 1)[0] if errs else None,
                             "origin": ((r.get("extractor") or {}).get("parameters") or {}).get("origin"), **_provenance(r)})
    df = pd.DataFrame(rows)
    df["period"] = df.t0_date.map(period)
    return df


def provenance_check(rec: pd.DataFrame) -> tuple[pd.Series, dict]:
    """(per record: provenance equals its run's single value, per run: the distinct values seen). The run's value is the mode; a run with
    more than one value is reported."""
    ok = pd.Series(True, index=rec.index)
    seen = {}
    for run, g in rec.groupby("run"):
        seen[run] = {}
        for c in PROVENANCE:
            vals = g[c].value_counts(dropna=False)
            seen[run][c] = {str(k): int(v) for k, v in vals.items()}
            ok.loc[g.index] &= g[c].eq(vals.index[0]) if pd.notna(vals.index[0]) else g[c].isna()
    return ok, seen


def grounding(rec: pd.DataFrame, sentences_path: Path, batch: int = BATCH) -> pd.DataFrame:
    """Per record: `ground` (grounded | not_found | sentence_missing) and `sent_id_first` (the first overlapping sentence is the
    record's). Sentences are read in batches of filings."""
    out = pd.DataFrame({"ground": "sentence_missing", "sent_id_first": False}, index=rec.index)
    accs = sorted(rec.accession.dropna().unique())
    for i in range(0, len(accs), batch):
        part = accs[i:i + batch]
        s = pq.read_table(sentences_path, columns=["accession", "sent_id", "char_start", "char_end", "text"],
                          filters=[("accession", "in", part)]).to_pandas().sort_values(["accession", "char_start"], kind="mergesort")
        by_acc = {a: (g.char_start.to_numpy(), g.char_end.to_numpy(), g.sent_id.to_numpy(), g.text.to_numpy())
                  for a, g in s.groupby("accession", sort=False)}
        for idx, a, c0, c1, sid, span in rec.loc[rec.accession.isin(part), ["accession", "char_start", "char_end", "sent_id",
                                                                             "raw_span"]].itertuples():
            got = by_acc.get(a)
            if got is None or c0 is None or c1 is None or pd.isna(c0) or pd.isna(c1):
                continue
            st, en, ids, txt = got
            m = (st < c1) & (en > c0)
            if not m.any():
                continue
            out.at[idx, "sent_id_first"] = bool(ids[np.argmax(m)] == sid)
            out.at[idx, "ground"] = "grounded" if norm(span) and norm(span) in norm(" ".join(txt[m])) else "not_found"
    return out


def read_run_logs(paths: list[Path]) -> pd.DataFrame:
    """One row per filing run log (`src/extract/run.py` `process` output)."""
    rows = []
    for p in paths:
        d = json.loads(Path(p).read_text())
        if not isinstance(d, dict) or "chunks" not in d or "meta" not in d:
            continue
        meta, chunks = d["meta"], d.get("chunks") or []
        rt = Counter(d.get("review_totals") or {})
        rows.append({"run": d.get("run_id"), "accession": d.get("accession"), "doc_type": meta.get("form"), "t0_date": meta.get("t0_date"),
                     "status": d.get("status"), "chunks": len(chunks), "extract_calls": sum(len(c.get("attempts") or []) for c in chunks),
                     "verify_calls": sum(len(c.get("verify_attempts") or []) for c in chunks),
                     "verified_chunks": sum(bool(c.get("verified")) for c in chunks), "records": len(d.get("records") or []),
                     "rejected": len(d.get("rejected") or []), "kept": rt.get("kept", 0), "fixed": rt.get("fixed", 0),
                     "dropped": rt.get("dropped", 0), "added": rt.get("added", 0)})
    df = pd.DataFrame(rows, columns=["run", "accession", "doc_type", "t0_date", "status", "chunks", "extract_calls", "verify_calls",
                                     "verified_chunks", "records", "rejected", "kept", "fixed", "dropped", "added"])
    if len(df):
        df = df.drop_duplicates(["run", "accession"], keep="last")
        df["period"] = df.t0_date.map(period)
    else:
        df["period"] = []
    return df


def log_coverage(rec: pd.DataFrame, logs: pd.DataFrame) -> dict:
    """How completely the run logs cover the records: the call counts describe every filing only when nothing is missing."""
    per = rec.groupby(["run", "accession"]).size()
    lg = logs.set_index(["run", "accession"])["records"]
    common = per.index.intersection(lg.index)
    only_logged = lg[lg.index.difference(per.index)]
    return {"filings_with_records": int(len(per)), "filings_logged": int(len(lg)),
            "filings_with_records_without_log": int(len(per.index.difference(lg.index))),
            "logs_with_zero_records": int((lg == 0).sum()),
            "logs_whose_record_count_differs": int((per.loc[common] != lg.loc[common]).sum() + (only_logged != 0).sum()),
            "records": int(per.sum()), "records_in_logs": int(lg.sum())}


GROUP = ["period", "run", "doc_type"]


def summarise(rec: pd.DataFrame, logs: pd.DataFrame) -> pd.DataFrame:
    """One row per (period, run, source type), plus each period's total over runs."""
    r = rec.assign(n=1, grounded=rec.ground.eq("grounded"), not_found=rec.ground.eq("not_found"),
                   sentence_missing=rec.ground.eq("sentence_missing"),
                   **{f"origin_{o}": rec.origin.eq(o) for o in ("extracted", "kept", "fixed", "added")})
    cols = ["n", "schema_ok", "provenance_ok", "grounded", "not_found", "sentence_missing", "sent_id_first",
            "origin_extracted", "origin_kept", "origin_fixed", "origin_added"]
    a = r.groupby(GROUP)[cols].sum().astype(int)
    a.insert(0, "filings_with_records", r.groupby(GROUP).accession.nunique())
    if len(logs):
        lg = logs.assign(failed=logs.status.ne("ok"), filings_logged=1)
        lcols = ["filings_logged", "failed", "chunks", "extract_calls", "verify_calls", "verified_chunks", "rejected", "kept", "fixed",
                 "dropped", "added"]
        b = lg.groupby(GROUP)[lcols].sum().astype(int).add_prefix("log_")
        a = a.join(b, how="outer")
    a = a.reset_index().rename(columns={"n": "records"})
    tot = a.drop(columns=["run", "doc_type"]).groupby("period").sum(min_count=1).reset_index().assign(run="all", doc_type="all")
    out = pd.concat([a, tot[a.columns]], ignore_index=True)
    out["schema_ok_share"] = (out.schema_ok / out.records).round(4)
    out["grounded_share"] = (out.grounded / out.records).round(4)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="src.eval.preprocessing", description=__doc__.splitlines()[0])
    ap.add_argument("--records", nargs="+", required=True, help="records files (globs); the run is the file's directory name")
    ap.add_argument("--sentences", required=True, help="the processed run's sentences.parquet")
    ap.add_argument("--run-logs", nargs="*", default=[], help="per-filing run logs (globs), optional")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    paths = sorted({Path(p) for g in a.records for p in glob.glob(g)})
    if not paths:
        ap.error("no records file matched")
    rec = read_records(paths)
    rec["provenance_ok"], prov = provenance_check(rec)
    rec = rec.join(grounding(rec, Path(a.sentences)))
    logs = read_run_logs(sorted({Path(p) for g in a.run_logs for p in glob.glob(g)}))
    tab = summarise(rec, logs)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tab.to_csv(out / "checks_by_group.csv", index=False)
    bad = rec[~rec.schema_ok | ~rec.provenance_ok | rec.ground.ne("grounded")]
    bad[["run", "period", "doc_type", "proposition_id", "accession", "schema_error", "provenance_ok", "ground", "sent_id_first"]] \
        .sort_values(["run", "proposition_id"]).to_csv(out / "records_not_passing.csv", index=False)
    logged = defaultdict(int)
    for run, n in logs.groupby("run").size().items():
        logged[run] = int(n)
    summary = {
        "inputs": {"records": [str(p) for p in paths], "records_lines": {str(p): sum(1 for line in open(p) if line.strip()) for p in paths},
                   "sentences": a.sentences, "run_logs": int(len(logs)), "run_logs_by_run": dict(logged)},
        "schema_sha256": schema.schema_sha256(), "provenance_values": prov,
        "run_log_coverage": ({per: log_coverage(rec[rec.period == per], logs[logs.period == per]) for per in sorted(rec.period.unique())}
                             if len(logs) else None),
        "totals": tab[tab.run == "all"].set_index("period").drop(columns=["run", "doc_type"]).to_dict(orient="index"),
        "note": "Automated checks only; no number here is an accuracy (no human check, team decision 2026-11-12).",
    }
    (out / "checks.json").write_text(json.dumps(summary, indent=1, default=lambda x: int(x) if isinstance(x, np.integer) else str(x))
                                     + "\n")
    print(json.dumps({"totals": summary["totals"], "run_log_coverage": summary["run_log_coverage"]}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
