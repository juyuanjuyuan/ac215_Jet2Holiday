"""Stage B: sentences.parquet, one row per sentence / table row, every in-scope sentence kept (the denominator for the
selection-bias analysis). Rule-based and deterministic.

Scope (task B1): MD&A (10-K/10-Q), the whole press release or 8-K body, and safe-harbor paragraphs wherever they occur.
Out-of-scope filings (in_scope = false, i.e. Altaba after Yahoo's last release) never reach this stage.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from multiprocessing import Pool
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from . import features, sections, segment
from .common import RunDir, load_blocks
from .filings import load_scope
from .gates import Gates, by_cik
from .htmltext import Block

NUM_T = pa.struct([("text", pa.string()), ("value", pa.float64()), ("unit", pa.string()), ("is_range", pa.bool_()),
                   ("low", pa.float64()), ("high", pa.float64()), ("is_band", pa.bool_())])
METRIC_T = pa.struct([("family", pa.string()), ("hits", pa.list_(pa.string()))])
SCHEMA = pa.schema([
    ("sent_id", pa.string()), ("cik", pa.string()), ("accession", pa.string()), ("form", pa.string()),
    ("t0_date", pa.date32()), ("fiscal_year", pa.int16()), ("fiscal_quarter", pa.int8()),
    ("para_id", pa.int32()), ("sent_idx", pa.int16()), ("block_type", pa.string()), ("section", pa.string()),
    ("source_doc", pa.string()), ("is_heading", pa.bool_()), ("heading_text", pa.string()),
    ("char_start", pa.int32()), ("char_end", pa.int32()), ("text", pa.string()), ("n_words", pa.int16()),
    ("fls_cues", pa.list_(pa.string())), ("future_time_cue", pa.list_(pa.string())), ("is_safe_harbor", pa.bool_()),
    ("boilerplate_score", pa.float32()), ("is_candidate_fls", pa.bool_()),
    ("metric_candidates", pa.list_(METRIC_T)), ("in_scope_metric", pa.string()),
    ("direction_cue", pa.string()), ("direction_hits", pa.list_(pa.string())),
    ("numbers", pa.list_(NUM_T)), ("has_quantified_magnitude", pa.bool_()),
    ("horizon_cue_text", pa.string()), ("horizon_kind", pa.string()), ("horizon_quarters_heuristic", pa.int16()),
    ("hedge_cues", pa.list_(pa.string())), ("booster_cues", pa.list_(pa.string())),
    ("n_hedge_hits", pa.int16()), ("n_booster_hits", pa.int16()), ("hedge_proxy", pa.float32()),
    ("conditional_cues", pa.list_(pa.string())), ("is_conditional_heuristic", pa.bool_()),
    ("pre_tier", pa.int8()), ("level_guidance_flag", pa.bool_()),
])
FEATURE_KEYS = [f.name for f in SCHEMA if f.name not in (
    "sent_id", "cik", "accession", "form", "t0_date", "fiscal_year", "fiscal_quarter", "para_id", "sent_idx", "block_type",
    "section", "source_doc", "is_heading", "heading_text", "char_start", "char_end", "text", "n_words")]


def sent_id(cik: str, accession: str, cs: int, ce: int) -> str:
    return hashlib.sha256(f"{cik}|{accession}|{cs}|{ce}".encode()).hexdigest()[:20]


def _rows_for_filing(task: dict) -> dict[str, list]:
    run_root = Path(task["run_root"])
    text = (run_root / task["text_path"]).read_text(encoding="utf-8")
    bl = load_blocks(run_root / "_work" / "blocks" / task["cik"] / f"{task['accession']}.npz")
    blocks = [Block(text[s:e], k, tid, d) for s, e, k, tid, d in zip(bl["starts"], bl["ends"], bl["kinds"], bl["tids"], bl["docs"])]
    infos = sections.classify_blocks(blocks)
    form = task["form"]
    periodic = form in ("10-K", "10-Q")
    ctx = features.Ctx(task["t0_year"], task["period_end"], task["fye_m"], task["start_year_label"])
    doc_types = json.loads(task["source_doc_types"]) if isinstance(task["source_doc_types"], str) else []
    cols: dict[str, list] = {f.name: [] for f in SCHEMA}
    for i, b in enumerate(blocks):
        info = infos[i]
        start = bl["starts"][i]
        if periodic:
            in_mdna = task["mdna_char_start"] <= start < task["mdna_char_end"]
            if not (in_mdna or info.safe):
                continue
            section = "safe_harbor" if info.safe else "mdna"
            source_doc = form
        else:
            if info.safe:
                section = "safe_harbor"
            elif info.outlook:
                section = "press_release_outlook"
            elif task["source_used"] == "body_only":
                section = "body_only"
            else:
                section = "press_release"
            source_doc = doc_types[b.doc] if b.doc < len(doc_types) else task["source_used"]
        spans = [(0, len(b.text))] if b.kind == "table" else segment.split_sentences(b.text)
        btype = "table_row" if b.kind == "table" else "para"
        for j, (a, z) in enumerate(spans):
            s_text = b.text[a:z]
            cs, ce = start + a, start + z
            assert text[cs:ce] == s_text, f"offset mismatch {task['accession']} block {i}"
            f = features.sentence_features(s_text, ctx, info.safe, b.kind == "table")
            cols["sent_id"].append(sent_id(task["cik"], task["accession"], cs, ce))
            cols["cik"].append(task["cik"])
            cols["accession"].append(task["accession"])
            cols["form"].append(form)
            cols["t0_date"].append(task["t0_date"])
            cols["fiscal_year"].append(task["fiscal_year"])
            cols["fiscal_quarter"].append(task["fiscal_quarter"])
            cols["para_id"].append(i)
            cols["sent_idx"].append(j)
            cols["block_type"].append(btype)
            cols["section"].append(section)
            cols["source_doc"].append(source_doc)
            cols["is_heading"].append(info.is_heading)
            cols["heading_text"].append(info.heading_text or None)
            cols["char_start"].append(cs)
            cols["char_end"].append(ce)
            cols["text"].append(s_text)
            cols["n_words"].append(len(s_text.split()))
            for k in FEATURE_KEYS:
                cols[k].append(f[k])
    return cols


def sentences_one(task: dict) -> dict:
    try:
        cols = _rows_for_filing(task)
        table = pa.table(cols, schema=SCHEMA)
        out = Path(task["run_root"]) / "_work" / "sent" / task["cik"]
        out.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, out / f"{task['accession']}.parquet", compression="zstd")
        return {"ok": True, "accession": task["accession"], "n": table.num_rows}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "accession": task["accession"], "reason": f"{type(e).__name__}: {e}"}


def stage_text(run: RunDir, gates: Gates, workers: int = 10) -> None:
    f = pd.read_parquet(run.table("filings"))
    d = pd.read_parquet(run.table("dim_company"))
    fye = dict(zip(d.cik, d.fye_month))
    scope = load_scope()
    start_label = set(scope.get("fiscal_label_start_year", []))
    f = f[f.in_scope].copy()
    tasks = []
    for r in f.itertuples():
        tasks.append({
            "run_root": str(run.root), "cik": r.cik, "accession": r.accession, "form": r.form, "text_path": r.text_path,
            "t0_date": r.t0_date, "t0_year": r.t0_date.year,
            "fiscal_year": None if pd.isna(r.fiscal_year) else int(r.fiscal_year),
            "fiscal_quarter": None if pd.isna(r.fiscal_quarter) else int(r.fiscal_quarter),
            "period_end": r.period_end, "fye_m": None if pd.isna(fye.get(r.cik)) else int(fye[r.cik]),
            "start_year_label": r.cik in start_label, "source_used": r.source_used, "source_doc_types": r.source_doc_types,
            "mdna_char_start": None if pd.isna(r.mdna_char_start) else int(r.mdna_char_start),
            "mdna_char_end": None if pd.isna(r.mdna_char_end) else int(r.mdna_char_end),
            "n_chars": int(r.n_chars),
        })
    tasks.sort(key=lambda t: -t["n_chars"])
    print(f"text: {len(tasks)} in-scope filings", flush=True)
    results = []
    with Pool(workers) as pool:
        for i, r in enumerate(pool.imap_unordered(sentences_one, tasks, chunksize=2), 1):
            results.append(r)
            if i % 500 == 0:
                print(f"  sentences {i}/{len(tasks)}", flush=True)
    bad = [r for r in results if not r["ok"]]
    task_cik = {t["accession"]: t["cik"] for t in tasks}
    gates.record("B1.sentence_stage_errors", not bad, 0, len(bad), detail="; ".join(f"{b['accession']}: {b['reason']}" for b in bad[:5]),
                 held=by_cik((task_cik[b["accession"]], f"{b['accession']}: {b['reason']}") for b in bad))
    gates.raise_if_failed("B1.sentence_stage")
    files = sorted((run.work / "sent").glob("*/*.parquet"), key=lambda p: (p.parent.name, p.name))
    writer = pq.ParquetWriter(run.table("sentences"), SCHEMA, compression="zstd")
    n, pending, pending_rows = 0, [], 0
    for p in files:  # sorted by (cik, accession): the row order of the published table is deterministic
        t = pq.read_table(p, schema=SCHEMA)
        pending.append(t)
        pending_rows += t.num_rows
        n += t.num_rows
        if pending_rows >= 200_000:
            writer.write_table(pa.concat_tables(pending))
            pending, pending_rows = [], 0
    if pending:
        writer.write_table(pa.concat_tables(pending))
    writer.close()
    print(f"sentences={n} from {len(files)} filings", flush=True)
    gates.record("B1.sentences_written", n > 0, ">0", n, kind="evidence")
