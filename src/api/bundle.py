"""Build the API's serving bundle from a published label store (M3-05.2). Offline and deterministic.

    uv run --project src/api python -m src.api.bundle \\
        --labels  <dir>/labels/labels.parquet            (gs://claimledger/labels/<label_run_id>/labels.parquet, ADR-0023)
        --label-manifest <dir>/labels/manifest.json      (its manifest: the row counts and input sha256s are checked)
        --processed <dir>/processed                      (dim_company.parquet and filings.parquet of the label run's processed run)
        --records <dir>/extractions/<run>/*.records.jsonl (the extraction records the label store was built from)
        --out out/api_bundle
        [--include-heldout]                              (ADR-0025; deploy/cloudrun/deploy.sh bundle passes it while INCLUDE_HELDOUT=1)
        [--predictions <dir>/models/<run>/predictions.parquet --model-version m3-04-v0:<run> --predictions-sha256 <hex>]
                                                         (the M3-04 predictor's batch predictions, src/predict/README.md)
        [--dynamic <dir>/predictions_dynamic.parquet --dynamic-sha256 <hex>]   (M4-11.5: src/predict/serve.py dynamic)
        [--analyst <dir>/predictions_analyst.parquet --analyst-sha256 <hex>]   (M4-11.6: the consensus-only model, ADR-0041)
        [--combined <dir>/predictions_combined.parquet --combined-sha256 <hex>] (M4-11.6: B2, B2px or B2p)
        [--families <dir>/predictions_families.parquet --families-sha256 <hex>] (M4-15.8: the family models' predictions)
        [--explanations <dir>/explanations.jsonl --explanations-sha256 <hex>]   (M4-05.9: M4-10's cached LLM explanations)
        [--published <serving run dir> ...]              (ADR-0051: earlier weekly runs' manifest.json + predictions_dynamic.parquet)

Rows come only from `src.resolve.split.read_split`. Without --include-heldout: "development", "purged" and "live" only. The parquet
reader filters on t0, so a held-out row (t0 from 2025-01-01, with an outcome or no outcome to wait for) is never loaded. With
--include-heldout (the M3-05 owner's decision of 2026-11-08, ADR-0025): also "heldout", read with `final_evaluation=True` and the
purpose HELDOUT_PURPOSE. split.py logs that read to ingest_outputs/heldout_access.jsonl, so every build that serves held-out claims
leaves a line naming why.
The resolver columns of each row are joined with its extraction record by `rows.flat_row`, the same join the API runs in sample mode;
the source sentence is the record's `raw_span` (the label store has no sentence text).

--predictions (M3-05.2, ADR-0021 decision 7): the M3-04 predictor's table, one row per mention, `claim_id` = the label store's
proposition_id. The builder checks it before baking it in: every id is a served development or live claim (never held-out, purged or
unknown: the predictor reads only those two splits, AGENTS.md section 5), its `split` agrees with the label store's, `model_source` is
`final` for live and `fold_<Y>` for development with Y the year of `as_of`, `as_of` is not after the claim's t0, and q10 <= q50 <= q90.
Only the columns the API shows are kept; the model's fulfilment probability is not (the team's D8 proposal of 2026-11-08: the API
keeps the development base rate as the probability, because the model's was not better).

--dynamic (contract 1.2.0, M4-11.5): the frozen B2p's probability of each live claim at its current horizon, with the previous
snapshot, what changed (from SEC filings) and the weekly history. --families (contract 1.2.0, M4-15.8, ADR-0043): each live claim's
probability from its metric family's model, with the family's development base rate. Both are checked like --predictions: one row
per served live claim (never held-out, purged or development: ADR-0025, AGENTS.md section 5), the bundle's label run, one model
version, probabilities in [0, 1], a snapshot not before the claim's t0. `--dynamic-display` (default `shown`, ADR-0041's addendum of
2026-11-18, accepted 2026-11-23) is what the API reports as `dynamic.display`.

--analyst and --combined (contract 1.3.0, M4-11.6): two more probabilities of each live revenue claim, shown beside `dynamic`, from
`src/predict/serve.py dynamic` with exactly the dynamic table's columns. --analyst is ADR-0041's consensus-only model (model
`consensus`); --combined is the combined model (`B2`, or `B2px` = B2 without the consensus block, or `B2p` as fallback). Both models
read licensed I/B/E/S data (the combined one also daily prices); only the probability is kept. They are checked exactly like
--dynamic, each with its own model names. A `not_available` row keeps its reason (e.g. the consensus freshness gate).

--no-selection: the ladder without M4-03's committed estimates (by default `tables.SELECTION_DIR`,
docs/evidence/ms4/m4-03_selection/summary.csv and diagnostics.json, are read when both exist).

--explanations (contract 1.4.0, M4-05.9): M4-10's cached LLM explanations, `explanations.jsonl` with one line per claim: `claim_id`,
`as_of` and a contract 1.4.0 `Explanation` object under `explanation`. A line is kept when its claim is served and not held out
(ADR-0025), its object has exactly the contract's keys, `kind` is `llm`, its probability block is well formed and its `as_of` equals
the line's. Other lines are dropped and counted by reason in bundle.json; a non-JSON line or a claim listed twice stops the build.
The API serves a kept explanation only while it shows the same probability (src/api/main.py `_cached_explanation`).

--published (contract 1.5.0, ADR-0051): earlier serving runs' folders, each with its `manifest.json` (`run_id`, and the sha256 of
`predictions_dynamic.parquet` under `files`, checked) and that table. Each available row is a probability the run published for a
claim at its `as_of`. A point is kept only for a claim served as live now that has an available --dynamic probability (never held-out,
purged or development: ADR-0025), dated before the current probability's as_of and not before the claim's t0; other points are
dropped and counted by reason in bundle.json. When several runs published the same as_of for a claim, the first publication wins
(never a later recomputation), except that a rerun of the same day (`serving_<date>_r<N>`, higher N) replaces the earlier one;
republished values that moved are counted. Needs --dynamic.

Writes into --out (created; existing files with these names are replaced, nothing else is touched):
  claims.parquet     one flat row per served claim (rows.FLAT_COLUMNS, then `split` and `extraction_run`), sorted by proposition_id
  companies.parquet  the processed run's dim_company columns the API reads, plus ff12 and inclusion_prob, sorted by cik
  filings.parquet    accession, cik, form, filing_date, t0_date of the filings the served claims cite, sorted by accession
  predictions.parquet PREDICTION_COLUMNS of the M3-04 predictions, sorted by claim_id (always written; no rows without --predictions)
  dynamic.parquet    DYNAMIC_COLUMNS, sorted by claim_id (always written; no rows without --dynamic)
  analyst.parquet    DYNAMIC_COLUMNS, sorted by claim_id (always written; no rows without --analyst)
  combined.parquet   DYNAMIC_COLUMNS, sorted by claim_id (always written; no rows without --combined)
  families.parquet   FAMILY_COLUMNS, sorted by claim_id (always written; no rows without --families)
  explanations.jsonl M4-10's LLM explanations that can be served, one JSON object per line, sorted by claim_id (always written;
                     empty without --explanations)
  published.parquet  PUBLISHED_COLUMNS, sorted by claim_id then as_of (always written; no rows without --published)
  bundle.json        input and output sha256s, counts by split, the data version line, the notice, code commit
The same inputs and code give byte-identical files (no timestamps; fixed schemas; sorted rows).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from src.resolve import split as splitmod

from . import tables
from .rows import FLAT_COLUMNS, OPTIONAL_LABEL_COLUMNS, RESOLVER_COLUMNS, flat_row

BUNDLE_VERSION = "api_bundle_v1"
SERVED_SPLITS = ("development", "purged", "live")
HELDOUT_PURPOSE = ("M3-05 API serving, not an evaluation: the public API shows held-out claims and their verdicts by the M3-05 "
                   "owner's decision of 2026-11-08 (ADR-0025); predictions for them stay withheld")
LABEL_COLUMNS = RESOLVER_COLUMNS + ["extraction_run", "label_run_id", "processed_run", "schema_version"]
COMPANY_COLUMNS = ["cik", "ticker_2015", "name_universe", "name_sec_now", "fye_month", "n_10k", "n_10q", "n_8k", "ff12", "inclusion_prob"]
FILING_COLUMNS = ["accession", "cik", "form", "filing_date", "t0_date"]
_FLOAT = {"value", "low", "high", "realized_value", "base_value"}
_DATE = {"t0_date", "fact_filed_date"}
_INT = {"extractor_tier"}
CLAIMS_SCHEMA = pa.schema([(c, pa.float64() if c in _FLOAT else pa.date32() if c in _DATE else pa.int64() if c in _INT else pa.string())
                           for c in FLAT_COLUMNS + ["split", "extraction_run"]])
NOTICE = ("Claims from the label store {label_run_id} ({n_companies} companies, issued before 2025-01-01, plus open claims issued since). "
          "Claims issued from 2025-01-01 whose outcome is known are held out for the final evaluation and not shown. "
          "Extracted by an LLM; no person checked each claim.")
NOTICE_WITH_HELDOUT = ("Claims from the label store {label_run_id} ({n_companies} companies). Claims issued from 2025-01-01 whose outcome "
                       "is known are the held-out test set of the final evaluation: their verdicts are shown, their predictions are "
                       "withheld, and they must not be used to build or tune a model (ADR-0025). Extracted by an LLM; no person checked "
                       "each claim.")


# the columns of the M3-04 predictions table (src/predict/README.md) that the builder reads and keeps for the API; p_fulfilled is not kept
PREDICTION_COLUMNS = ["claim_id", "first_issue_id", "split", "model_source", "as_of", "unit", "value_q10", "value_q50", "value_q90",
                      "interval_level"]
PREDICTIONS_SCHEMA = pa.schema([(c, pa.float64() if c.startswith(("value_", "interval_")) else pa.date32() if c == "as_of" else pa.string())
                                for c in PREDICTION_COLUMNS])
PREDICTED_SPLITS = ("development", "live")
MODEL_UNIT = {"usd": "usd", "percent": "pct", "pct": "pct"}   # the API's unit names (rows.REALIZED_UNIT): growth in percent, 10% -> 10
_FOLD = re.compile(r"fold_(\d{4})")


# the dynamic probability of live claims (src/predict/serve.py dynamic, M4-11.5): one row per mention, keyed by claim_id
DYNAMIC_INPUT = ["claim_id", "status", "reason", "p_fulfilled", "horizon", "as_of", "expected_release", "model", "model_version",
                 "previous_as_of", "previous_horizon", "previous_p_fulfilled", "changes", "history", "label_run_id"]
DYNAMIC_COLUMNS = ["claim_id", "status", "p_fulfilled", "horizon", "as_of", "expected_release", "model", "model_version", "previous",
                   "changes", "history", "label_run_id", "reason"]          # previous, changes and history as JSON text
DYNAMIC_SCHEMA = pa.schema([(c, pa.float64() if c == "p_fulfilled" else pa.string()) for c in DYNAMIC_COLUMNS])
HORIZONS = ("t0", "90", "30", "7")
DYNAMIC_MODELS = ("B2", "B2p")
# M4-11.6 (contract 1.3.0): the analyst and combined probabilities have the dynamic table's columns; each allows its own model names
ANALYST_MODELS = ("consensus",)            # ADR-0041's consensus-only model
COMBINED_MODELS = ("B2", "B2px", "B2p")    # B2; B2 without the consensus block (B2px); B2p as the fallback
DYNAMIC_DISPLAY = ("shown", "reported_only")
# contract 1.5.0 (ADR-0051): the probabilities earlier weekly serving runs published, from their predictions_dynamic.parquet
PUBLISHED_INPUT = ["claim_id", "status", "p_fulfilled", "horizon", "as_of", "model_version"]
PUBLISHED_COLUMNS = ["claim_id", "as_of", "horizon", "p_fulfilled", "model_version", "serving_run"]
PUBLISHED_SCHEMA = pa.schema([(c, pa.float64() if c == "p_fulfilled" else pa.string()) for c in PUBLISHED_COLUMNS])
PUBLISHED_DROPS = ("not_available", "not_live_now", "no_current_probability", "not_before_current", "before_t0",
                   "replaced_by_same_day_rerun", "republished_by_later_run")
REPUBLISHED_TOLERANCE = 1e-6     # a republished date whose value moved by more than this is counted in bundle.json
_SERVING_RUN = re.compile(r"serving_(\d{8})_r(\d+)")
CHANGE_KINDS = ("guidance_reaffirmed", "guidance_updated", "quarter_reported")
# M4-15's family probabilities of live claims (ADR-0043): one row per mention, keyed by claim_id
FAMILY_COLUMNS = ["claim_id", "family", "p_fulfilled", "shown", "base_rate", "base_rate_low", "base_rate_high", "base_rate_n", "as_of",
                  "model_version", "label_run_id"]
FAMILY_SCHEMA = pa.schema([("claim_id", pa.string()), ("family", pa.string()), ("p_fulfilled", pa.float64()), ("shown", pa.bool_()),
                           ("base_rate", pa.float64()), ("base_rate_low", pa.float64()), ("base_rate_high", pa.float64()),
                           ("base_rate_n", pa.int64()), ("as_of", pa.date32()), ("model_version", pa.string()),
                           ("label_run_id", pa.string())])


class BundleError(RuntimeError):
    """The inputs do not match each other or the label store's manifest."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=Path(__file__).resolve().parents[2]).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def _scalar(v: Any) -> Any:
    """pandas missing values (NaN, NaT, None) as None; everything else as it is."""
    try:
        return None if v is None or v != v else v
    except (TypeError, ValueError):   # pd.NA and arrays do not compare
        return None if str(v) in ("<NA>", "NaT") else v


def served_label_rows(labels: Path, include_heldout: bool = False) -> list[dict[str, Any]]:
    """The development, purged and live rows of a label store, plus the held-out rows when `include_heldout` (ADR-0025), through
    read_split only. Each row gets its `split`."""
    out: list[dict[str, Any]] = []
    present = set(pq.read_schema(labels).names)
    columns = LABEL_COLUMNS + [c for c in OPTIONAL_LABEL_COLUMNS if c in present]   # contract 1.4.0 columns, where the store has them
    for which in served_splits(include_heldout):
        if which == "heldout":
            df = splitmod.read_split(labels, which, columns=columns, final_evaluation=True, purpose=HELDOUT_PURPOSE)
        else:
            df = splitmod.read_split(labels, which, columns=columns)
        for rec in df.to_dict("records"):
            row = {k: _scalar(v) for k, v in rec.items()}
            row["split"] = which
            out.append(row)
    start = splitmod.HELDOUT_START
    for r in out:   # the reader filter already guarantees this; checked again because the image must hold only what was asked for
        if (r["t0_date"] >= start and r["split"] != "heldout"
                and not (r["split"] == "live" and r["reason"] == splitmod.OPEN_REASON)):
            raise BundleError(f"a held-out row was read outside the held-out split: {r['proposition_id']}")
    return out


def served_splits(include_heldout: bool) -> tuple[str, ...]:
    return SERVED_SPLITS + ("heldout",) if include_heldout else SERVED_SPLITS


def load_records(paths: list[Path], wanted: set[str]) -> dict[str, dict[str, Any]]:
    """The extraction records whose proposition_id is wanted; stops on a duplicate id."""
    recs: dict[str, dict[str, Any]] = {}
    for path in paths:
        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                pid = rec.get("proposition_id")
                if pid not in wanted:
                    continue
                if pid in recs:
                    raise BundleError(f"proposition_id {pid} is in more than one record")
                recs[pid] = rec
    return recs


def _as_date(v: Any) -> dt.date | None:
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    return dt.date.fromisoformat(str(v)[:10])


def load_predictions(path: Path, served: dict[str, dict[str, Any]], model_version: str | None = None,
                     label_run_id: str | None = None) -> list[dict[str, Any]]:
    """The M3-04 prediction rows the API shows, checked against the served claims `served` (proposition_id -> flat row with `split`).
    When the table carries its own `model_version` or `label_run_id` column (src/predict/README.md), every row must name the
    version the bundle reports and the label store it serves."""
    names = pq.read_schema(path).names
    missing = [c for c in PREDICTION_COLUMNS if c not in names]
    if missing:
        raise BundleError(f"the predictions table has no column(s) {missing} (src/predict/README.md)")
    for col, want in (("model_version", model_version), ("label_run_id", label_run_id)):
        if col in names and want is not None:
            found = set(pq.read_table(path, columns=[col]).column(col).to_pylist())
            if found != {want}:
                raise BundleError(f"the predictions table's {col} is {sorted(map(str, found))}, the bundle expects {want!r}")
    rows = pq.read_table(path, columns=PREDICTION_COLUMNS).to_pylist()
    ids = [r["claim_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise BundleError("duplicate claim_id in the predictions table (one row per mention)")
    known = set(ids)
    out = []
    for r in rows:
        cid = r["claim_id"]
        f = served.get(cid)
        if f is None:
            raise BundleError(f"prediction for {cid}, which is not a served claim (claim_id must be the label store's proposition_id)")
        if f["split"] not in PREDICTED_SPLITS:
            raise BundleError(f"prediction for the {f['split']} claim {cid}: the predictor reads only the development and live splits "
                              "(AGENTS.md section 5; held-out predictions are withheld, ADR-0025)")
        if r["split"] != f["split"]:
            raise BundleError(f"{cid} is {f['split']} in the label store but {r['split']} in the predictions table")
        as_of = _as_date(r["as_of"])
        t0 = _as_date(f["t0_date"])
        if as_of is None or (t0 is not None and as_of > t0):
            raise BundleError(f"{cid}: as_of {as_of} is missing or after the claim's t0 {f['t0_date']} (not point in time)")
        fit = r["model_source"] or ""
        fold = _FOLD.fullmatch(fit)
        if f["split"] == "live" and fit != "final":
            raise BundleError(f"{cid}: a live claim must be predicted by the final model, not {fit!r}")
        if f["split"] == "development" and (fold is None or int(fold.group(1)) != as_of.year):
            raise BundleError(f"{cid}: a development claim must be predicted by the fold of its first issue year {as_of.year}, not {fit!r}")
        q = [r["value_q10"], r["value_q50"], r["value_q90"]]
        if any(v is None or v != v for v in q) or not q[0] <= q[1] <= q[2]:
            raise BundleError(f"{cid}: quantiles {q} are missing or not ordered")
        level = r["interval_level"]
        if level is None or not 0 < level < 1:
            raise BundleError(f"{cid}: interval_level {level} is not between 0 and 1")
        if r["unit"] not in MODEL_UNIT:
            raise BundleError(f"{cid}: unknown unit {r['unit']!r} (expected one of {sorted(MODEL_UNIT)})")
        if r["first_issue_id"] is not None and r["first_issue_id"] not in known:
            raise BundleError(f"{cid}: its first issue {r['first_issue_id']} has no row in the predictions table")
        out.append({**r, "as_of": as_of, "unit": MODEL_UNIT[r["unit"]], "value_q10": float(q[0]), "value_q50": float(q[1]),
                    "value_q90": float(q[2]), "interval_level": float(level)})
    out.sort(key=lambda r: r["claim_id"])
    return out


def _prob(v: Any) -> bool:
    return v is not None and v == v and 0.0 <= float(v) <= 1.0


def _filing_url(cik: str | None, accession: str | None) -> str | None:
    """The filing's SEC folder (the API's `filing_url`)."""
    if not cik or not accession:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"


def _one_version(rows: list[dict[str, Any]], what: str, label_run_id: str) -> str | None:
    versions = {r["model_version"] for r in rows}
    if len(versions) > 1:
        raise BundleError(f"the {what} table has more than one model_version: {sorted(map(str, versions))}")
    runs = {r["label_run_id"] for r in rows}
    if rows and runs != {label_run_id}:
        raise BundleError(f"the {what} table's label_run_id is {sorted(map(str, runs))}, the bundle serves {label_run_id!r}")
    ids = [r["claim_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise BundleError(f"duplicate claim_id in the {what} table (one row per mention)")
    return versions.pop() if versions else None


def _live_claim(served: dict[str, dict[str, Any]], cid: str, what: str) -> dict[str, Any]:
    f = served.get(cid)
    if f is None:
        raise BundleError(f"{what} for {cid}, which is not a served claim (claim_id must be the label store's proposition_id)")
    if f["split"] != "live":
        raise BundleError(f"{what} for the {f['split']} claim {cid}: it covers live claims only (held-out: ADR-0025; development and "
                          "purged claims are not served this prediction)")
    return f


def load_dynamic(path: Path, served: dict[str, dict[str, Any]], label_run_id: str, what: str = "dynamic",
                 models: tuple[str, ...] = DYNAMIC_MODELS) -> tuple[list[dict[str, Any]], str | None]:
    """The dynamic probabilities the API shows (rows in DYNAMIC_COLUMNS) and their model version, checked against the served claims.
    The analyst and combined tables (M4-11.6) have the same columns and are read here too: `what` names the table in errors and
    `models` lists the model names it may hold."""
    names = pq.read_schema(path).names
    missing = [c for c in DYNAMIC_INPUT if c not in names]
    if missing:
        raise BundleError(f"the {what} table has no column(s) {missing} (src/predict/README.md, M4-11.5 and M4-11.6)")
    rows = pq.read_table(path, columns=DYNAMIC_INPUT).to_pylist()
    version = _one_version(rows, what, label_run_id)
    out = []
    for r in rows:
        cid = r["claim_id"]
        f = _live_claim(served, cid, f"{what} probability")
        if r["status"] not in ("available", "not_available"):
            raise BundleError(f"{cid}: {what} status {r['status']!r}")
        row = {"claim_id": cid, "status": r["status"], "p_fulfilled": None, "horizon": None, "as_of": None, "expected_release": None,
               "model": None, "model_version": r["model_version"], "previous": None, "changes": "[]", "history": "[]",
               "label_run_id": r["label_run_id"], "reason": r["reason"]}
        if r["status"] == "available":
            if not _prob(r["p_fulfilled"]) or r["horizon"] not in HORIZONS or r["model"] not in models or not r["as_of"]:
                raise BundleError(f"{cid}: an available {what} probability needs p_fulfilled in [0, 1], a horizon in {HORIZONS}, a "
                                  f"model in {models} and as_of")
            as_of, t0 = _as_date(r["as_of"]), _as_date(f["t0_date"])
            if t0 is not None and as_of < t0:
                raise BundleError(f"{cid}: {what} as_of {as_of} is before the claim's t0 {t0}")
            prev = None
            if r["previous_as_of"]:
                if not _prob(r["previous_p_fulfilled"]) or r["previous_horizon"] not in HORIZONS:
                    raise BundleError(f"{cid}: the previous snapshot needs p_fulfilled in [0, 1] and a horizon in {HORIZONS}")
                prev = {"as_of": str(_as_date(r["previous_as_of"])), "horizon": r["previous_horizon"],
                        "p_fulfilled": float(r["previous_p_fulfilled"])}
            history = []
            for h in json.loads(r["history"] or "[]"):
                if not _prob(h.get("p_fulfilled")) or h.get("horizon") not in HORIZONS or not h.get("as_of"):
                    raise BundleError(f"{cid}: a history entry needs as_of, a horizon in {HORIZONS} and p_fulfilled in [0, 1]")
                history.append({"as_of": str(_as_date(h["as_of"])), "horizon": h["horizon"], "p_fulfilled": float(h["p_fulfilled"])})
            changes = []
            for c in json.loads(r["changes"] or "[]"):
                kind, src = c.get("kind"), str(c.get("source_id"))
                if kind not in CHANGE_KINDS:
                    raise BundleError(f"{cid}: change kind {kind!r}")
                if kind == "quarter_reported":            # source: the accession of the reported quarter's filing
                    url = _filing_url(f["cik"], src)
                else:                                      # source: the later mention's claim id
                    m = served.get(src)
                    url = _filing_url(m["cik"], m["accession"]) if m is not None else None
                changes.append({"kind": kind, "source_id": src, "filing_url": url})
            row.update(p_fulfilled=float(r["p_fulfilled"]), horizon=r["horizon"], as_of=str(as_of), model=r["model"],
                       expected_release=str(_as_date(r["expected_release"])) if r["expected_release"] else None,
                       previous=json.dumps(prev) if prev else None, changes=json.dumps(changes), history=json.dumps(history))
        out.append(row)
    out.sort(key=lambda r: r["claim_id"])
    return out, version


def load_families(path: Path, served: dict[str, dict[str, Any]], label_run_id: str) -> tuple[list[dict[str, Any]], str | None, int]:
    """M4-15's family probabilities the API shows (rows in FAMILY_COLUMNS), their model version, and the number of directional rows
    skipped, checked against the served claims. M4-15 counts a directional claim open by its directional outcome (`dir_split`), which can
    be open while the claim's row is a held-out row: the API withholds predictions there (ADR-0025), and without `--include-heldout` the
    row is not served at all, so such a directional row is skipped and counted. Every other row must be a served live claim."""
    names = pq.read_schema(path).names
    missing = [c for c in FAMILY_COLUMNS if c not in names]
    if missing:
        raise BundleError(f"the families table has no column(s) {missing} (src/predict/README.md, M4-15.8)")
    rows = pq.read_table(path, columns=FAMILY_COLUMNS).to_pylist()
    version = _one_version(rows, "families", label_run_id)
    out, skipped = [], 0
    for r in rows:
        cid = r["claim_id"]
        if r["family"] == "directional" and (served.get(cid) is None or served[cid]["split"] != "live"):
            skipped += 1
            continue
        f = _live_claim(served, cid, "family probability")
        if not r["family"] or not _prob(r["p_fulfilled"]) or not _prob(r["base_rate"]) or r["shown"] not in (True, False):
            raise BundleError(f"{cid}: a family probability needs its family, p_fulfilled and base_rate in [0, 1] and a shown flag")
        if not (_prob(r["base_rate_low"]) and _prob(r["base_rate_high"]) and r["base_rate_low"] <= r["base_rate"] <= r["base_rate_high"]):
            raise BundleError(f"{cid}: the base rate's interval [{r['base_rate_low']}, {r['base_rate_high']}] does not hold it")
        if r["base_rate_n"] is None or int(r["base_rate_n"]) < 1:
            raise BundleError(f"{cid}: base_rate_n must be a positive count")
        as_of, t0 = _as_date(r["as_of"]), _as_date(f["t0_date"])
        if as_of is None or (t0 is not None and as_of > t0):
            raise BundleError(f"{cid}: family as_of {as_of} is missing or after the claim's t0 {t0} (not point in time)")
        out.append({**r, "p_fulfilled": float(r["p_fulfilled"]), "base_rate": float(r["base_rate"]),
                    "base_rate_low": float(r["base_rate_low"]), "base_rate_high": float(r["base_rate_high"]),
                    "base_rate_n": int(r["base_rate_n"]), "as_of": as_of})
    out.sort(key=lambda r: r["claim_id"])
    return out, version, skipped


def _run_order(run_id: str) -> tuple[str, int]:
    """serving_<date>_r<N> sorts by date, then N as a number (r10 after r9)."""
    m = _SERVING_RUN.fullmatch(run_id)
    return (m.group(1), int(m.group(2))) if m else (run_id, 0)


def load_published(runs: list[Path], served: dict[str, dict[str, Any]],
                   current: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Contract 1.5.0 (ADR-0051): the probabilities earlier serving runs published, as rows in PUBLISHED_COLUMNS, and bundle.json's
    block. `current` is the --dynamic table's rows (load_dynamic): a point must be dated before the claim's current probability."""
    now = {r["claim_id"]: r for r in current if r["status"] == "available"}
    best: dict[tuple[str, str], tuple[tuple[str, int], dict[str, Any]]] = {}
    dropped = dict.fromkeys(PUBLISHED_DROPS, 0)
    moved = {"republished_value_moved": 0, "current_value_moved": 0}      # diagnostics, not drop reasons
    meta_runs: dict[str, dict[str, Any]] = {}
    for d in runs:
        man_path, path = d / "manifest.json", d / "predictions_dynamic.parquet"
        if not man_path.is_file() or not path.is_file():
            raise BundleError(f"{d} (--published) needs manifest.json and predictions_dynamic.parquet")
        man = json.loads(man_path.read_text())
        run_id = man.get("run_id")
        if not run_id:
            raise BundleError(f"{man_path} has no run_id")
        if run_id in meta_runs:
            raise BundleError(f"serving run {run_id} is given twice to --published")
        want = (man.get("files", {}).get("predictions_dynamic.parquet") or {}).get("sha256")
        if not want:
            raise BundleError(f"{man_path} lists no sha256 for predictions_dynamic.parquet")
        got = sha256(path)
        if got != want.lower():
            raise BundleError(f"{path} has sha256 {got}, not the {want} its manifest ({run_id}) published")
        missing = [c for c in PUBLISHED_INPUT if c not in pq.read_schema(path).names]
        if missing:
            raise BundleError(f"{path} has no column(s) {missing}")
        rows = pq.read_table(path, columns=PUBLISHED_INPUT).to_pylist()
        dates = set()
        for r in rows:
            cid = r["claim_id"]
            if r["status"] != "available":
                dropped["not_available"] += 1
                continue
            if not _prob(r["p_fulfilled"]) or r["horizon"] not in HORIZONS or not r["as_of"] or not r["model_version"]:
                raise BundleError(f"{run_id} {cid}: a published probability needs p_fulfilled in [0, 1], a horizon in {HORIZONS}, "
                                  "as_of and model_version")
            as_of = _as_date(r["as_of"])
            dates.add(str(as_of))
            f, cur = served.get(cid), now.get(cid)
            if f is None or f["split"] != "live":             # resolved since (held out: ADR-0025), or no longer extracted
                dropped["not_live_now"] += 1
            elif cur is None:
                dropped["no_current_probability"] += 1
            elif as_of >= _as_date(cur["as_of"]):
                dropped["not_before_current"] += 1
                if as_of == _as_date(cur["as_of"]) and abs(float(r["p_fulfilled"]) - float(cur["p_fulfilled"])) > REPUBLISHED_TOLERANCE:
                    moved["current_value_moved"] += 1
            elif f["t0_date"] is not None and as_of < _as_date(f["t0_date"]):
                dropped["before_t0"] += 1
            else:
                key, order = (cid, str(as_of)), _run_order(run_id)
                point = {"claim_id": cid, "as_of": str(as_of), "horizon": r["horizon"], "p_fulfilled": float(r["p_fulfilled"]),
                         "model_version": r["model_version"], "serving_run": run_id}
                held = best.get(key)
                if held is None:
                    best[key] = (order, point)
                    continue
                if abs(held[1]["p_fulfilled"] - point["p_fulfilled"]) > REPUBLISHED_TOLERANCE:
                    moved["republished_value_moved"] += 1
                if order[0] == held[0][0]:                      # the same day: the later rerun replaces the earlier one
                    dropped["replaced_by_same_day_rerun"] += 1
                    keep_new = order > held[0]
                else:                                           # another day: the first publication stays (ADR-0051)
                    dropped["republished_by_later_run"] += 1
                    keep_new = order < held[0]
                if keep_new:
                    best[key] = (order, point)
        meta_runs[run_id] = {"input": {"predictions_dynamic.parquet": got}, "rows": len(rows), "as_of": sorted(dates)}
    out = sorted((p for _, p in best.values()), key=lambda p: (p["claim_id"], p["as_of"]))
    for run_id, m in meta_runs.items():
        m["points_kept"] = sum(p["serving_run"] == run_id for p in out)
    meta = {"runs": dict(sorted(meta_runs.items(), key=lambda kv: _run_order(kv[0]))), "points": len(out),
            "claims": len({p["claim_id"] for p in out}), "dropped": dropped, **moved,
            "rule": "ADR-0051: probabilities earlier serving runs published, for claims live now, before the current as_of; a "
                    "date published twice keeps its first publication, except that a same-day rerun replaces the earlier run"}
    return out, meta


def _probability_meta(rows: list[dict[str, Any]], version: str | None, path: Path, name: str, display: str,
                      rule: str) -> dict[str, Any]:
    """bundle.json's block for a table in DYNAMIC_COLUMNS (dynamic, and since M4-11.6 analyst and combined)."""
    return {"model_version": version, "input": {name: sha256(path)}, "rows": len(rows),
            "rows_available": sum(r["status"] == "available" for r in rows), "display": display, "display_rule": rule,
            "horizons": {h: sum(r["horizon"] == h for r in rows) for h in HORIZONS}}


def _write(table: pa.Table, path: Path) -> None:
    pq.write_table(table, path, compression="zstd", write_statistics=True)


WEB_EVIDENCE_COLUMNS = ("proposition_id", "evidence_url", "retrieved_at", "content_sha256")


def load_web_evidence(path: Path) -> dict[str, tuple[str | None, str | None]]:
    """M4-13's committed evidence file (`verdicts.csv.gz`): retrieval time and content hash of each web page a verdict rests on, by
    proposition_id (ADR-0032 decision 3; ADR-0048 decision 2). Rows without a URL are skipped."""
    opener = gzip.open if path.suffix == ".gz" else open
    out: dict[str, tuple[str | None, str | None]] = {}
    with opener(path, "rt", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in WEB_EVIDENCE_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise BundleError(f"{path} lacks the columns {missing}")
        for row in reader:
            if row["evidence_url"]:
                out[row["proposition_id"]] = (row["retrieved_at"] or None, row["content_sha256"] or None)
    return out


# contract 1.4.0's Explanation object (docs/api/openapi.yaml); the keys of its `probability` block
EXPLANATION_KEYS = frozenset({"kind", "text", "probability", "threshold", "drivers", "track_record", "citations", "caveats", "notice",
                              "versions"})
EXPLANATION_PROBABILITY_KEYS = frozenset({"p_fulfilled", "interval", "source", "as_of"})
EXPLANATION_SOURCES = ("base_rate", "dynamic")
DRIVER_KEYS = frozenset({"feature", "label", "sign"})
CITATION_KEYS = frozenset({"accession", "sent_id", "text", "filing_url"})
EXPLANATIONS_FILE = "explanations.jsonl"


def _explanation_problem(line: dict[str, Any], served: dict[str, dict[str, Any]]) -> str | None:
    """Why one line of M4-10's explanations.jsonl cannot be served, or None. The reasons are the counts in bundle.json."""
    e, cid = line.get("explanation"), line.get("claim_id")
    if not isinstance(cid, str) or cid not in served:
        return "not_a_served_claim"
    if served[line["claim_id"]]["split"] == "heldout":
        return "heldout"                          # ADR-0025: a held-out claim shows no probability, so it has no explanation
    if not isinstance(e, dict) or set(e) != EXPLANATION_KEYS:
        return "not_an_explanation_object"
    if e["kind"] != "llm":
        return "not_kind_llm"                     # the API writes the template itself
    p = e["probability"]
    if (not isinstance(p, dict) or set(p) != EXPLANATION_PROBABILITY_KEYS or p["source"] not in EXPLANATION_SOURCES
            or not isinstance(p["p_fulfilled"], (int, float)) or isinstance(p["p_fulfilled"], bool)
            or not 0 <= p["p_fulfilled"] <= 1 or not isinstance(p["as_of"], str)):
        return "bad_probability_block"
    if line.get("as_of") != p["as_of"]:
        return "as_of_differs_from_probability"
    if not isinstance(e["text"], str) or not e["text"].strip():
        return "empty_text"
    if not isinstance(e["drivers"], list) or any(
            not isinstance(d, dict) or set(d) != DRIVER_KEYS or d["sign"] not in ("raises", "lowers")
            or not isinstance(d["feature"], str) or not isinstance(d["label"], str) for d in e["drivers"]):
        return "bad_drivers"
    if not isinstance(e["citations"], list) or any(
            not isinstance(c, dict) or set(c) != CITATION_KEYS or not all(isinstance(c[k], str) for k in ("accession", "sent_id", "text"))
            or not isinstance(c["filing_url"], (str, type(None))) for c in e["citations"]):
        return "bad_citations"
    if (not isinstance(e["caveats"], list) or not all(isinstance(c, str) for c in e["caveats"]) or not isinstance(e["notice"], str)
            or not isinstance(e["versions"], dict) or not all(isinstance(v, (str, type(None))) for v in e["versions"].values())
            or not isinstance(e["track_record"], dict) or set(e["track_record"]) != {"company", "peer"}):
        return "bad_fields"
    return None


def load_explanations(path: Path, served: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int], int]:
    """M4-10's cached LLM explanations (M4-05.9): `explanations.jsonl`, one line per claim with `claim_id`, `as_of` and a contract
    1.4.0 `Explanation` object under `explanation`. Lines that cannot be served are dropped and counted by reason; a line that is not
    a JSON object or a claim that appears twice stops the build. Returns the kept lines sorted by claim_id, the drop counts and the
    number of lines read."""
    kept: dict[str, dict[str, Any]] = {}
    dropped: dict[str, int] = {}
    seen: set[Any] = set()
    n = 0
    with open(path) as f:
        for i, raw in enumerate(f, 1):
            if not raw.strip():
                continue
            n += 1
            try:
                line = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise BundleError(f"{path} line {i} is not JSON: {exc}") from exc
            if not isinstance(line, dict):
                raise BundleError(f"{path} line {i} is not a JSON object")
            cid = line.get("claim_id")
            if isinstance(cid, str) and cid in seen:
                raise BundleError(f"{path} has claim {cid} twice")
            seen.add(cid if isinstance(cid, str) else None)
            problem = _explanation_problem(line, served)
            if problem:
                dropped[problem] = dropped.get(problem, 0) + 1
                continue
            kept[line["claim_id"]] = {"claim_id": line["claim_id"], "as_of": line["as_of"], "explanation": line["explanation"]}
    return [kept[k] for k in sorted(kept)], dict(sorted(dropped.items())), n


def build(labels: Path, processed: Path, records: list[Path], out: Path, label_manifest: Path | None = None,
          include_heldout: bool = False, predictions: Path | None = None, model_version: str | None = None,
          predictions_sha256: str | None = None, dynamic: Path | None = None, dynamic_sha256: str | None = None,
          dynamic_display: str = "shown", families: Path | None = None, families_sha256: str | None = None,
          analyst: Path | None = None, analyst_sha256: str | None = None, combined: Path | None = None,
          combined_sha256: str | None = None, web_evidence: Path | None = None,
          calibration_inputs: dict[str, Path] | None = None, explanations: Path | None = None,
          explanations_sha256: str | None = None, selection_dir: Path | str | None = tables.REPO_SELECTION,
          published: list[Path] | None = None) -> dict[str, Any]:
    """Build the bundle into `out` and return bundle.json's content. `include_heldout` adds the held-out claims (ADR-0025);
    `predictions` (with its `model_version`) adds the M3-04 predictions; `dynamic` and `families` add the contract 1.2.0 blocks;
    `analyst` and `combined` add the contract 1.3.0 blocks (M4-11.6). Contract 1.4.0 (ADR-0048): `web_evidence` (M4-13's
    `verdicts.csv.gz`) adds the retrieval time and hash of web evidence; `calibration_inputs` (default: the committed M4-01 and M4-02
    metric files, `tables.CALIBRATION_INPUTS`) feeds the calibration tables; the ladder is counted from the development rows, and its
    selection rows come from M4-03's committed files in `selection_dir` (default `tables.SELECTION_DIR`; None: without them).
    `explanations` (M4-05.9) adds M4-10's cached LLM explanations (`load_explanations`). `published` (contract 1.5.0, ADR-0051)
    adds the probabilities earlier serving runs published (`load_published`; needs `dynamic`)."""
    for path, want, flag in ((dynamic, dynamic_sha256, "--dynamic"), (families, families_sha256, "--families"),
                             (analyst, analyst_sha256, "--analyst"), (combined, combined_sha256, "--combined"),
                             (explanations, explanations_sha256, "--explanations")):
        if path is not None and want and sha256(path) != want.lower():
            raise BundleError(f"{path} ({flag}) does not have the published sha256 {want}")
    if dynamic_display not in DYNAMIC_DISPLAY:
        raise BundleError(f"--dynamic-display must be one of {DYNAMIC_DISPLAY}")
    if published and dynamic is None:
        raise BundleError("--published needs --dynamic: a published point is shown before the claim's current probability")
    if predictions is not None:
        if not model_version:
            raise BundleError("--predictions needs --model-version (the artifact version the API reports as model_version)")
        if predictions_sha256 and sha256(predictions) != predictions_sha256.lower():
            raise BundleError(f"{predictions} does not have the published sha256 {predictions_sha256}")
    manifest = json.loads(label_manifest.read_text()) if label_manifest else None
    if manifest is not None:
        if manifest.get("outputs", {}).get("labels.parquet") not in (None, sha256(labels)):
            raise BundleError("labels.parquet does not match the label store manifest")
        expected = {name: sha for files in manifest.get("extraction_inputs", {}).values() for name, sha in files.items()}
        for p in records:
            want = manifest.get("extraction_inputs", {}).get(p.parent.name, {}).get(p.name)
            if want is not None and want != sha256(p):
                raise BundleError(f"{p.parent.name}/{p.name} does not match the label store manifest")
        if expected and len(records) != sum(len(f) for f in manifest["extraction_inputs"].values()):
            raise BundleError(f"{len(records)} records files given, the label store was built from "
                              f"{sum(len(f) for f in manifest['extraction_inputs'].values())}")
        for name in ("dim_company.parquet", "filings.parquet"):
            want = manifest.get("processed_inputs", {}).get(name)
            if want is not None and want != sha256(processed / name):
                raise BundleError(f"{name} does not match the label store manifest")

    splits = served_splits(include_heldout)
    rows = served_label_rows(labels, include_heldout)
    web = load_web_evidence(web_evidence) if web_evidence is not None else None
    recs = load_records(records, {r["proposition_id"] for r in rows})
    missing = [r["proposition_id"] for r in rows if r["proposition_id"] not in recs]
    if missing:
        raise BundleError(f"{len(missing)} served claim(s) have no extraction record, e.g. {missing[:3]}")
    flat = []
    for r in rows:
        f = flat_row(r, recs[r["proposition_id"]])
        f["split"], f["extraction_run"] = r["split"], r["extraction_run"]
        for c in _FLOAT:
            f[c] = None if f[c] is None else float(f[c])
        f["extractor_tier"] = None if _scalar(f["extractor_tier"]) is None else int(f["extractor_tier"])
        for c in OPTIONAL_LABEL_COLUMNS:   # strings, and "" as missing (the label store writes "" where a source has no value)
            if c != "extractor_tier":
                f[c] = None if _scalar(f[c]) in (None, "") else str(f[c])
        if web is not None and f["evidence_url"] and f["proposition_id"] in web:
            f["retrieved_at"], f["content_hash"] = web[f["proposition_id"]]
        flat.append(f)
    flat.sort(key=lambda f: f["proposition_id"])
    if len({f["proposition_id"] for f in flat}) != len(flat):
        raise BundleError("duplicate proposition_id in the served rows")

    runs = {(r["label_run_id"], r["processed_run"], r["schema_version"]) for r in rows}
    if len(runs) != 1:
        raise BundleError(f"rows from more than one label run: {sorted(runs)}")
    label_run_id, processed_run, schema_version = runs.pop()

    companies = pq.read_table(processed / "dim_company.parquet", columns=COMPANY_COLUMNS).to_pylist()
    companies.sort(key=lambda c: c["cik"])
    cited = {f["accession"] for f in flat if f["accession"]}
    filings = [f for f in pq.read_table(processed / "filings.parquet", columns=FILING_COLUMNS).to_pylist() if f["accession"] in cited]
    filings.sort(key=lambda f: f["accession"])
    known = {c["cik"] for c in companies}
    if any(f["cik"] not in known for f in flat):
        raise BundleError("a served claim's company is not in dim_company")
    by_pid = {f["proposition_id"]: f for f in flat}
    preds = load_predictions(predictions, by_pid, model_version, label_run_id) if predictions is not None else []
    dyn, dyn_version = load_dynamic(dynamic, by_pid, label_run_id) if dynamic is not None else ([], None)
    fam, fam_version, fam_skipped = load_families(families, by_pid, label_run_id) if families is not None else ([], None, 0)
    ana, ana_version = load_dynamic(analyst, by_pid, label_run_id, "analyst", ANALYST_MODELS) if analyst is not None else ([], None)
    com, com_version = load_dynamic(combined, by_pid, label_run_id, "combined", COMBINED_MODELS) if combined is not None else ([], None)
    expl, expl_dropped, expl_lines = load_explanations(explanations, by_pid) if explanations is not None else ([], {}, 0)
    pub, pub_meta = load_published(published, by_pid, dyn) if published else ([], None)

    out.mkdir(parents=True, exist_ok=True)
    _write(pa.Table.from_pylist(flat, schema=CLAIMS_SCHEMA), out / "claims.parquet")
    company_schema = pq.read_schema(processed / "dim_company.parquet")
    _write(pa.Table.from_pylist(companies, schema=pa.schema([company_schema.field(c) for c in COMPANY_COLUMNS])), out / "companies.parquet")
    filing_schema = pq.read_schema(processed / "filings.parquet")
    _write(pa.Table.from_pylist(filings, schema=pa.schema([filing_schema.field(c) for c in FILING_COLUMNS])), out / "filings.parquet")
    _write(pa.Table.from_pylist(preds, schema=PREDICTIONS_SCHEMA), out / "predictions.parquet")
    _write(pa.Table.from_pylist(dyn, schema=DYNAMIC_SCHEMA), out / "dynamic.parquet")
    _write(pa.Table.from_pylist(fam, schema=FAMILY_SCHEMA), out / "families.parquet")
    _write(pa.Table.from_pylist(ana, schema=DYNAMIC_SCHEMA), out / "analyst.parquet")
    _write(pa.Table.from_pylist(com, schema=DYNAMIC_SCHEMA), out / "combined.parquet")
    ladder = tables.ladder(flat, selection_dir)          # development rows only; selection rows from M4-03's files
    calibration = tables.calibration(calibration_inputs)
    (out / "ladder.json").write_text(json.dumps(ladder, indent=1, sort_keys=True) + "\n")
    (out / "calibration.json").write_text(json.dumps(calibration, indent=1, sort_keys=True) + "\n")
    (out / EXPLANATIONS_FILE).write_text("".join(json.dumps(x, sort_keys=True, ensure_ascii=False) + "\n" for x in expl))
    _write(pa.Table.from_pylist(pub, schema=PUBLISHED_SCHEMA), out / "published.parquet")

    by_split = {s: sum(f["split"] == s for f in flat) for s in splits}
    scored = {s: sum(f["split"] == s and f["verdict"] in ("fulfilled", "not_fulfilled") for f in flat) for s in splits}
    if manifest is not None:
        published = {s: manifest["split_by_verdict"][s]["total"] for s in splits if s in manifest.get("split_by_verdict", {})}
        if published and published != by_split:
            raise BundleError(f"rows by split {by_split} differ from the label store manifest {published}")
    outputs = {name: sha256(out / name) for name in ("claims.parquet", "companies.parquet", "filings.parquet", "predictions.parquet",
                                                     "dynamic.parquet", "families.parquet", "analyst.parquet", "combined.parquet",
                                                     "ladder.json", "calibration.json", EXPLANATIONS_FILE, "published.parquet")}
    with_claims = len({f["cik"] for f in flat})
    n_pub_runs = len(pub_meta["runs"]) if pub_meta else 0
    extraction_runs = sorted({f["extraction_run"] for f in flat})
    commit = (_git("rev-parse", "HEAD") or "unknown").strip()
    dirty = bool((_git("status", "--porcelain", "--", "src/api", "src/resolve") or "").strip())
    model = None
    if predictions is not None:
        folds = sorted({int(m.group(1)) for r in preds if (m := _FOLD.fullmatch(r["model_source"]))})
        model = {
            "model_version": model_version,
            "input": {"predictions.parquet": sha256(predictions)},
            "rows": len(preds),
            "rows_by_split": {s: sum(r["split"] == s for r in preds) for s in PREDICTED_SPLITS},
            "claims": len({r["first_issue_id"] or r["claim_id"] for r in preds}),
            "first_fold_year": folds[0] if folds else None,
            "interval_levels": sorted({r["interval_level"] for r in preds}),
            "units": sorted({r["unit"] for r in preds}),
            "shown": "value_q50 with the q10-q90 interval; the fulfilment probability stays the development base rate (D8 proposal)",
        }
    dyn_meta = None if dynamic is None else _probability_meta(
        dyn, dyn_version, dynamic, "predictions_dynamic.parquet", dynamic_display,
        "ADR-0041's addendum of 2026-11-18 (accepted 2026-11-23): the dynamic probability is shown at every horizon")
    licensed = "only the probability is served, no consensus or price value (ADR-0041)"
    ana_meta = None if analyst is None else _probability_meta(
        ana, ana_version, analyst, "predictions_analyst.parquet", "shown", f"M4-11.6: shown beside the dynamic probability; {licensed}")
    com_meta = None if combined is None else _probability_meta(
        com, com_version, combined, "predictions_combined.parquet", "shown", f"M4-11.6: shown beside the dynamic probability; {licensed}")
    fam_meta = None if families is None else {
        "model_version": fam_version, "input": {"predictions_families.parquet": sha256(families)}, "rows": len(fam),
        "shown_rows": sum(bool(r["shown"]) for r in fam), "families": sorted({r["family"] for r in fam}),
        "directional_rows_not_live_skipped": fam_skipped,
        "display_rule": "ADR-0043 item 7: shown where the family's model beats its base rate, else reported next to it"}
    meta = {
        "bundle_version": BUNDLE_VERSION,
        "label_run_id": label_run_id,
        "processed_run": processed_run,
        "label_schema_version": schema_version,
        "rule_version": sorted({f["resolver_version"] for f in flat if f["resolver_version"]}),
        "extraction_runs": extraction_runs,
        "served_splits": list(splits),
        "heldout_rows_read": by_split.get("heldout", 0),
        "heldout_read_purpose": HELDOUT_PURPOSE if include_heldout else None,
        "rows": len(flat),
        "rows_by_split": by_split,
        "scored_rows_by_split": scored,
        "companies": len(companies),
        "companies_with_claims": with_claims,
        "filings": len(filings),
        "text_source": "extraction record raw_span",
        "peer_group": "all other served companies, same metric family x horizon, unweighted",
        "inputs": {
            "labels.parquet": sha256(labels),
            "dim_company.parquet": sha256(processed / "dim_company.parquet"),
            "filings.parquet": sha256(processed / "filings.parquet"),
            "records": {f"{p.parent.name}/{p.name}": sha256(p) for p in sorted(records, key=lambda p: (p.parent.name, p.name))},
        },
        "outputs": outputs,
        "data_version": (f"DATA_VERSION container=api profile=label_store reads=labels:{label_run_id}@{sha256(labels)[:12]},"
                         f"processed:{processed_run},extractions:{'+'.join(extraction_runs)}"
                         f"{f',predictions:{sha256(predictions)[:12]}' if predictions is not None else ''}"
                         f"{f',dynamic:{sha256(dynamic)[:12]}' if dynamic is not None else ''}"
                         f"{f',analyst:{sha256(analyst)[:12]}' if analyst is not None else ''}"
                         f"{f',combined:{sha256(combined)[:12]}' if combined is not None else ''}"
                         f"{f',families:{sha256(families)[:12]}' if families is not None else ''}"
                         f"{f',explanations:{sha256(explanations)[:12]}' if explanations is not None else ''}"
                         f"{f',published_runs:{n_pub_runs}' if pub_meta else ''} writes=- "
                         f"bundle={BUNDLE_VERSION}@{outputs['claims.parquet'][:12]}"),
        "predictions": model,
        "dynamic": dyn_meta,
        "analyst": ana_meta,
        "combined": com_meta,
        "families": fam_meta,
        "published": pub_meta,
        "ladder": {"predicate": ladder["predicate"], "development_rows": ladder["rows_counted"],
                   "families": sorted(ladder["families"]),
                   "selection": ladder["selection"] or "M4-03's files absent: its four corrected rows are unavailable"},
        "calibration": {"inputs": calibration["inputs"], "families": sorted(calibration["families"])},
        "explanations": None if explanations is None else {
            "input": {explanations.name: sha256(explanations)}, "lines": expl_lines, "kept": len(expl), "dropped": expl_dropped,
            "kept_by_source": {s: sum(x["explanation"]["probability"]["source"] == s for x in expl) for s in EXPLANATION_SOURCES},
            "llm": sorted({str(x["explanation"]["versions"].get("llm")) for x in expl if isinstance(x["explanation"]["versions"], dict)}),
            "prompt": sorted({str(x["explanation"]["versions"].get("prompt")) for x in expl
                              if isinstance(x["explanation"]["versions"], dict)}),
            "served_when": "the API shows the probability the explanation was written for (p_fulfilled to 4 decimals, source and "
                           "as_of); otherwise the template (M4-05.9)"},
        "web_evidence": None if web is None else {"input": {web_evidence.name: sha256(web_evidence)}, "pages": len(web),
                                                  "joined_rows": sum(bool(f["retrieved_at"]) for f in flat)},
        "notice": (NOTICE_WITH_HELDOUT if include_heldout else NOTICE).format(label_run_id=label_run_id, n_companies=with_claims),
        "code_commit": commit,
        "code_dirty": dirty,
    }
    (out / "bundle.json").write_text(json.dumps(meta, indent=1, sort_keys=False) + "\n")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--label-manifest", type=Path)
    ap.add_argument("--processed", type=Path, required=True)
    ap.add_argument("--records", type=Path, nargs="+", required=True)
    ap.add_argument("--out", type=Path, default=Path("out/api_bundle"))
    ap.add_argument("--include-heldout", action="store_true",
                    help="also serve the held-out claims (ADR-0025); the read is logged by split.py with its purpose")
    ap.add_argument("--predictions", type=Path, help="the M3-04 predictions table (models/<run>/predictions.parquet)")
    ap.add_argument("--model-version", help="its artifact version, reported as model_version (e.g. m3-04-v0:<run>)")
    ap.add_argument("--predictions-sha256", help="the sha256 the predictor's owner published for the table (its manifest.json); "
                    "required with --predictions, so the image holds exactly the published object")
    ap.add_argument("--dynamic", type=Path, help="the dynamic probability of live claims (src/predict/serve.py dynamic, M4-11.5)")
    ap.add_argument("--dynamic-sha256", help="its published sha256 (required with --dynamic)")
    ap.add_argument("--dynamic-display", default="shown", choices=DYNAMIC_DISPLAY,
                    help="dynamic.display in the API (default shown: ADR-0041's addendum, accepted 2026-11-23)")
    ap.add_argument("--families", type=Path, help="M4-15's family probabilities of live claims (predictions_families.parquet)")
    ap.add_argument("--families-sha256", help="its published sha256 (required with --families)")
    ap.add_argument("--analyst", type=Path, help="the consensus-only model's probability of live claims (predictions_analyst.parquet, "
                    "M4-11.6)")
    ap.add_argument("--analyst-sha256", help="its published sha256 (required with --analyst)")
    ap.add_argument("--combined", type=Path, help="the combined model's probability of live claims (predictions_combined.parquet, "
                    "M4-11.6)")
    ap.add_argument("--combined-sha256", help="its published sha256 (required with --combined)")
    ap.add_argument("--web-evidence", type=Path, help="M4-13's committed evidence file (docs/evidence/m4/non_numeric_pilot/<run>/"
                    "verdicts.csv.gz): retrieval time and hash of the web pages verdicts rest on (contract 1.4.0)")
    ap.add_argument("--explanations", type=Path, help="M4-10's cached LLM explanations (explanations.jsonl: claim_id, as_of, explanation; "
                    "M4-05.9)")
    ap.add_argument("--explanations-sha256", help="its published sha256 (required with --explanations)")
    ap.add_argument("--published", type=Path, nargs="+",
                    help="earlier serving runs' folders (manifest.json + predictions_dynamic.parquet): the probabilities they published "
                    "(contract 1.5.0, ADR-0051; needs --dynamic)")
    ap.add_argument("--no-selection", action="store_true",
                    help="build the ladder without M4-03's committed estimates (docs/evidence/ms4/m4-03_selection/)")
    ap.add_argument("--no-calibration", action="store_true",
                    help="leave the calibration tables out (they default to the committed M4-01 and M4-02 metric files)")
    a = ap.parse_args(argv)
    if a.predictions is not None and not a.predictions_sha256:
        ap.error("--predictions needs --predictions-sha256 (the published sha256 of the table; longtimenos, PR #112 review)")
    for flag, path, sha in (("--dynamic", a.dynamic, a.dynamic_sha256), ("--families", a.families, a.families_sha256),
                            ("--analyst", a.analyst, a.analyst_sha256), ("--combined", a.combined, a.combined_sha256),
                            ("--explanations", a.explanations, a.explanations_sha256)):
        if path is not None and not sha:
            ap.error(f"{flag} needs {flag}-sha256 (the published sha256 of the table)")
    meta = build(a.labels, a.processed, a.records, a.out, a.label_manifest, include_heldout=a.include_heldout,
                 predictions=a.predictions, model_version=a.model_version, predictions_sha256=a.predictions_sha256,
                 dynamic=a.dynamic, dynamic_sha256=a.dynamic_sha256, dynamic_display=a.dynamic_display,
                 families=a.families, families_sha256=a.families_sha256, analyst=a.analyst, analyst_sha256=a.analyst_sha256,
                 combined=a.combined, combined_sha256=a.combined_sha256, web_evidence=a.web_evidence,
                 calibration_inputs={} if a.no_calibration else None, explanations=a.explanations,
                 explanations_sha256=a.explanations_sha256, selection_dir=None if a.no_selection else tables.REPO_SELECTION,
                 published=a.published)
    print(json.dumps({k: meta[k] for k in ("label_run_id", "served_splits", "rows", "rows_by_split", "companies_with_claims",
                                           "filings", "predictions", "dynamic", "analyst", "combined", "families", "published", "ladder",
                                           "calibration", "explanations", "web_evidence", "outputs",
                                           "code_dirty")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
