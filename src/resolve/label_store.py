"""Label store (plan tasks M3-01.7 and M3-01.11; schema: ADR-0023, accepted 2026-11-12).

`build` resolves the records of every extraction run against ONE processed run and writes one table: the resolver v0 columns unchanged
(`src/resolve/README.md`), then the label-store columns of ADR-0023. `publish` copies it create-only to gs://claimledger/labels/<id>/ and
reads it back.

    uv run --project src/resolve python -m src.resolve.label_store build --label-run-id labels_20261107_r1 \
        --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 \
        --extraction ext_doc_v1='ingest_outputs/resolve_cache/ext_doc_v1/shard_*.records.jsonl' \
        --extraction ext_doc_v1_d25='ingest_outputs/resolve_cache/ext_doc_v1_d25/shard_*.records.jsonl' \
        --extraction ext_doc_v1_d25b='ingest_outputs/resolve_cache/ext_doc_v1_d25b/shard_*.records.jsonl' \
        --out-dir ingest_outputs/labels
    uv run --project src/resolve python -m src.resolve.label_store publish --dir ingest_outputs/labels/labels_20261107_r1

t0: every record's `source.t0_date` is replaced by the `t0_date` of its accession in the processed run's `filings.parquet` (EDGAR
acceptance time, ADR-0019), so all runs share one t0 rule; the record's own value stays in `t0_record`, `t0_from` says which was used.
"""
from __future__ import annotations

import argparse
import copy
import csv
import glob
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from . import lineage, rule_capex, source_verdicts, tiers, withdrawn
from . import split as splitmod
from .run import git_commit, load_fin, load_records, resolve_all, sha256

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = "label_store_v1"                   # ADR-0023 (the default)
SCHEMAS = {"label_store_v1": "resolve_v0", "label_store_v2": "resolve_v1", "label_store_v3": "resolve_v2",
           "label_store_v4": "resolve_v2", "label_store_v5": "resolve_v3"}   # schema -> rule (ADR-0023, -0034, -0022, -0027, -0042)
# Rule resolve_v2 is resolve_v1 plus withdrawn detection (withdrawn.py), applied after resolve_all. label_store_v4 adds the directional
# verdict of ADR-0027 (tiers.py, its own rule version `dir_rule_version`) next to it.
# Rule resolve_v3 (label_store_v5, ADR-0042) is resolve_v2 plus verdicts from the company's earnings release (source_verdicts.py) on rows
# whose XBRL verdict is indeterminate, applied before the withdrawals; with --non-numeric also M4-13's decided verdicts from later SEC
# filing text or the web (ADR-0042 item 8), applied after the release verdicts and before the withdrawals.
# Rule resolve_v5 (label_store_v5 --capex-rule, ADR-0045) is resolve_v3 with capex claims resolved by rule_capex.py from ADR-0044's capex
# columns with ADR-0045's two-sided predicate; the same columns, so the schema stays label_store_v5. Without the flag a v5 build is
# resolve_v3, byte for byte as before. resolve_v4 (labels_20261120_r6 only) had rule v0's one-sided predicate; rebuild it at b8cd485.
WITH_WITHDRAWALS = ("label_store_v3", "label_store_v4", "label_store_v5")
WITH_V2 = ("label_store_v2", "label_store_v3", "label_store_v4", "label_store_v5")
WITH_DIR = ("label_store_v4", "label_store_v5")
RESOLVER_RULE = {"resolve_v0": "resolve_v0", "resolve_v1": "resolve_v1", "resolve_v2": "resolve_v1", "resolve_v3": "resolve_v1",
                 rule_capex.RULE_VERSION: rule_capex.RULE_VERSION}
BUCKET = "gs://claimledger/labels"
RUN_ID_RE = re.compile(r"^labels_\d{8}_r\d+$")
UNIVERSE_ALL = ROOT / "data/universe/universe_ingest_all.csv"
ORIGINAL_50 = ROOT / "data/universe/universe_ingest.csv"
ADDED_300 = ROOT / "data/universe/d25/added.csv"
HELD_LIST = ROOT / "docs/evidence/d25_run/proc_20261030_r2_held_after_pr97.csv"
CLAIM_KEY = ["cik", "target_label", "quantity", "op", "guided_low", "guided_high"]      # the M2-09 claim identity (resolver summary)
RECORD_COLUMNS = {                                    # copied from the extraction record: the link to the source text, the extractor's fields
    "sent_id": ("source", "sent_id"), "section": ("source", "section"), "char_start": ("source", "char_start"),
    "char_end": ("source", "char_end"), "metric_family": ("metric", "family"), "metric_basis": ("metric", "basis"),
    "direction": ("direction",), "extractor_tier": ("resolvability_tier",), "quarters_ahead": ("target_period", "quarters_ahead"),
}
ADDED_COLUMNS = ["label_run_id", "schema_version", "extraction_run", *RECORD_COLUMNS, "t0_record", "t0_from", "split", "company_group",
                 "inclusion_prob", "claim_key"]
ADDED_COLUMNS_V2 = ["target_value", "base_value", "gm_reason", "verdict_source"] + [c for c in lineage.COLUMNS if c != "proposition_id"]
ADDED_COLUMNS_V3 = list(withdrawn.COLUMNS)
DIR_RESOLVER_COLUMNS = [c for c in tiers.OUT_KEYS if c != "dir_tier"]      # the extractor tier is already `extractor_tier`
ADDED_COLUMNS_V4 = DIR_RESOLVER_COLUMNS + list(withdrawn.DIR_COLUMNS) + ["dir_split"]
ADDED_COLUMNS_V5 = source_verdicts.COLUMNS + source_verdicts.DIR_COLUMNS
VERDICT_SOURCE_XBRL = "xbrl"                          # every verdict of rule v0 / v1 comes from first-reported XBRL facts (ADR-0032)
HELDOUT_MASKED = ("heldout",)                         # published counts show these splits' totals only, never their verdicts (AGENTS.md 6.6)
OUTPUTS = ("labels.parquet", "manifest.json", "counts.md")


def _ciks(path: Path, col: str = "cik") -> list[str]:
    with open(path, newline="") as f:
        return [r[col].strip().zfill(10) for r in csv.DictReader(f)]


def company_tables() -> tuple[dict[str, str], dict[str, float]]:
    """cik -> company group, cik -> inclusion probability (ADR-0020: the 50 are certain, the 300 carry their draw probability)."""
    group, prob = {}, {}
    for c in _ciks(ORIGINAL_50):
        group[c], prob[c] = "original_50", 1.0
    with open(ADDED_300, newline="") as f:
        for r in csv.DictReader(f):
            c = r["cik"].strip().zfill(10)
            group[c], prob[c] = "added_300", float(r["inclusion_prob"])
    return group, prob


def claim_key(row) -> str | None:
    vals = [row[k] for k in CLAIM_KEY]
    if any(v is None or (isinstance(v, float) and pd.isna(v)) for v in vals[:4]):
        return None
    norm = [("" if (v is None or (isinstance(v, float) and pd.isna(v))) else repr(round(float(v), 9)) if isinstance(v, float) else str(v))
            for v in vals]
    return hashlib.sha256("|".join(norm).encode()).hexdigest()[:20]


def _get(rec: dict, path: tuple[str, ...]):
    for k in path:
        rec = rec.get(k) if isinstance(rec, dict) else None
    return rec


def realign_t0(recs: list[dict], filings: pd.DataFrame) -> tuple[list[dict], dict[str, tuple[str, str]], Counter]:
    """Copies of the records with source.t0_date from the processed run; returns (records, pid -> (t0_record, t0_from), counts)."""
    t0_by_acc = {a: pd.Timestamp(t).date().isoformat() for a, t in zip(filings["accession"], filings["t0_date"]) if pd.notna(t)}
    out, meta, n = [], {}, Counter()
    for r in recs:
        r2 = copy.deepcopy(r)
        old = r["source"]["t0_date"]
        new = t0_by_acc.get(r["source"].get("accession"))
        if new is None:
            meta[r["proposition_id"]] = (old, "record")
            n["t0_from_record"] += 1
        else:
            r2["source"]["t0_date"] = new
            meta[r["proposition_id"]] = (old, "processed_run")
            n["t0_changed" if new != old else "t0_same"] += 1
        out.append(r2)
    return out, meta, n


def build(processed_dir: Path, extractions: dict[str, list[Path]], label_run_id: str, out_root: Path,
          processed_run: str | None = None, schema: str = SCHEMA_VERSION, withdrawals: Path | None = None,
          company_release: list[Path] | None = None, non_numeric: list[Path] | None = None, capex_rule: bool = False) -> dict:
    if schema not in SCHEMAS:
        raise SystemExit(f"STOP: unknown schema {schema!r}; one of {sorted(SCHEMAS)}")
    if capex_rule and schema != "label_store_v5":
        raise SystemExit("STOP: --capex-rule (rule resolve_v5, ADR-0045) is an option of label_store_v5 only")
    if isinstance(non_numeric, (str, Path)):                   # one M4-13 run, as before several were allowed
        non_numeric = [Path(non_numeric)]
    rule_version = rule_capex.RULE_VERSION if capex_rule else SCHEMAS[schema]
    if (schema == "label_store_v5") != bool(company_release):
        raise SystemExit("STOP: --company-release (a scored nongaap_pilot run: verdicts and summary.json) is required by label_store_v5 "
                         "and only by it")
    if non_numeric and schema != "label_store_v5":
        raise SystemExit("STOP: --non-numeric (a scored non_numeric_pilot run, M4-13) is an input of label_store_v5 only")
    sources = [source_verdicts.load(p) for p in company_release or []]
    nns = [source_verdicts.load_non_numeric(p) for p in non_numeric or []]
    source_verdicts.check_runs(sources + nns)                 # several runs of one kind: one reader method, no claim in two runs
    if (schema in WITH_WITHDRAWALS) != (withdrawals is not None):
        raise SystemExit(f"STOP: --withdrawals (answers.jsonl of withdrawal_classify.py) is required by {' and '.join(WITH_WITHDRAWALS)} "
                         "and only by them")
    if not RUN_ID_RE.match(label_run_id):
        raise SystemExit(f"STOP: label run id {label_run_id!r} must look like labels_YYYYMMDD_rN")
    out = out_root / label_run_id
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"STOP: {out} already has files; a label run id is used once")
    fin = load_fin(processed_dir)
    if capex_rule and not rule_capex.has_capex_columns(fin):
        raise SystemExit(f"STOP: --capex-rule needs ADR-0044's capex columns in fin_periods ({', '.join(rule_capex.CAPEX_COLUMNS)}); "
                         f"{processed_dir} is a processed run without them")
    dim = pd.read_parquet(processed_dir / "dim_company.parquet")
    filings = pd.read_parquet(processed_dir / "filings.parquet", columns=["accession", "t0_date"])
    manifest_p = processed_dir / "manifest.json"
    if manifest_p.is_file():
        processed_run = json.loads(manifest_p.read_text()).get("run_id")
    elif not processed_run:
        raise SystemExit(f"STOP: {processed_dir} has no manifest.json; pass --processed-run")

    recs, run_of, inputs = [], {}, {}
    for run_id, paths in extractions.items():
        if not paths:
            raise SystemExit(f"STOP: no record files for extraction run {run_id}")
        rr = load_records(paths)
        for r in rr:
            if r["proposition_id"] in run_of:
                raise SystemExit(f"STOP: proposition_id {r['proposition_id']} is in {run_of[r['proposition_id']]} and {run_id}")
            run_of[r["proposition_id"]] = run_id
        recs += rr
        inputs[run_id] = {p.name: sha256(p) for p in paths}
    recs, t0_meta, t0_counts = realign_t0(recs, filings)

    df = resolve_all(recs, fin, dim, rule_version=RESOLVER_RULE[rule_version])   # rule v0 / v1 with its run-time gates (check)
    df.insert(0, "processed_run", processed_run)
    df.insert(1, "rule_version", rule_version)
    v2_extra = [c for c in df.columns if c in ADDED_COLUMNS_V2]   # resolver v1's own columns move after the v1 label-store columns
    v2_values = df[v2_extra].copy()
    df = df.drop(columns=v2_extra)
    resolver_cols = list(df.columns)

    group, prob = company_tables()
    df["label_run_id"] = label_run_id
    df["schema_version"] = schema
    df["extraction_run"] = df["proposition_id"].map(run_of)
    by_pid = {r["proposition_id"]: r for r in recs}
    for col, path in RECORD_COLUMNS.items():
        df[col] = [_get(by_pid[p], path) for p in df["proposition_id"]]
    for col in ("char_start", "char_end", "extractor_tier", "quarters_ahead"):
        df[col] = df[col].astype("Int64")
    df["t0_record"] = df["proposition_id"].map(lambda p: t0_meta[p][0])
    df["t0_from"] = df["proposition_id"].map(lambda p: t0_meta[p][1])
    df["split"] = splitmod.assign_split(df)["split"]
    df["company_group"] = df["cik"].map(group).fillna("other")
    df["inclusion_prob"] = df["cik"].map(prob)
    df["claim_key"] = [claim_key(r) for r in df[CLAIM_KEY].to_dict("records")]
    if schema in WITH_V2:
        for c in v2_extra:
            df[c] = v2_values[c].to_numpy()
        df["verdict_source"] = VERDICT_SOURCE_XBRL
        lin = lineage.build(lineage.records_frame([str(p) for paths in extractions.values() for p in paths]),
                            df.set_index("proposition_id")["t0_date"])
        df = df.merge(lin[lineage.COLUMNS], on="proposition_id", how="left", validate="one_to_one")
    wmeta = dmeta = None
    smeta = []
    if schema == "label_store_v5":
        df = source_verdicts.init(df)
        for v, prov in sources:
            if prov["kind"] == "magnitude":
                df, st = source_verdicts.apply(df, recs, v, prov)
                smeta.append(st)
        for v, prov in nns:                                       # M4-13 (ADR-0042 item 8): after the release, before the withdrawals
            df, st = source_verdicts.apply_non_numeric(df, recs, v, prov)
            smeta.append(st)
        df["split"] = splitmod.assign_split(df)["split"]          # a company_release verdict has its own outcome date
    if schema in WITH_WITHDRAWALS:
        ev = withdrawn.events(withdrawals)
        nn_rows = None                                # M4-13 rows: a withdrawal that names no metric does not reach them (ADR-0035 item 5)
        if schema == "label_store_v5" and nns:
            nn_rows = df["source_run"].isin([p["run_id"] for _, p in nns]) & df["verdict_source"].isin(source_verdicts.NON_NUMERIC_SOURCES)
        df = withdrawn.apply(df, ev, non_numeric=nn_rows)   # also recomputes `split` (a withdrawn claim's outcome date is its withdrawal date)
        withdrawn.check(df)
        wmeta = withdrawal_meta(df, ev, withdrawals)
    if schema in WITH_DIR:
        def before_withdrawal(d: pd.DataFrame) -> pd.DataFrame:
            for v, prov in sources:
                if prov["kind"] == "direction":
                    d, st = source_verdicts.apply(d, recs, v, prov)
                    smeta.append(st)
            return d
        df = add_directional(df, recs, processed_dir, ev, before_withdrawal)
        dmeta = directional_meta(df)
    if schema == "label_store_v5":
        df = df[[c for c in df.columns if c not in ADDED_COLUMNS_V5] + ADDED_COLUMNS_V5]
    gates(df, resolver_cols, schema, tuple(s["run_id"] for s in smeta if s["kind"] == source_verdicts.NON_NUMERIC))

    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / "labels.parquet", index=False)
    manifest = make_manifest(df, label_run_id, processed_run, processed_dir, inputs, t0_counts, resolver_cols, schema, rule_version)
    if wmeta is not None:
        manifest["withdrawals"] = wmeta
    if dmeta is not None:
        manifest["directional"] = dmeta
    if smeta:
        manifest["sources"] = source_meta(df, smeta)
    if capex_rule:
        manifest["capex"] = capex_meta(df)
    manifest["outputs"] = {"labels.parquet": sha256(out / "labels.parquet")}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True, default=str) + "\n")
    (out / "counts.md").write_text(counts_md(df, manifest))
    return manifest


def gates(df: pd.DataFrame, resolver_cols: list[str], schema: str = SCHEMA_VERSION, non_numeric_runs: tuple[str, ...] = ()) -> None:
    added = ADDED_COLUMNS + (ADDED_COLUMNS_V2 if schema in WITH_V2 else []) + (
        ADDED_COLUMNS_V3 if schema in WITH_WITHDRAWALS else []) + (ADDED_COLUMNS_V4 if schema in WITH_DIR else []) + (
        ADDED_COLUMNS_V5 if schema == "label_store_v5" else [])
    assert list(df.columns) == resolver_cols + added, "label store columns out of order"
    if schema == "label_store_v2":
        assert df["verdict_source"].eq(VERDICT_SOURCE_XBRL).all()
    if schema in WITH_WITHDRAWALS:
        w = df["verdict"].eq("withdrawn")
        nn = df["source_run"].isin(non_numeric_runs) & df["verdict_source"].isin(source_verdicts.NON_NUMERIC_SOURCES) if non_numeric_runs \
            else False                                                      # M4-13's verdicts (label_store_v5 --non-numeric)
        assert (df["verdict_source"].isin([VERDICT_SOURCE_XBRL] + ([source_verdicts.SOURCE] if schema == "label_store_v5" else []))
                | nn)[~w].all()
        assert df.loc[w, "verdict_source"].eq(withdrawn.VERDICT_SOURCE).all()
        assert df["withdrawal_checked"].all()
    if schema in WITH_V2:
        assert df["claim_id"].notna().all(), "a row without a claim_id (lineage join)"
    if schema == "label_store_v5":
        source_verdicts.check(df, non_numeric_runs)
    if schema in WITH_DIR:
        assert df["dir_verdict"].isin(["fulfilled", "not_fulfilled", "withdrawn", "indeterminate"]).all()
        assert df["dir_split"].isin(splitmod.SPLITS).all()
        assert (df["dir_rule_version"] == tiers.DIR_RULE_VERSION).all()
    assert df["proposition_id"].is_unique, "a proposition_id repeats"
    assert df["extraction_run"].notna().all() and df["split"].isin(splitmod.SPLITS).all()
    assert df["t0_from"].isin(["processed_run", "record"]).all()
    ip = df.loc[df["company_group"] != "other", "inclusion_prob"]
    assert ip.between(0, 1).all(), "an inclusion probability outside [0, 1]"


def coverage(df: pd.DataFrame) -> dict:
    universe = set(_ciks(UNIVERSE_ALL))
    held = {}
    if HELD_LIST.is_file():
        with open(HELD_LIST, newline="") as f:
            held = {r["cik"].strip().zfill(10): r["after_pr97"] for r in csv.DictReader(f)}
    with_rows = set(df["cik"])
    scored = set(df.loc[df["verdict"].isin(["fulfilled", "not_fulfilled"]), "cik"])
    missing = sorted(universe - with_rows)
    return {
        "universe": len(universe),
        "companies_with_rows": len(with_rows & universe),
        "companies_with_scored_rows": len(scored & universe),
        "companies_without_rows": len(missing),
        "without_rows_still_held": sorted(c for c in missing if held.get(c) == "still_held"),
        "without_rows_other": sorted(c for c in missing if held.get(c) != "still_held"),
        "rows_outside_universe": int((~df["cik"].isin(universe)).sum()),
    }


def public_counts(df: pd.DataFrame) -> dict[str, dict[str, int | None]]:
    """Rows per split and verdict; for held-out rows only the total (their verdict mix stays unseen until the final evaluation)."""
    t = splitmod.split_counts(df)
    out = {}
    for s, row in t.iterrows():
        out[s] = {v: (None if s in HELDOUT_MASKED and v != "total" else int(n)) for v, n in row.items()}
    return out


def code_dirty() -> bool | None:
    r = subprocess.run(["git", "status", "--porcelain", "--", "src"], capture_output=True, text=True, cwd=ROOT)
    return bool(r.stdout.strip()) if r.returncode == 0 else None


def make_manifest(df, label_run_id, processed_run, processed_dir, inputs, t0_counts, resolver_cols, schema: str = SCHEMA_VERSION,
                  rule_version: str | None = None) -> dict:
    scored = df[df["verdict"].isin(["fulfilled", "not_fulfilled"])]
    m = {
        "label_run_id": label_run_id,
        "schema_version": schema,
        "rule_version": rule_version or SCHEMAS[schema],
        "code_commit": git_commit(),
        "code_dirty": code_dirty(),
        "processed_run": processed_run,
        "processed_inputs": {f: sha256(processed_dir / f) for f in ("fin_periods.parquet", "dim_company.parquet", "filings.parquet")},
        "extraction_inputs": inputs,
        "rows": len(df),
        "rows_by_extraction_run": dict(sorted(Counter(df["extraction_run"]).items())),
        "verdicts_outside_heldout": dict(sorted(Counter(df.loc[~df["split"].isin(HELDOUT_MASKED), "verdict"]).items())),
        "scored_rows": len(scored),
        "scored_distinct_claims": int(scored["claim_key"].nunique()),
        "split_by_verdict": public_counts(df),
        "scored_by_split_and_group": {f"{s}|{g}": int(n) for (s, g), n in sorted(Counter(zip(scored["split"], scored["company_group"])).items())},
        "t0": dict(sorted(t0_counts.items())),
        "coverage": coverage(df),
        "columns": {"resolver_v0": resolver_cols, "added": ADDED_COLUMNS},
    }
    if schema in WITH_V2:
        m["columns"]["added_v2"] = ADDED_COLUMNS_V2
        out = ~df["split"].isin(HELDOUT_MASKED)
        m["scored_rows_by_family_outside_heldout"] = dict(sorted(Counter(scored.loc[out.loc[scored.index], "metric_family"]).items()))
        m["scored_rows_heldout_total"] = int((~out.loc[scored.index]).sum())
        m["lineages"] = int(df["lineage_id"].nunique())
        m["in_filing_duplicates"] = int(df["duplicate_of"].notna().sum())
    if schema in WITH_WITHDRAWALS:
        m["columns"]["added_v3"] = ADDED_COLUMNS_V3
    if schema in WITH_DIR:
        m["columns"]["added_v4"] = ADDED_COLUMNS_V4
    if schema == "label_store_v5":
        m["columns"]["added_v5"] = ADDED_COLUMNS_V5
    return m


def add_directional(df: pd.DataFrame, recs: list[dict], processed_dir: Path, ev: pd.DataFrame, before_withdrawal=None) -> pd.DataFrame:
    """The directional verdict of ADR-0027 for every row (tiers.resolve_direction on the records with the label store's t0), then
    `before_withdrawal` (label_store_v5: the direction-only company_release verdicts), then the withdrawals of ADR-0022 on it, then
    `dir_split` from the directional outcome date (split.py)."""
    ctx = tiers.load_ctx(processed_dir)
    d = pd.DataFrame([tiers.resolve_direction(r, ctx) for r in recs])
    d["t0_date"] = d["proposition_id"].map(df.set_index("proposition_id")["t0_date"])
    tiers.check(d)
    d = d.drop(columns=["dir_tier", "t0_date"])
    out = df.merge(d, on="proposition_id", how="left", validate="one_to_one")
    if before_withdrawal is not None:
        out = before_withdrawal(out)
    out = withdrawn.apply(out, ev, withdrawn.DIRECTIONAL)
    withdrawn.check(out, withdrawn.DIRECTIONAL)
    out["dir_split"] = splitmod.assign_split(out, resolved_col="dir_resolved_at", reason_col="dir_reason")["split"]
    return out


def source_meta(df: pd.DataFrame, stats: list[dict]) -> dict:
    """Verdicts by source for the manifest (ADR-0032: rates are reported per source). Development rows only by verdict; the held-out
    rows of a non-XBRL source are none (`source_verdicts.check`). An M4-13 run also gets its rows by final split (purged: evidence
    from 2025)."""
    for st in stats:
        if st["kind"] == source_verdicts.NON_NUMERIC:
            st["rows_by_split"] = dict(sorted(Counter(df.loc[df["source_run"].eq(st["run_id"]), "split"]).items()))
    dev, ddev = df[df["split"] == "development"], df[df["dir_split"] == "development"]
    by = lambda d, s, v: {f"{a}|{b}": int(n) for (a, b), n in sorted(Counter(zip(d[s], d[v])).items())}
    return {"runs": stats, "development_by_source_and_verdict": by(dev, "verdict_source", "verdict"),
            "development_by_dir_source_and_dir_verdict": by(ddev, "dir_verdict_source", "dir_verdict"),
            "rows_by_source": dict(sorted(Counter(df["verdict_source"]).items())),
            "rows_by_dir_source": dict(sorted(Counter(df["dir_verdict_source"]).items()))}


def capex_meta(df: pd.DataFrame) -> dict:
    """Capex counts for the manifest (rule resolve_v5, ADR-0045): rows by split (totals only); on development rows the verdicts by
    source, and the XBRL rows' scored quantities and indeterminate reasons (what rule_capex decided)."""
    c = df[df["metric_family"] == rule_capex.FAMILY]
    dev = c[c["split"] == "development"]
    xbrl = dev[dev["verdict_source"] == VERDICT_SOURCE_XBRL]
    scored = xbrl[xbrl["verdict"].isin(["fulfilled", "not_fulfilled"])]
    count = lambda *cols: dict(sorted(Counter("|".join(str(x) for x in t) for t in zip(*cols)).items()))
    return {"rule_version": rule_capex.RULE_VERSION, "rows": int(len(c)), "rows_by_split": count(c["split"]),
            "development_by_source_and_verdict": count(dev["verdict_source"], dev["verdict"]),
            "development_xbrl_scored_by_quantity_and_verdict": count(scored["quantity"], scored["verdict"]),
            "development_xbrl_indeterminate_by_reason": count(xbrl.loc[xbrl["verdict"] == "indeterminate", "reason"])}


def directional_meta(df: pd.DataFrame) -> dict:
    """Directional counts for the manifest. Verdict mixes on development rows only (by `dir_split`), as the ladder of ADR-0027 item 6;
    other splits by row count only."""
    dev = df[df["dir_split"] == "development"]
    by = lambda col: {f"tier_{int(t)}|{v}": int(n) for (t, v), n in sorted(Counter(zip(dev["extractor_tier"].fillna(-1), dev[col])).items())
                      if v != "indeterminate"}
    return {
        "dir_rule_version": tiers.DIR_RULE_VERSION, "flat_band_pct": tiers.FLAT_BAND_PCT, "window_quarters": tiers.WINDOW_QUARTERS,
        "rows_by_dir_split": dict(sorted(Counter(df["dir_split"]).items())),
        "development_by_tier_and_dir_verdict": by("dir_verdict"),
        "development_by_tier_and_dir_verdict_without_withdrawal": by("dir_verdict_without_withdrawal"),
        "dir_scored_rows_outside_heldout": int((df["dir_verdict"].isin(["fulfilled", "not_fulfilled"]) & (df["dir_split"] != "heldout")).sum()),
        "dir_withdrawn_rows_outside_heldout": int(((df["dir_verdict"] == "withdrawn") & (df["dir_split"] != "heldout")).sum()),
        "dir_split_differs_from_split": int((df["dir_split"] != df["split"]).sum()),
    }


def withdrawal_meta(df: pd.DataFrame, ev: pd.DataFrame, answers: Path) -> dict:
    """Withdrawal provenance and counts for the manifest; held-out rows are counted in total only."""
    a = withdrawn.load_answers(answers)
    prov = {k: sorted(set(a[k])) for k in ("run_id", "model", "effort", "config_sha256", "prompt_sha256", "schema_sha256") if k in a}
    w = df[df["verdict"] == "withdrawn"]
    out = ~w["split"].isin(HELDOUT_MASKED)
    return {
        "answers_sha256": sha256(Path(answers)), "classifier": prov, "answers": int(len(a)),
        "answers_by_status": dict(sorted(Counter(a["status"]).items())) if len(a) else {},
        "events": int(len(ev)), "event_companies": int(ev["cik"].nunique()) if len(ev) else 0,
        "events_by_year": dict(sorted(Counter(str(d)[:4] for d in ev["withdrawn_at"]).items())),
        "events_by_period_scope": dict(sorted(Counter(ev["period_scope"]).items())),
        "events_naming_no_metric": int(ev["metric_scope"].map(lambda m: "all" in m).sum()) if len(ev) else 0,
        "withdrawn_rows_outside_heldout": int(out.sum()),       # held-out withdrawn rows are not counted (a verdict count, AGENTS.md 6.6)
        "withdrawn_outside_heldout_by_family": dict(sorted(Counter(w.loc[out, "metric_family"]).items())),
        "withdrawn_outside_heldout_by_verdict_before": dict(sorted(Counter(w.loc[out, "verdict_without_withdrawal"]).items())),
        "withdrawn_outside_heldout_by_split": dict(sorted(Counter(w.loc[out, "split"]).items())),
    }


def counts_md(df: pd.DataFrame, m: dict) -> str:
    t = m["split_by_verdict"]
    cols = list(next(iter(t.values())))
    lines = [f"# Label store `{m['label_run_id']}`", "",
             f"Processed run `{m['processed_run']}`, rule `{m['rule_version']}`, schema `{m['schema_version']}`, code `{m['code_commit']}`"
             f"{' (uncommitted changes under src/)' if m['code_dirty'] else ''}.",
             f"Rows {m['rows']:,}; scored {m['scored_rows']:,} ({m['scored_distinct_claims']:,} distinct claims). t0: {m['t0']}.", "",
             "## Rows by split and verdict", "", "Held-out rows: total only; their verdicts are read only by the final evaluation (AGENTS.md 6.6).", "",
             "| split | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    lines += [f"| {s} | " + " | ".join("-" if row[c] is None else str(row[c]) for c in cols) + " |" for s, row in t.items()]
    lines += ["", "## Scored rows by split and company group (ADR-0020 reporting columns)", "", "| split | company group | scored rows |", "|---|---|---|"]
    lines += [f"| {k.split('|')[0]} | {k.split('|')[1]} | {v} |" for k, v in m["scored_by_split_and_group"].items()]
    lines += ["", "## Rows by extraction run", "", "| run | rows |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in m["rows_by_extraction_run"].items()]
    c = m["coverage"]
    lines += ["", "## Coverage", "", f"- universe {c['universe']}; companies with rows {c['companies_with_rows']}, with scored rows "
              f"{c['companies_with_scored_rows']}; without rows {c['companies_without_rows']} ({len(c['without_rows_still_held'])} still held "
              f"by the processed run's gates, {len(c['without_rows_other'])} other); rows outside the universe {c['rows_outside_universe']}.", ""]
    w = m.get("withdrawals")
    if w:
        lines += ["## Withdrawals (ADR-0022; counted as not fulfilled downstream, ADR-0035)", "",
                  f"- classifier answers {w['answers']} ({w['answers_by_status']}); withdrawal events {w['events']} in {w['event_companies']} "
                  f"companies, by year {w['events_by_year']}, by period scope {w['events_by_period_scope']}, naming no metric {w['events_naming_no_metric']}",
                  f"- withdrawn rows outside held-out {w['withdrawn_rows_outside_heldout']} (held-out rows not counted); "
                  f"by family {w['withdrawn_outside_heldout_by_family']}; verdict before the withdrawal {w['withdrawn_outside_heldout_by_verdict_before']}; "
                  f"by split {w['withdrawn_outside_heldout_by_split']}", ""]
    s = m.get("sources")
    if s:
        lines += ["## Verdict sources (ADR-0032, ADR-0042; development rows)", "",
                  f"- main verdict by source: {s['development_by_source_and_verdict']}",
                  f"- directional verdict by source: {s['development_by_dir_source_and_dir_verdict']}"]
        lines += [f"- run `{r['run_id']}` ({r['kind']}, {r['file']} sha256 {r['file_sha256'][:12]}): {r['claims']} claims, {r['rows']} rows "
                  f"({r['rows_other_mentions']} other mentions of the same claims), {r['rows_by_verdict']}" if r["kind"] != source_verdicts.NON_NUMERIC
                  else f"- run `{r['run_id']}` ({r['kind']}, M4-13, {r['file']} sha256 {r['file_sha256'][:12]}): {r['statements']} statements "
                       f"{r['statements_by_verdict']}; the {r['decided_statements']} decided ones set {r['rows']} rows ({r['rows_other_mentions']} "
                       f"other mentions), by verdict {r['rows_by_verdict']}, by source {r['rows_by_verdict_source']}, by split "
                       f"{r['rows_by_split']}; indeterminate, open and unscorable statements leave the XBRL verdict" for r in s["runs"]]
        lines += [""]
    c = m.get("capex")
    if c:
        lines += [f"## Capex (rule `{c['rule_version']}`, ADR-0045)", "",
                  f"- capex rows {c['rows']:,}, by split {c['rows_by_split']} (held-out: total only)",
                  f"- development rows by source and verdict: {c['development_by_source_and_verdict']}",
                  f"- development XBRL rows scored, by quantity and verdict: {c['development_xbrl_scored_by_quantity_and_verdict']}",
                  f"- development XBRL rows indeterminate, by reason: {c['development_xbrl_indeterminate_by_reason']}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- publish (create-only)

def _gcloud(args: list[str], runner=subprocess.run) -> subprocess.CompletedProcess:
    return runner(["gcloud", "storage", *args], capture_output=True, text=True)


def publish(local_dir: Path, runner=subprocess.run, bucket: str = BUCKET) -> dict:
    label_run_id = local_dir.name
    if not RUN_ID_RE.match(label_run_id):
        raise SystemExit(f"STOP: {local_dir} is not a label run folder (labels_YYYYMMDD_rN)")
    manifest = json.loads((local_dir / "manifest.json").read_text())
    if sha256(local_dir / "labels.parquet") != manifest["outputs"]["labels.parquet"]:
        raise SystemExit("STOP: labels.parquet does not match its manifest")
    dest = f"{bucket}/{label_run_id}/"
    ls = _gcloud(["ls", dest], runner)
    if ls.returncode == 0 and ls.stdout.strip():
        raise SystemExit(f"STOP: {dest} already has objects; labels are create-only (a new run id for a new build)")
    if ls.returncode != 0 and "matched no objects" not in (ls.stderr + ls.stdout) and "not found" not in (ls.stderr + ls.stdout).lower():
        raise SystemExit(f"STOP: cannot list {dest}: {ls.stderr.strip()[:300]} (gcloud auth? AGENTS.md section 3)")
    for name in OUTPUTS:
        r = _gcloud(["cp", "--no-clobber", str(local_dir / name), dest + name], runner)
        if r.returncode != 0:
            raise SystemExit(f"STOP: upload of {name} failed: {r.stderr.strip()[:300]}")
    listed = _gcloud(["ls", dest], runner)
    names = sorted(Path(x.strip()).name for x in listed.stdout.splitlines() if x.strip())
    back = runner(["gcloud", "storage", "cat", dest + "labels.parquet"], capture_output=True)
    got = hashlib.sha256(back.stdout).hexdigest() if back.returncode == 0 else None
    if names != sorted(OUTPUTS) or got != manifest["outputs"]["labels.parquet"]:
        raise SystemExit(f"STOP: read-back check failed: listed {names}, labels sha256 {got}")
    return {"dest": dest, "objects": names, "labels_sha256": got}


def parse_extractions(items: list[str]) -> dict[str, list[Path]]:
    out = {}
    for it in items:
        if "=" not in it:
            raise SystemExit(f"STOP: --extraction must be RUN_ID=GLOB, got {it!r}")
        run_id, pat = it.split("=", 1)
        out[run_id] = sorted(Path(p) for p in glob.glob(pat))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--label-run-id", required=True)
    b.add_argument("--processed-dir", type=Path, required=True)
    b.add_argument("--extraction", action="append", required=True, help="RUN_ID=GLOB of schema-v0 record files; repeat per run")
    b.add_argument("--processed-run", help="data version of --processed-dir when it has no manifest.json (the sample: sample-5co-r2)")
    b.add_argument("--out-dir", type=Path, default=ROOT / "ingest_outputs" / "labels")
    b.add_argument("--schema", default=SCHEMA_VERSION, choices=sorted(SCHEMAS),
                   help="label_store_v1 (default, ADR-0023), label_store_v2 (ADR-0034), label_store_v3 (ADR-0022), label_store_v4 "
                        "(ADR-0027) or label_store_v5 (ADR-0042); v3-v5 need --withdrawals, v5 --company-release (--non-numeric and --capex-rule optional)")
    b.add_argument("--withdrawals", type=Path, help="answers.jsonl of withdrawal_classify.py (label_store_v3, v4, v5)")
    b.add_argument("--company-release", type=Path, action="append",
                   help="label_store_v5: a scored nongaap_pilot run (verdicts.csv[.gz] + summary.json), e.g. "
                        "docs/evidence/m4/nongaap_full/v1; repeat for the direction run, and for a later run of the same reader "
                        "(model, effort, prompt and schema) over other claims")
    b.add_argument("--non-numeric", type=Path, action="append",
                   help="label_store_v5, optional: a scored non_numeric_pilot run of M4-13 (verdicts.csv[.gz] + summary.json), e.g. "
                        "docs/evidence/m4/non_numeric_pilot/v3_full; its fulfilled / not_fulfilled verdicts (ADR-0042 item 8); repeat for "
                        "a later run of the same method over other statements")
    b.add_argument("--capex-rule", action="store_true",
                   help="label_store_v5, optional: resolve capex claims with rule_capex.py (rule resolve_v5, ADR-0045); needs a processed "
                        "run with ADR-0044's capex columns (proc_20261120_r1 or later)")
    p = sub.add_parser("publish")
    p.add_argument("--dir", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        m = build(a.processed_dir, parse_extractions(a.extraction), a.label_run_id, a.out_dir, a.processed_run, a.schema, a.withdrawals,
                  a.company_release, a.non_numeric, a.capex_rule)
        print(json.dumps({k: m[k] for k in ("label_run_id", "processed_run", "rows", "rows_by_extraction_run", "verdicts_outside_heldout",
                                            "split_by_verdict", "scored_rows",
                                            "scored_distinct_claims", "t0")}, indent=1, default=str))
        print(f"coverage: {m['coverage']['companies_with_rows']} of {m['coverage']['universe']} companies have rows", file=sys.stderr)
        return 0
    print(json.dumps(publish(a.dir), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
