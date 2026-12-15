"""Claim Ledger read-only API: contract v1 under /v1 (M3-05, docs/api/openapi.yaml, ADR-0021), built on the M2-07 sample API.

Reads, never writes. Two modes:
- label-store mode (BUNDLE_DIR set; the Cloud Run image, M3-05.2): the serving bundle that src/api/bundle.py builds offline from a published
  label store (labels/<run>/labels.parquet, ADR-0023), its processed run and its extraction records: claims.parquet (the flat rows, already
  joined; development, purged and live splits, plus the held-out claims when built with --include-heldout, ADR-0025), companies.parquet,
  filings.parquet, predictions.parquet (the M3-04 predictor's batch predictions, keyed by claim id; no rows when it was built without
  them) and bundle.json (inputs, counts, data version line, model version, notice). The source sentence is the record's raw_span.
- sample mode (BUNDLE_DIR unset; the compose sample stack, `make run`), with the inputs below.
Sample mode reads:
- SAMPLE_DIR: the sample `processed` tables (dim_company, filings, sentences), default data/sample/processed;
- RESOLVED_PATH: the resolver output resolved_v0.parquet (M2-06), default out/resolve/resolved_v0.parquet;
- EXTRACTIONS_PATH: the extraction records (schema v0 JSONL, ext_doc_v1) the resolver ran on, default data/sample/extractions/ext_doc_v1.records.jsonl;
  the resolver output has the verdicts and numbers, the records have the claim fields and the source sentence, joined by proposition_id;
- PREDICTIONS_PATH: the M2-09 numeric baselines on development claims (baselines_dev.parquet), default out/predict/baselines_dev.parquet;
  one row per evaluation claim at its first issue (t0 2018-2024), keyed by proposition_id; held-out rows (t0 from 2025) are never in it.
A missing resolver or predictions file is not an error: claims are then empty, or shown without a prediction, and the response says why
(`/v1/ready` reports it as not ready). A missing extraction file only leaves the claim fields and the source sentence empty.

Other config: GIT_COMMIT (set at build), DATA_VERSION_API (the data version line of the served inputs; default: the bundle's line), STAGE_STATUS_DIR (where the batch
stages wrote their stage_status.json), MODEL_VERSION (default: the bundle's M3-04 model version, else `baseline`), DATA_NOTICE (the data-scope
sentence that starts every notice, default: the bundle's notice, else "Sample data."), CORS_ALLOW_ORIGINS (comma-separated browser origins allowed to call the API;
empty = no CORS headers), GOOGLE_CLOUD_PROJECT (only to link log lines to Cloud Trace), OPENAPI_PATH (the contract served at /openapi.json).
Every response carries data_version and model_version. The M2-07 unversioned paths stay as hidden aliases for the MS2 page.
"""
from __future__ import annotations

import bisect
import datetime as dt
import hashlib
import json
import logging
import math
import os
import re
import sys
import time
import traceback
import uuid
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import pyarrow.parquet as pq
import yaml
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .rows import FLAT_COLUMNS, RESOLVER_COLUMNS, FlatRow, flat_row

API_VERSION = "0.6.0"
CONTRACT_VERSION = "1.6.0"   # info.version of docs/api/openapi.yaml
REPO_ROOT = Path(__file__).resolve().parents[2]



@asynccontextmanager
async def _lifespan(_app):
    """Label-store mode loads and indexes the bundle before the first request (a few seconds), so no request waits for it."""
    if _bundle_dir() is not None:
        rows = _resolved()
        if rows is not None:
            _index(rows)
    yield


app = FastAPI(title="Claim Ledger API", version=API_VERSION, lifespan=_lifespan)
log = logging.getLogger("claimledger.api")
if not log.handlers:
    _h = logging.StreamHandler(sys.stdout)   # Cloud Run sends stdout to Cloud Logging, which parses one JSON object per line
    _h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)

SCORED_VERDICTS = {"fulfilled", "not_fulfilled", "withdrawn", "indeterminate"}
SCORED_STATUSES = {"fulfilled", "not_fulfilled", "withdrawn"}   # counted as scored in counts and the ledger
MetricFamily = Literal["revenue", "gross_margin", "capex", "other", "none"]
Horizon = Literal["quarter", "half", "year"]
HORIZON_ORDER = {"quarter": 0, "half": 1, "year": 2}


class NotFound(Exception):
    def __init__(self, message: str):
        self.message = message


# ---- configuration --------------------------------------------------------------------------------------------------

def _bundle_dir() -> Path | None:
    """The serving bundle built by src/api/bundle.py from a label store (M3-05.2); None = sample mode."""
    value = os.environ.get("BUNDLE_DIR", "").strip()
    return Path(value) if value else None


_meta_cache: dict[str, Any] = {"key": None, "meta": {}}


def _bundle_meta() -> dict[str, Any]:
    """bundle.json of the serving bundle (cached per modification time); empty in sample mode or when the file is missing."""
    bundle = _bundle_dir()
    path = bundle / "bundle.json" if bundle else None
    if path is None or not path.is_file():
        return {}
    key = (str(path), path.stat().st_mtime)
    if _meta_cache["key"] != key:
        _meta_cache.update(key=key, meta=json.loads(path.read_text()))
    return _meta_cache["meta"]


def _serves_heldout() -> bool:
    """Whether the served bundle includes the held-out claims (bundle.py --include-heldout, ADR-0025)."""
    return "heldout" in (_bundle_meta().get("served_splits") or [])


def _data_version() -> str:
    return os.environ.get("DATA_VERSION_API") or _bundle_meta().get("data_version") or "unknown"


def _model_version() -> str:
    """MODEL_VERSION if set; else the M3-04 artifact version the bundle was built with; else `baseline` (ADR-0021 decision 7)."""
    return os.environ.get("MODEL_VERSION") or (_bundle_meta().get("predictions") or {}).get("model_version") or "baseline"


def _notice() -> str:
    scope = os.environ.get("DATA_NOTICE") or _bundle_meta().get("notice") or "Sample data."
    return scope + " Not investment advice. A miss is not an accusation of bad faith."


def _sample_dir() -> Path:
    return Path(os.environ.get("SAMPLE_DIR", "data/sample/processed"))


def _resolved_path() -> Path:
    return Path(os.environ.get("RESOLVED_PATH", "out/resolve/resolved_v0.parquet"))


def _extractions_path() -> Path:
    return Path(os.environ.get("EXTRACTIONS_PATH", "data/sample/extractions/ext_doc_v1.records.jsonl"))


def _predictions_path() -> Path:
    return Path(os.environ.get("PREDICTIONS_PATH", "out/predict/baselines_dev.parquet"))


def _versions() -> dict[str, str]:
    return {"data_version": _data_version(), "model_version": _model_version()}


# ---- table loading (cached per path and modification time) --------------------------------------------------------

_cache: dict[tuple[str, tuple[str, ...]], tuple[float, list[dict[str, Any]]]] = {}


def _rows(path: Path, columns: list[str] | None = None) -> list[dict[str, Any]] | None:
    """Rows of a parquet file as dicts, or None if the file does not exist. Columns missing from the file are returned as None."""
    if not path.is_file():
        return None
    key = (str(path), tuple(columns or ()))
    mtime = path.stat().st_mtime
    hit = _cache.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    present = set(pq.ParquetFile(path).schema_arrow.names)
    read = [c for c in columns if c in present] if columns else None
    rows = pq.read_table(path, columns=read).to_pylist()
    if columns:
        rows = [{c: r.get(c) for c in columns} for r in rows]
    _cache[key] = (mtime, rows)
    return rows


def _table_path(sample_name: str, bundle_name: str) -> Path:
    bundle = _bundle_dir()
    return bundle / bundle_name if bundle else _sample_dir() / sample_name


def _companies() -> list[dict[str, Any]]:
    return _rows(_table_path("dim_company.parquet", "companies.parquet"), ["cik", "ticker_2015", "name_universe", "name_sec_now", "fye_month", "n_10k", "n_10q", "n_8k"]) or []


def _filings_by_accession() -> dict[str, dict[str, Any]]:
    rows = _rows(_table_path("filings.parquet", "filings.parquet"), ["accession", "cik", "form", "filing_date", "t0_date"]) or []
    if _filings_cache.get("rows") is not rows:   # the dicts are rebuilt only when the cached rows change
        by_cik: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            by_cik.setdefault(r["cik"], []).append(r)
        _filings_cache.update(rows=rows, by_accession={r["accession"]: r for r in rows}, by_cik=by_cik)
    return _filings_cache["by_accession"]


def _filings_of(cik: str) -> list[dict[str, Any]]:
    """The served filings of one company (only filings that carry a claim are in the bundle's filings.parquet)."""
    _filings_by_accession()
    return _filings_cache["by_cik"].get(cik, [])


_filings_cache: dict[str, Any] = {}


_sent_index: dict[str, Any] = {"key": None, "text": {}}


def _sentence_text(sent_id: str | None) -> str | None:
    """Source sentence text by sent_id from the sample sentences table (index rebuilt when the file changes). The bundle has no
    sentences table: in label-store mode the text is the extraction record's raw_span."""
    path = _sample_dir() / "sentences.parquet"
    if not sent_id or _bundle_dir() is not None or not path.is_file():
        return None
    key = (str(path), path.stat().st_mtime)
    if _sent_index["key"] != key:
        t = pq.read_table(path, columns=["sent_id", "text"])
        _sent_index.update(key=key, text=dict(zip(t.column("sent_id").to_pylist(), t.column("text").to_pylist())))
    return _sent_index["text"].get(sent_id)


# Columns read from the M2-09 baselines file (src/predict/README.md); the resolver columns are in rows.py.
PREDICTION_COLUMNS = ["proposition_id", "b1_p", "b1_label", "b2_p", "b2_label", "b2_n_train", "b3_pred", "b3_label",
                      "b4_pred", "b4_label", "b4_n_history", "b4_fallback"]
BASELINE_VERDICTS = {"fulfilled", "not_fulfilled"}   # M2-09 builds baselines on these scored verdicts only
BASELINE_FIRST_EVAL_YEAR = 2018   # M2-09 default: earlier claims have no history, so no baseline row
HELD_OUT_FROM = "2025-01-01"      # the held-out test; M2-09 never loads these rows

_records_cache: dict[str, Any] = {"key": None, "rows": {}}


def _records() -> dict[str, dict[str, Any]]:
    """Extraction records by proposition_id (index rebuilt when the file changes); empty if the file does not exist."""
    path = _extractions_path()
    if not path.is_file():
        return {}
    key = (str(path), path.stat().st_mtime)
    if _records_cache["key"] != key:
        rows = {}
        with path.open() as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    rows[rec["proposition_id"]] = rec
        _records_cache.update(key=key, rows=rows)
    return _records_cache["rows"]


def _resolved() -> list[dict[str, Any]] | None:
    """One flat row per proposition (rows.FLAT_COLUMNS): the resolver's verdict and numbers joined with the claim fields and the source
    text of its record. Label-store mode reads the rows the bundle builder already joined; sample mode joins at request time."""
    bundle = _bundle_dir()
    if bundle is not None:
        return _claim_rows(bundle / "claims.parquet")
    res = _rows(_resolved_path(), RESOLVER_COLUMNS)
    if res is None:
        return None
    recs = _records()
    return [flat_row(r, recs.get(r["proposition_id"])) for r in res]


# columns whose values are (almost) all different; every other column's equal values are shared between rows to save memory
_UNIQUE_COLUMNS = {"proposition_id", "sent_id", "raw_span"}
_claims_cache: dict[str, Any] = {"key": None, "rows": None}


def _claim_rows(path: Path) -> list[FlatRow] | None:
    """The bundle's claims.parquet as compact rows (cached per modification time); None if the file does not exist."""
    if not path.is_file():
        return None
    key = (str(path), path.stat().st_mtime)
    if _claims_cache["key"] != key:
        table = pq.read_table(path, columns=FLAT_COLUMNS)
        columns = []
        for name in FLAT_COLUMNS:
            values = table.column(name).to_pylist()
            if name not in _UNIQUE_COLUMNS:
                shared: dict[Any, Any] = {}
                values = [shared.setdefault(v, v) for v in values]
            columns.append(values)
        del table
        _claims_cache.update(key=key, rows=[FlatRow._make(v) for v in zip(*columns)])
    return _claims_cache["rows"]


_index_cache: dict[str, Any] = {}


def _index(resolved: list[dict[str, Any]]) -> dict[str, Any]:
    """Rows by claim id and by company, and scored counts per (metric family, horizon) and company, for one list of rows.
    Rebuilt only when the list object changes (label-store mode keeps one cached list; sample mode builds a new one per request)."""
    if _index_cache.get("rows") is not resolved:
        by_pid: dict[str, dict[str, Any]] = {}
        by_cik: dict[str, list[dict[str, Any]]] = {}
        scored: dict[tuple, dict[str, list[int]]] = {}   # (family, horizon) -> cik -> [n_scored, n_fulfilled]
        for r in resolved:
            by_pid[r["proposition_id"]] = r
            by_cik.setdefault(r["cik"], []).append(r)
            st = _status(r)
            if st in SCORED_STATUSES:
                c = scored.setdefault((r["metric_family"], _horizon(r["target_period"])), {}).setdefault(r["cik"], [0, 0])
                c[0] += 1
                c[1] += st == "fulfilled"
        _index_cache.update(rows=resolved, by_pid=by_pid, by_cik=by_cik, scored=scored)
    return _index_cache


def _predictions() -> dict[str, dict[str, Any]] | None:
    rows = _rows(_predictions_path(), PREDICTION_COLUMNS)
    return None if rows is None else {r["proposition_id"]: r for r in rows}


def _model_path() -> Path | None:
    bundle = _bundle_dir()
    return bundle / "predictions.parquet" if bundle else None


_model_cache: dict[str, Any] = {}


def _model_predictions() -> dict[str, dict[str, Any]]:
    """The M3-04 predictions of the bundle by claim id (bundle.py --predictions); empty in sample mode or when there are none."""
    path = _model_path()
    rows = _rows(path) if path is not None else None
    if not rows:
        return {}
    if _model_cache.get("source") is not rows:   # _rows returns the same list until the file changes
        _model_cache.update(source=rows, rows={r["claim_id"]: r for r in rows})
    return _model_cache["rows"]


_table_cache: dict[str, dict[str, Any]] = {}


def _bundle_table(name: str) -> dict[str, dict[str, Any]]:
    """A bundle table keyed by claim id (dynamic.parquet, analyst.parquet, combined.parquet, families.parquet; bundle.py); empty in
    sample mode or without rows."""
    bundle = _bundle_dir()
    rows = _rows(bundle / name) if bundle else None
    if not rows:
        return {}
    cache = _table_cache.setdefault(name, {})
    if cache.get("source") is not rows:   # _rows returns the same list until the file changes
        cache.update(source=rows, rows={r["claim_id"]: r for r in rows})
    return cache["rows"]


_published_cache: dict[str, Any] = {"source": None, "rows": {}}


def _published(claim_id: str) -> list[dict[str, Any]]:
    """Contract 1.5.0 (ADR-0051): the points earlier weekly serving runs published for a live claim (bundle.py --published,
    published.parquet), oldest first; empty in sample mode, in a bundle without the file, or for a claim with none."""
    bundle = _bundle_dir()
    rows = _rows(bundle / "published.parquet") if bundle else None
    if not rows:
        return []
    if _published_cache["source"] is not rows:   # _rows returns the same list until the file changes
        by: dict[str, list[dict[str, Any]]] = {}
        for p in rows:
            by.setdefault(p["claim_id"], []).append({"as_of": p["as_of"], "horizon": p["horizon"], "p_fulfilled": p["p_fulfilled"],
                                                     "model_version": p["model_version"], "serving_run": p["serving_run"]})
        for points in by.values():
            points.sort(key=lambda x: x["as_of"])
        _published_cache.update(source=rows, rows=by)
    return [dict(x) for x in _published_cache["rows"].get(claim_id, [])]


# ---- response shapes ------------------------------------------------------------------------------------------------

def _iso(v: Any) -> Any:
    return v.isoformat() if hasattr(v, "isoformat") else v


def _day(v: Any) -> str | None:
    """A date or datetime as YYYY-MM-DD, for comparisons; None stays None."""
    return None if v is None else str(_iso(v))[:10]


def _filing_url(cik: str | None, accession: str | None) -> str | None:
    if not cik or not accession:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"


@lru_cache(maxsize=4096)
def _horizon(target_period: str | None) -> str | None:
    if not target_period:
        return None
    m = re.fullmatch(r"FY\d{4}(?:(Q)[1-4]|(H)[12])?", target_period)
    if not m:
        return None
    return "quarter" if m.group(1) else "half" if m.group(2) else "year"


def _wilson(k: int, n: int, z: float = 1.959963984540054) -> dict[str, Any] | None:
    """95% Wilson score interval for k successes in n; None when n is 0."""
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"low": round(max(0.0, centre - half), 4), "high": round(min(1.0, centre + half), 4), "level": 0.95, "method": "wilson"}


def _prediction_block(r: dict[str, Any], predictions: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    """The M2-09 baseline estimates for a claim, kept apart from the actual; or why there are none."""
    unit = r["actual_unit"] or r["unit"]
    p = (predictions or {}).get(r["proposition_id"])
    if p is None:
        t0 = str(_iso(r["t0_date"]) or "")
        if _bundle_dir() is not None and t0 >= HELD_OUT_FROM and r["verdict"] in BASELINE_VERDICTS:
            reason = "held-out test claim (issued from 2025-01-01, outcome known): no estimate is shown before the final evaluation (M4-02)"
        elif predictions is None and _bundle_dir() is not None:
            reason = ("no M2-09 baselines for this label store (M2-09 ran on resolve_v0); the M3-04 predictor's estimate is in "
                      "`model`, and POST /v1/predict gives the development base rate")
        elif predictions is None:
            reason = "no baselines file (M2-09 not run)"
        elif t0 >= HELD_OUT_FROM:
            reason = "held-out period (t0 from 2025): baselines are not scored on it before the final evaluation"
        elif r["verdict"] not in BASELINE_VERDICTS or r["unscorable_reason"]:
            reason = ("this claim was not scored (no fulfilled / not fulfilled verdict), so there is no outcome to build "
                      "baselines on; M2-09 only covers scored claims")
        elif t0 and int(t0[:4]) < BASELINE_FIRST_EVAL_YEAR:
            reason = f"before {BASELINE_FIRST_EVAL_YEAR}: baselines need earlier history"
        else:
            reason = ("the same guidance was mentioned more than once; M2-09 keeps one row per claim, on its first mention "
                      "(or this claim was purged or had too little history)")
        return {"status": "not_available", "source": "m2_09_numeric_baselines", "unit": None, "baselines": [], "reason": reason,
                "model": _model_block(r)}

    def implied(label: Any) -> bool | None:
        return None if label is None else bool(label)
    note4 = None
    if p["b4_fallback"]:
        note4 = "too little company history: falls back to the guidance midpoint"
    elif p["b4_n_history"] is not None:
        note4 = f"{p['b4_n_history']} earlier resolved claims of this company"
    baselines = [
        {"id": "b1", "name": "always fulfilled", "kind": "probability", "value": None, "p_fulfilled": p["b1_p"],
         "implied_fulfilled": implied(p["b1_label"]), "note": None},
        {"id": "b2", "name": "development base rate", "kind": "probability", "value": None, "p_fulfilled": p["b2_p"],
         "implied_fulfilled": implied(p["b2_label"]), "note": None if p["b2_n_train"] is None else f"fit on {int(p['b2_n_train'])} earlier claims"},
        {"id": "b3", "name": "guidance midpoint", "kind": "number", "value": p["b3_pred"], "p_fulfilled": None,
         "implied_fulfilled": implied(p["b3_label"]), "note": None},
        {"id": "b4", "name": "prior surprise", "kind": "number", "value": p["b4_pred"], "p_fulfilled": None,
         "implied_fulfilled": implied(p["b4_label"]), "note": note4},
    ]
    return {"status": "available", "source": "m2_09_numeric_baselines", "unit": unit, "baselines": baselines, "reason": None,
            "model": _model_block(r)}


OPEN_REASON = "not_yet_reported"   # the resolver's reason for a claim whose outcome is not public yet (src/resolve/split.py)


def _split(r: dict[str, Any]) -> str | None:
    """The claim's split, by the rule of src/resolve/split.py split_of (that module is not in the API image)."""
    t0 = _day(r["t0_date"])
    if t0 is None:
        return None
    is_open = r["verdict_reason"] == OPEN_REASON
    if t0 < HELD_OUT_FROM:
        return "purged" if is_open or (_day(r["fact_filed_date"]) or "") >= HELD_OUT_FROM else "development"
    return "live" if is_open else "heldout"


def _fit_note(fit: str | None) -> str | None:
    m = re.fullmatch(r"fold_(\d{4})", fit or "")
    if m:
        y = int(m.group(1))
        # the M3-04 folds split by the date the outcome was reported (longtimenos, ADR-0021 review 2026-11-09)
        return (f"out of sample: rolling fold {y}, fitted on development claims whose outcome was reported before {y - 1} and "
                f"calibrated on those reported in {y - 1}, so every outcome it used was public before this claim was issued")
    if fit == "final":
        return ("final model, fitted and calibrated on development claims, whose outcomes were all reported before 2025; this "
                "claim's outcome is not reported yet")
    return None


def _model_block(r: dict[str, Any]) -> dict[str, Any]:
    """The M3-04 predictor's estimate of the claim's realized value with its interval (ADR-0021 decision 7), or why there is none.
    Kept apart from the actual. Its fulfilment probability is not shown (D8 proposal: the API keeps the development base rate)."""
    m = _model_predictions().get(r["proposition_id"])
    out = {"status": "not_available", "model_version": None, "kind": "number", "value": None, "low": None, "high": None,
           "level": None, "unit": None, "fit": None, "note": None, "as_of": None, "first_issue_id": None, "reason": None}
    split = _split(r)
    if m is not None:
        return {**out, "status": "available", "model_version": _model_version(), "value": m["value_q50"], "low": m["value_q10"],
                "high": m["value_q90"], "level": m["interval_level"], "unit": m["unit"], "fit": m["model_source"],
                "note": _fit_note(m["model_source"]), "as_of": _day(m["as_of"]), "first_issue_id": m["first_issue_id"]}
    meta = _bundle_meta().get("predictions") or {}
    first_fold = meta.get("first_fold_year")
    t0 = _day(r["t0_date"]) or ""
    if split == "heldout" and _is_scored(r):   # the same rule as POST /v1/predict's withheld
        return {**out, "status": "withheld", "reason": ("held-out test claim (issued from 2025-01-01) with a verdict: its prediction "
                                                        "is scored once in the final evaluation (M4-02) and not shown before")}
    if not meta:
        reason = "no M3-04 predictions in this deployment"
    elif split == "purged":
        reason = ("purged: issued before 2025-01-01 but its outcome was reported later, so it is in neither the predictor's "
                  "development data nor its live predictions")
    elif r["unscorable_reason"] or (split in ("development", "heldout") and r["verdict"] not in BASELINE_VERDICTS):
        reason = ("not predicted: the predictor covers open claims and development claims with a fulfilled or not fulfilled "
                  "verdict")
    elif split == "development" and first_fold and t0[:4].isdigit() and int(t0[:4]) < first_fold:
        reason = (f"issued before {first_fold}: there are no earlier years to fit an out-of-sample model on")
    else:
        reason = ("not predicted by this model version: it covers level and year-over-year percent claims first issued from its "
                  "first fold year on, and leaves out a few as implausible (its run.json counts them; src/predict/README.md)")
    return {**out, "reason": reason}


WITHHELD_REASON = ("held-out test claim (issued from 2025-01-01) with a verdict: its prediction is scored once in the final "
                   "evaluation (M4-02) and not shown before")


# the three probabilities of a live revenue claim shown side by side, in one shape (bundle.py writes each table in DYNAMIC_COLUMNS):
# block -> (bundle table, bundle.json key, name used in the reasons). dynamic: the frozen B2p (contract 1.2.0, M4-11.5); analyst:
# ADR-0041's consensus-only model and combined: B2, B2px or B2p (contract 1.3.0, M4-11.6)
PROBABILITY_BLOCKS = {
    "dynamic": ("dynamic.parquet", "dynamic", "dynamic probability"),
    "analyst_probability": ("analyst.parquet", "analyst", "analyst probability"),
    "combined_probability": ("combined.parquet", "combined", "combined probability"),
}


def _dynamic_block(r: dict[str, Any], block: str = "dynamic") -> dict[str, Any]:
    """Contract 1.2.0: the frozen B2p's probability of a live claim at its current horizon (M4-11.5), or why there is none. Since
    contract 1.3.0 (M4-11.6) the same code builds `analyst_probability` and `combined_probability` from their own tables; a
    `not_available` row's reason (e.g. the consensus freshness gate) is passed through unchanged. Contract 1.5.0 (ADR-0051): the
    `dynamic` block also has `published`, the points earlier weekly runs published, for live claims only (empty otherwise)."""
    table, key, name = PROBABILITY_BLOCKS[block]
    out = {"status": "not_available", "display": None, "p_fulfilled": None, "horizon": None, "as_of": None, "expected_release": None,
           "model": None, "model_version": None, "previous": None, "changes": [], "history": [],
           **({"published": [], "events": []} if block == "dynamic" else {}), "label_run_id": None, "reason": None}
    split = _split(r)
    if split == "heldout" and _is_scored(r):
        return {**out, "status": "withheld", "reason": WITHHELD_REASON}
    d = _bundle_table(table).get(r["proposition_id"])
    meta = _bundle_meta().get(key) or {}
    if d is not None and d["status"] == "available":
        shown = {**out, "status": "available", "display": meta.get("display", "shown"), "p_fulfilled": d["p_fulfilled"],
                 "horizon": d["horizon"], "as_of": d["as_of"], "expected_release": d["expected_release"], "model": d["model"],
                 "model_version": d["model_version"], "previous": json.loads(d["previous"]) if d["previous"] else None,
                 "changes": json.loads(d["changes"] or "[]"), "history": json.loads(d["history"] or "[]"),
                 "label_run_id": d["label_run_id"]}
        if block == "dynamic" and split == "live":     # never for a held-out, purged or development claim (ADR-0025, ADR-0051)
            shown["published"] = _published(r["proposition_id"])
            shown["events"] = _events(r, d["as_of"])
        return shown
    if d is not None:
        reason = d["reason"] or f"no {name} for this claim"
    elif not meta:
        reason = f"no {name} in this deployment"
    elif split != "live":
        reason = f"the {name} covers open (live) claims only"
    elif r["metric_family"] != "revenue":
        reason = f"the {name} covers revenue claims only (M4-11)"
    else:
        reason = "not predicted by this model version (src/predict/README.md, \"Serving live claims\")"
    return {**out, "reason": reason}


# ---- contract 1.6.0 (ADR-0052): what became public for a live claim, the markers of the claim page's chart -------------------

REPORT_FORMS = ("10-Q", "10-K")
_GUIDANCE_KEY = ("metric_family", "target_period", "comparison", "base_period", "unit")


def _close(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-12)


def _same_guidance(m: dict[str, Any], r: dict[str, Any]) -> bool:
    """Reaffirmed: the same op and magnitude (src/predict/dynamic.py `_same` compares op and both bounds)."""
    return m["op"] == r["op"] and all(_close(m[k], r[k]) for k in ("value", "low", "high"))


def _fiscal_period(date: str, fye_month: Any, form: str | None) -> str | None:
    """Q1, Q2, Q3 or FY: FY for a 10-K; otherwise the last fiscal quarter that ended before `date`, counted from the company's fiscal
    year end month. None when the month is unknown, or when a 10-Q would be FY (an unusual filing; better unlabelled than wrong)."""
    if form == "10-K":
        return "FY"
    try:
        fye = int(fye_month)
    except (TypeError, ValueError):
        return None
    if not 1 <= fye <= 12:
        return None
    month = int(date[5:7])
    for k in range(1, 13):                # months before the filing month: their last day is before the filing date
        m = (month - k - 1) % 12 + 1
        if (m - fye) % 3 == 0:
            n = (m - fye) % 12 // 3
            period = "FY" if n == 0 else f"Q{n}"
            return None if period == "FY" and form == "10-Q" else period
    return None


def _events(r: dict[str, Any], as_of: Any) -> list[dict[str, Any]]:
    """Contract 1.6.0 (ADR-0052): what became public in (t0, as_of] for a live claim, oldest first, derived from the bundle: later
    served claims with the same guidance key (`guidance_reaffirmed` / `guidance_updated`, one per filing and kind) and the company's
    10-Q and 10-K filings (`quarter_reported`, one per accession: the first-reported facts of resolved claims, then the served
    filings). Only filings that carry a claim are in the bundle, so a report without one is missed (ADR-0052, Consequences)."""
    t0, end = _day(r["t0_date"]), _day(as_of)
    if not t0 or not end:
        return []
    resolved, filings, companies = _resolved() or [], _filings_by_accession(), _companies()
    src = _events_cache["source"]
    # the cached tables stay the same objects until their files change; holding them keeps that test exact
    if src is None or src[0] is not resolved or src[1] is not filings or src[2] is not companies:
        _events_cache.update(source=(resolved, filings, companies), by={})
    key_ = (r["proposition_id"], end)
    if key_ not in _events_cache["by"]:
        _events_cache["by"][key_] = _derive_events(r, t0, end, _index(resolved)["by_cik"].get(r["cik"], []), filings)
    return [dict(e) for e in _events_cache["by"][key_]]


_events_cache: dict[str, Any] = {"source": None, "by": {}}


def _derive_events(r: dict[str, Any], t0: str, end: str, rows: list[dict[str, Any]],
                   filings: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    if not r["unscorable_reason"]:
        key = tuple(r[k] for k in _GUIDANCE_KEY)
        later = [m for m in rows if m["proposition_id"] != r["proposition_id"] and not m["unscorable_reason"]
                 and t0 < (_day(m["t0_date"]) or "") <= end and tuple(m[k] for k in _GUIDANCE_KEY) == key]
        for m in sorted(later, key=lambda m: (_day(m["t0_date"]), m["proposition_id"])):
            d = _day(m["t0_date"])
            kind = "guidance_reaffirmed" if _same_guidance(m, r) else "guidance_updated"
            if (kind, m["accession"]) in seen:
                continue
            seen.add((kind, m["accession"]))
            out.append({"date": d, "kind": kind, "source_id": m["proposition_id"], "filing_url": _filing_url(m["cik"], m["accession"]),
                        "form": (filings.get(m["accession"] or "") or {}).get("form"), "fiscal_period": None})
    reports: dict[str, str] = {}
    for m in rows:                        # the XBRL fact's filing date, as the model dates a reported quarter
        if m["fact_accession"] and m["fact_filed_date"] and (m["verdict_source"] or "xbrl") == "xbrl":
            day_ = _day(m["fact_filed_date"])
            reports[m["fact_accession"]] = min(day_, reports.get(m["fact_accession"], day_))
    for f in _filings_of(r["cik"]):
        if f["form"] in REPORT_FORMS and f["filing_date"] is not None:
            reports.setdefault(f["accession"], _day(f["filing_date"]))
    fye = next((c["fye_month"] for c in _companies() if c["cik"] == r["cik"]), None)
    for acc, d in reports.items():
        if t0 < d <= end:
            form = (filings.get(acc) or {}).get("form")
            out.append({"date": d, "kind": "quarter_reported", "source_id": acc, "filing_url": _filing_url(r["cik"], acc),
                        "form": form, "fiscal_period": _fiscal_period(d, fye, form)})
    return sorted(out, key=lambda e: (e["date"], e["kind"] != "quarter_reported", e["kind"], e["source_id"]))


def _family_block(r: dict[str, Any]) -> dict[str, Any]:
    """Contract 1.2.0: the probability from the claim's metric-family model (M4-15, ADR-0043) with the family's base rate."""
    out = {"status": "not_available", "display": None, "family": None, "p_fulfilled": None, "base_rate": None, "as_of": None,
           "model_version": None, "label_run_id": None, "reason": None}
    split = _split(r)
    if split == "heldout" and _is_scored(r):
        return {**out, "status": "withheld", "reason": WITHHELD_REASON}
    f = _bundle_table("families.parquet").get(r["proposition_id"])
    if f is not None:
        # ADR-0043 item 7: the family model's probability only where it beats the family's base rate; else the base rate alone
        return {**out, "status": "available", "display": "shown" if f["shown"] else "reported_only", "family": f["family"],
                "p_fulfilled": f["p_fulfilled"] if f["shown"] else None,
                "base_rate": {"p_fulfilled": f["base_rate"], "n": f["base_rate_n"],
                              "interval": {"low": f["base_rate_low"], "high": f["base_rate_high"], "level": 0.95, "method": "wilson"}},
                "as_of": _day(f["as_of"]), "model_version": f["model_version"], "label_run_id": f["label_run_id"]}
    if not _bundle_meta().get("families"):
        reason = "no family probabilities in this deployment"
    elif split != "live":
        reason = "the family probabilities cover open (live) claims only"
    else:
        reason = "not predicted by the family models (M4-15: claims of a scored family with the fields its model reads)"
    return {**out, "reason": reason}


# ---- contract 1.4.0 (M4-05, ADR-0048): verdict source and evidence, directional verdict, explanation pointer ----------------

VERDICT_SOURCE_DEFAULT = "xbrl"   # the resolver output and label stores before label_store_v2 hold XBRL verdicts only (ADR-0032)
DIRECTIONAL_STATUSES = ("fulfilled", "not_fulfilled", "withdrawn", "indeterminate")


def _is_open(r: dict[str, Any]) -> bool:
    """No verdict yet: no resolver verdict, or `indeterminate` because the outcome is not public yet (the label store's open claims)."""
    return r["verdict"] not in SCORED_VERDICTS or r["verdict_reason"] == OPEN_REASON


def _verdict_source(r: dict[str, Any]) -> str | None:
    return None if _is_open(r) else (r["verdict_source"] or VERDICT_SOURCE_DEFAULT)


def _evidence(r: dict[str, Any]) -> list[dict[str, Any]]:
    """The documents the verdict rests on (ADR-0032 decision 3), one entry each; empty without a verdict (ADR-0048 decision 2)."""
    if _is_open(r):
        return []
    empty = {"accession": None, "sent_id": None, "quote": None, "url": None, "filing_url": None, "retrieved_at": None,
             "content_hash": None}
    out, source = [], _verdict_source(r)
    if r["verdict"] == "withdrawn" and r["withdrawal_accession"]:
        out.append({**empty, "kind": "sec_sentence", "accession": r["withdrawal_accession"], "sent_id": r["withdrawal_sent_id"],
                    "quote": r["withdrawal_quote"], "filing_url": _filing_url(r["cik"], r["withdrawal_accession"])})
    if source == "xbrl" and r["fact_accession"]:
        out.append({**empty, "kind": "xbrl_fact", "accession": r["fact_accession"], "filing_url": _filing_url(r["cik"], r["fact_accession"])})
    elif source in ("company_release", "sec_filing_text") and r["evidence_accession"]:
        out.append({**empty, "kind": "sec_sentence", "accession": r["evidence_accession"], "quote": r["evidence_quote"],
                    "filing_url": _filing_url(r["cik"], r["evidence_accession"])})
    elif source == "web" and r["evidence_url"]:
        out.append({**empty, "kind": "web_page", "quote": r["evidence_quote"], "url": r["evidence_url"],
                    "retrieved_at": r["retrieved_at"], "content_hash": r["content_hash"]})
    return out


def _directional(r: dict[str, Any]) -> dict[str, Any]:
    """ADR-0027's directional verdict (label_store_v4+), shown next to the main verdict, never instead of it."""
    v, reason = r["dir_verdict"], r["dir_reason"]
    if v is None:
        return {"status": "not_scored", "reason": "no directional verdict in this deployment (label_store_v4+)", "direction": None}
    if v == "indeterminate" and reason == OPEN_REASON:
        return {"status": "not_resolved", "reason": reason, "direction": r["dir_direction"]}
    return {"status": v if v in DIRECTIONAL_STATUSES else "not_scored", "reason": reason, "direction": r["dir_direction"]}


def _status(r: dict[str, Any]) -> str:
    """The claim's status as shown in the item: not_scored (extractor marked it unscorable), a resolver verdict, or not_resolved."""
    if r["unscorable_reason"]:
        return "not_scored"
    return r["verdict"] if r["verdict"] in SCORED_VERDICTS else "not_resolved"


def _is_scored(r: dict[str, Any]) -> bool:
    """Counted as scored: a verdict that says whether the guidance was met (not indeterminate, not unscorable)."""
    return _status(r) in SCORED_STATUSES


def _guidance(r: dict[str, Any]) -> dict[str, Any]:
    return {"op": r["op"], "value": r["value"], "low": r["low"], "high": r["high"], "unit": r["unit"]}


def _claim_item(r: dict[str, Any], tickers: dict[str, str], filings: dict[str, dict[str, Any]],
                predictions: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    """One claim in the one shape used by both the list and the detail endpoint."""
    filing = filings.get(r["accession"] or "", {})
    scorable = not r["unscorable_reason"]
    verdict = r["verdict"] if r["verdict"] in SCORED_VERDICTS else None
    if not scorable:
        verdict_block = {"status": "not_scored", "reason": r["unscorable_reason"]}
    elif verdict is None:
        verdict_block = {"status": "not_resolved", "reason": r["verdict_reason"] or "no verdict in the resolver output"}
    else:
        verdict_block = {"status": verdict, "reason": r["verdict_reason"]}
    verdict_block.update(source=_verdict_source(r) if scorable else None, evidence=_evidence(r) if scorable else [],
                         resolved_at=_day(r["fact_filed_date"]) if scorable and not _is_open(r) else None,
                         directional=_directional(r))
    if r["realized_value"] is not None:
        actual = {"status": "available", "value": r["realized_value"], "base_value": r["base_value"], "unit": r["actual_unit"] or r["unit"],
                  "fact_accession": r["fact_accession"], "reported_on": _iso(r["fact_filed_date"]),
                  "filing_url": _filing_url(r["cik"], r["fact_accession"]), "reason": None}
    else:
        actual = {"status": "not_available", "value": None, "base_value": None, "unit": r["unit"], "fact_accession": None,
                  "reported_on": None, "filing_url": None,
                  "reason": r["verdict_reason"] or ("not scored: " + r["unscorable_reason"] if not scorable else "no first-reported fact yet")}
    prediction = _prediction_block(r, predictions)
    return {
        "claim_id": r["proposition_id"],
        "cik": r["cik"],
        "ticker": tickers.get(r["cik"]),
        "claim": {
            "metric_family": r["metric_family"], "metric_text": r["metric_text"], "basis": r["basis"],
            "target_period": r["target_period"], "target_period_kind": r["target_period_kind"], "horizon": _horizon(r["target_period"]),
            "comparison": r["comparison"], "base_period": r["base_period"],
            "guidance": _guidance(r),
            "conditionality": r["conditionality"],
            "resolvability_tier": r["extractor_tier"],
        },
        "source": {
            "accession": r["accession"], "form": filing.get("form"), "t0_date": _iso(r["t0_date"] or filing.get("t0_date")),
            "sent_id": r["sent_id"], "text": _sentence_text(r["sent_id"]) or r["raw_span"],
            "filing_url": _filing_url(r["cik"], r["accession"]),
        },
        "scorable": scorable,
        "verdict": verdict_block,
        "actual": actual,
        "prediction": prediction,
        "dynamic": _dynamic_block(r),
        "analyst_probability": _dynamic_block(r, "analyst_probability"),
        "combined_probability": _dynamic_block(r, "combined_probability"),
        "family_probability": _family_block(r),
        "resolver_version": r["resolver_version"],
        "explanation": _explanation_ref(r),
    }


# ---- base rates and template explanations (contract 1.4.0, ADR-0048 decisions 4 and 5) ------------------------------------

_base_index: dict[str, Any] = {}


def _base_rate(resolved: list[dict[str, Any]], family: str | None, cutoff: str) -> tuple[int, int]:
    """(fulfilled, n) of the development claims of `family` whose outcome was reported before `cutoff`: the base rate of
    POST /v1/predict (BASE_RATE_METHOD). Sorted outcome dates per family, so one claim costs a binary search, not a scan."""
    if _base_index.get("rows") is not resolved:
        by_family: dict[Any, list[tuple[str, int]]] = {}
        for x in resolved:
            day = _day(x["fact_filed_date"])
            if (not x["unscorable_reason"] and x["verdict"] in BASELINE_VERDICTS and day is not None
                    and (_day(x["t0_date"]) or "9999") < HELD_OUT_FROM):
                by_family.setdefault(x["metric_family"], []).append((day, int(x["verdict"] == "fulfilled")))
        index = {}
        for fam, items in by_family.items():
            items.sort()
            days, cum, k = [], [0], 0
            for day, ok in items:
                days.append(day)
                k += ok
                cum.append(k)
            index[fam] = (days, cum)
        _base_index.update(rows=resolved, index=index)
    days, cum = _base_index["index"].get(family, ([], [0]))
    n = bisect.bisect_left(days, cutoff)
    return cum[n], n


def _shown_probability(r: dict[str, Any], resolved: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
    """The probability the app shows for a claim, as the explanation describes it: the dynamic probability where it is available and
    shown (ADR-0041 addendum), else the development base rate of POST /v1/predict; or why there is none."""
    t0 = _day(r["t0_date"])
    if _split(r) == "heldout" and _is_scored(r):
        return None, WITHHELD_REASON
    if r["unscorable_reason"]:
        return None, f"the claim is not scorable ({r['unscorable_reason']}), so no probability is shown"
    dyn = _dynamic_block(r)
    if dyn["status"] == "available" and dyn["display"] == "shown":
        return {"p_fulfilled": dyn["p_fulfilled"], "interval": None, "source": "dynamic", "as_of": dyn["as_of"],
                "model_version": dyn["model_version"], "n": None}, None
    if t0 is None:
        return None, "the claim has no t0, so no point-in-time probability exists"
    k, n = _base_rate(resolved, r["metric_family"], min(t0, HELD_OUT_FROM))
    if n < MIN_SUPPORT:
        return None, f"{n} development claims of this metric family had their outcome reported before t0; at least {MIN_SUPPORT} are needed"
    return {"p_fulfilled": round(k / n, 4), "interval": _wilson(k, n), "source": "base_rate", "as_of": t0, "model_version": None,
            "n": n}, None


_expl_cache: dict[str, Any] = {"key": None, "rows": {}}


def _explanations() -> dict[str, dict[str, Any]]:
    """M4-10's cached LLM explanations in the serving bundle (`explanations.jsonl`, bundle.py --explanations, M4-05.9) by claim id,
    cached per modification time; empty in sample mode or without the file."""
    bundle = _bundle_dir()
    path = bundle / "explanations.jsonl" if bundle else None
    if path is None or not path.is_file():
        return {}
    key = (str(path), path.stat().st_mtime)
    if _expl_cache["key"] != key:
        rows: dict[str, dict[str, Any]] = {}
        with open(path) as f:
            for raw in f:
                if raw.strip():
                    x = json.loads(raw)
                    rows[x["claim_id"]] = x["explanation"]
        _expl_cache.update(key=key, rows=rows)
    return _expl_cache["rows"]


def _cached_explanation(r: dict[str, Any], prob: dict[str, Any] | None) -> dict[str, Any] | None:
    """M4-05.9: M4-10's LLM explanation of this claim, only while the API shows the probability it was written for (`p_fulfilled` to
    4 decimals, `source` and `as_of`); None otherwise, and the template is served. Never an LLM call at request time."""
    e = _explanations().get(r["proposition_id"]) if prob is not None else None
    if e is None:
        return None
    p = e["probability"]
    if p["source"] == prob["source"] and p["as_of"] == prob["as_of"] and round(p["p_fulfilled"], 4) == round(prob["p_fulfilled"], 4):
        return e
    return None


def _explanation_ref(r: dict[str, Any]) -> dict[str, Any]:
    prob, _ = _shown_probability(r, _resolved() or [])
    if prob is None:
        return {"status": "unavailable", "kind": None, "href": None}
    kind = "llm" if _cached_explanation(r, prob) is not None else "template"
    return {"status": "available", "kind": kind, "href": f"/v1/claims/{quote(r['proposition_id'], safe='')}/explanation"}


TEMPLATE_CAVEATS = [
    "Template explanation (M4-05.9): written from the served values only, without the model's drivers; shown when M4-10 wrote no "
    "explanation for the probability shown now.",
    "Rates count propositions: guidance repeated in later filings counts once per mention.",
    "Not investment advice. A miss is not an accusation of bad faith.",
]


def _rate(k: int, n: int) -> dict[str, Any]:
    return {"n": n, "k": k, "rate": round(k / n, 4) if n else None, "interval": _wilson(k, n)}


def _template_explanation(r: dict[str, Any], resolved: list[dict[str, Any]], tickers: dict[str, str]) -> tuple[dict | None, str | None]:
    """ADR-0048 decision 4: the labelled template explanation of the probability shown, from served values only; no LLM call."""
    prob, reason = _shown_probability(r, resolved)
    if prob is None:
        return None, reason
    key = (r["metric_family"], _horizon(r["target_period"]))
    scored = _index(resolved)["scored"].get(key, {})
    own = scored.get(r["cik"], [0, 0])
    peer_n = sum(v[0] for c, v in scored.items() if c != r["cik"])
    peer_k = sum(v[1] for c, v in scored.items() if c != r["cik"])
    name = tickers.get(r["cik"]) or r["cik"]
    family = (r["metric_family"] or "metric").replace("_", " ")
    where = ("the frozen B2p model's weekly estimate from filings public by then" if prob["source"] == "dynamic" else
             f"the development base rate of {family} claims whose outcome was public before the claim was made (n = {prob['n']})")
    track = (f"{name} met {own[1]} of its {own[0]} scored {family} claims for this horizon" if own[0] else
             f"{name} has no scored {family} claim for this horizon yet")
    peers = (f"other companies met {peer_k} of {peer_n}" if peer_n else "other companies have none")
    text = (f"Probability that the guidance is met: {round(prob['p_fulfilled'] * 100)}%, from {where}, as of {prob['as_of']}. "
            f"{track}; {peers}. Each rate is shown with its sample size, not as a company score.")
    citations = []
    source_text = _sentence_text(r["sent_id"]) or r["raw_span"]
    if r["accession"] and r["sent_id"] and source_text:
        citations.append({"accession": r["accession"], "sent_id": r["sent_id"], "text": source_text,
                          "filing_url": _filing_url(r["cik"], r["accession"])})
    meta = _bundle_meta()
    return {
        "kind": "template", "text": text,
        "probability": {k: prob[k] for k in ("p_fulfilled", "interval", "source", "as_of")},
        "threshold": _guidance(r), "drivers": [],
        "track_record": {"company": _rate(own[1], own[0]), "peer": _rate(peer_k, peer_n)},
        "citations": citations, "caveats": TEMPLATE_CAVEATS, "notice": _notice(),
        "versions": {"predictor": prob["model_version"], "prompt": None, "llm": None,
                     "label_run": meta.get("label_run_id"), "processed_run": meta.get("processed_run")},
    }, None


# ---- errors, headers and request logs -------------------------------------------------------------------------------

_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or "-"


def _error(request: Request, status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"status": status, "code": code, "message": message,
                                                               "request_id": _request_id(request)}, **_versions()})


@app.exception_handler(NotFound)
async def _not_found(request: Request, exc: NotFound) -> JSONResponse:
    return _error(request, 404, "not_found", exc.message)


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error(request, exc.status_code, "not_found" if exc.status_code == 404 else "http_error", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = ", ".join(".".join(str(x) for x in e["loc"][1:]) or e["loc"][0] for e in exc.errors())
    return _error(request, 422, "invalid_parameter", f"invalid value for: {fields}")


def _severity(status: int) -> str:
    return "ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO"


@app.middleware("http")
async def _request_context(request: Request, call_next):
    """Request id, no-store, and one JSON line per request in the shape Cloud Logging parses (severity, trace).
    The line never holds the filing text, query values or a request body."""
    start = time.perf_counter()
    given = request.headers.get("x-request-id", "")
    request.state.request_id = given if _REQUEST_ID.fullmatch(given) else uuid.uuid4().hex
    failure = None
    try:
        response = await call_next(request)
    except Exception as exc:   # an endpoint bug: the uniform error body; the stack (file, line, code; no values) goes to the log only
        failure = {"error_type": type(exc).__name__, "stack_trace": "".join(traceback.format_tb(exc.__traceback__))}
        response = _error(request, 500, "internal_error", "internal error; quote the request id when reporting it")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Request-ID"] = request.state.request_id
    route = request.scope.get("route")
    record = {"severity": _severity(response.status_code), "message": "request", "request_id": request.state.request_id,
              # scope["path"], not request.url.path: a claim id's '#' (sent as %23) would start a URL fragment and be cut off
              "method": request.method, "route": getattr(route, "path", None), "path": request.scope["path"],
              "status": response.status_code, "latency_ms": round((time.perf_counter() - start) * 1000, 1), **_versions()}
    trace, project = request.headers.get("x-cloud-trace-context", "").split("/")[0], os.environ.get("GOOGLE_CLOUD_PROJECT")
    if trace and project:
        record["logging.googleapis.com/trace"] = f"projects/{project}/traces/{trace}"
    if failure:
        record.update(failure)
    log.log(getattr(logging, record["severity"]), json.dumps(record))
    return response


# ---- endpoints (mounted under /v1, and unversioned for the MS2 page) ------------------------------------------------

def _route(method: str, path: str):
    """Register an endpoint at /v1<path> (the contract) and at <path> (the M2-07 alias for the MS2 page, not in the contract).
    Registered on the app itself, not through an included router, so the log line's `route` is the full path template."""
    def register(fn):
        app.add_api_route("/v1" + path, fn, methods=[method])
        app.add_api_route(path, fn, methods=[method], include_in_schema=False)
        return fn
    return register


def _input_state(path: Path, required: bool, rows: int | None = None) -> dict[str, Any]:
    available = path.is_file()
    if available and rows is None and path.suffix == ".parquet":
        rows = pq.ParquetFile(path).metadata.num_rows
    return {"available": available, "required": required, "rows": rows if available else None}


@_route("GET", "/health")
def health() -> dict:
    return {"status": "ok", **_versions()}


@_route("GET", "/ready")
def ready() -> JSONResponse:
    bundle = _bundle_dir()
    if bundle is not None:
        claims = _input_state(bundle / "claims.parquet", True)
        inputs = {
            "companies": _input_state(bundle / "companies.parquet", True),
            "filings": _input_state(bundle / "filings.parquet", True),
            "sentences": {"available": False, "required": False, "rows": None},   # the text is the record's raw_span
            "resolved": claims,
            "extractions": {**claims, "required": False},                         # joined into claims.parquet by the builder
            "predictions": _input_state(bundle / "predictions.parquet", False, len(_model_predictions())),
            "bundle": {"available": (bundle / "bundle.json").is_file(), "required": True, "rows": None},
        }
        ok = all(s["available"] for s in inputs.values() if s["required"])
        return JSONResponse(status_code=200 if ok else 503, content={"ready": ok, **_versions(), "inputs": inputs})
    sample = _sample_dir()
    inputs = {
        "companies": _input_state(sample / "dim_company.parquet", True),
        "filings": _input_state(sample / "filings.parquet", True),
        "sentences": _input_state(sample / "sentences.parquet", False),
        "resolved": _input_state(_resolved_path(), True),
        "extractions": _input_state(_extractions_path(), False, len(_records()) if _extractions_path().is_file() else None),
        "predictions": _input_state(_predictions_path(), False),
    }
    ok = all(s["available"] for s in inputs.values() if s["required"])
    return JSONResponse(status_code=200 if ok else 503, content={"ready": ok, **_versions(), "inputs": inputs})


@_route("GET", "/version")
def version() -> dict:
    status_dir = Path(os.environ.get("STAGE_STATUS_DIR", "out"))
    stages = {}
    for p in sorted(status_dir.glob("*/stage_status.json")):
        s = json.loads(p.read_text())
        stages[s["stage"]] = {"implemented": s["implemented"], "note": s.get("note", "")}
    meta = _bundle_meta()
    sample_meta = _sample_dir().parent / "SAMPLE.json"
    if _bundle_dir() is not None:
        processed_run = meta.get("processed_run")
        scope = ("held-out claims served with predictions withheld (ADR-0025)" if _serves_heldout()
                 else "development, purged and live claims only (held-out claims are not served)")
        model = (f"value and 80% interval from the M3-04 predictor {meta['predictions']['model_version']}, fulfilment "
                 "probability from the development base rate" if meta.get("predictions")
                 else "model_version is baseline until the M3-04 predictor is deployed")
        note = (f"M3-05: contract v1 (docs/api/openapi.yaml); verdicts from the label store {meta.get('label_run_id')} (ADR-0023), "
                f"{scope}; {model}")
    else:
        processed_run = json.loads(sample_meta.read_text()).get("source_run_id") if sample_meta.is_file() else None
        note = ("M3-05: contract v1 (docs/api/openapi.yaml); verdicts from the resolver (M2-06), baselines from M2-09; "
                "model_version is baseline until the M3-04 predictor is deployed")
    return {
        "api_version": API_VERSION,
        "contract_version": CONTRACT_VERSION,
        "code_commit": os.environ.get("GIT_COMMIT", "unknown"),
        **_versions(),
        "processed_run": processed_run,
        "resolved_file": (_bundle_dir() / "claims.parquet").is_file() if _bundle_dir() is not None else _resolved_path().is_file(),
        "predictions_file": bool(_model_predictions()) if _bundle_dir() is not None else _predictions_path().is_file(),
        "stages": stages,
        "note": note,
    }


@_route("GET", "/companies")
def companies() -> dict:
    by_cik = _index(_resolved() or [])["by_cik"]
    counts = {cik: len(rows) for cik, rows in by_cik.items()}
    items = [{
        "cik": c["cik"], "ticker": c["ticker_2015"], "name": c["name_universe"] or c["name_sec_now"], "fye_month": c["fye_month"],
        "n_filings": sum(int(c[k] or 0) for k in ("n_10k", "n_10q", "n_8k")), "n_claims": counts.get(c["cik"], 0),
    } for c in _companies()]
    return {**_versions(), "n": len(items), "items": items, "notice": _notice()}


def _company_or_404(cik: str) -> list[dict[str, Any]]:
    cos = _companies()
    if cik not in {c["cik"] for c in cos}:
        raise NotFound(f"company {cik} is not in the served data")
    return cos


@_route("GET", "/companies/{cik}/claims")
def company_claims(cik: str, metric: MetricFamily | None = Query(None), horizon: Horizon | None = Query(None),
                   scored: bool | None = Query(None), limit: int = Query(100, ge=1, le=500),
                   offset: int = Query(0, ge=0)) -> dict:
    cos = _company_or_404(cik)
    resolved = _resolved()
    note = None
    if resolved is None:
        resolved, note = [], "no resolved claims yet: the resolver output (M2-06) does not exist"
    rows = [r for r in _index(resolved)["by_cik"].get(cik, []) if (metric is None or r["metric_family"] == metric)
            and (horizon is None or _horizon(r["target_period"]) == horizon)]
    counts = {"propositions": len(rows), "scored": sum(_is_scored(r) for r in rows), "by_status": {}}
    for r in rows:
        counts["by_status"][_status(r)] = counts["by_status"].get(_status(r), 0) + 1
    if scored is not None:
        rows = [r for r in rows if _is_scored(r) == scored]
    total, page = len(rows), rows[offset:offset + limit]
    tickers = {c["cik"]: c["ticker_2015"] for c in cos}
    filings, predictions = _filings_by_accession(), _predictions()
    items = [_claim_item(r, tickers, filings, predictions) for r in page]
    if not items and note is None:
        note = "no claims for this company and filter" if total == 0 else "offset is past the last claim"
    return {**_versions(), "cik": cik, "filters": {"metric": metric, "horizon": horizon, "scored": scored},
            "counts": counts, "total": total, "limit": limit, "offset": offset, "n": len(items), "items": items,
            "note": note, "notice": _notice()}


SOURCE_ORDER = ("xbrl", "company_release", "sec_filing_text", "web")   # ADR-0032's order


def _source_rate(source: str, c: dict[str, int]) -> dict[str, Any]:
    n = c["fulfilled"] + c["not_fulfilled"] + c["withdrawn"]
    return {"verdict_source": source, "n_scored": n, "n_fulfilled": c["fulfilled"], "n_not_fulfilled": c["not_fulfilled"],
            "n_withdrawn": c["withdrawn"], "fulfilled_rate": round(c["fulfilled"] / n, 4) if n else None,
            "interval": _wilson(c["fulfilled"], n)}


LEDGER_PEER_GROUP = ("all other companies served, same metric family x horizon, unweighted: no industry peers and no "
                     "inclusion-probability weights in MS3 (M3-05 assumption 3; owner's decision 2026-11-07)")
LEDGER_HELDOUT_NOTE = ("The counts include the held-out test claims (issued from 2025-01-01, outcome known; ADR-0025): they are "
                       "shown, but not for building or tuning a model.")
LEDGER_NOTE = ("Not a company score: one row per metric family x horizon. Counts are propositions: guidance repeated in later filings "
               "is counted once per mention until claim lineage exists (M3-01.2). The rate is fulfilled / scored (fulfilled, not "
               "fulfilled, withdrawn); indeterminate and unscorable claims count in n_claims only.")


@_route("GET", "/companies/{cik}/ledger")
def company_ledger(cik: str) -> dict:
    cos = _company_or_404(cik)
    resolved = _resolved()
    note = LEDGER_NOTE if resolved is not None else "no resolved claims yet: the resolver output (M2-06) does not exist"
    if resolved is not None and _serves_heldout():
        note += " " + LEDGER_HELDOUT_NOTE
    idx = _index(resolved or [])
    own: dict[tuple, dict[str, int]] = {}
    for r in idx["by_cik"].get(cik, []):
        key, st = (r["metric_family"], _horizon(r["target_period"])), _status(r)
        g = own.setdefault(key, {"n_claims": 0, "fulfilled": 0, "not_fulfilled": 0, "withdrawn": 0, "by_source": {}})
        g["n_claims"] += 1
        if st in SCORED_STATUSES:
            g[st] += 1
            src = g["by_source"].setdefault(_verdict_source(r), {"fulfilled": 0, "not_fulfilled": 0, "withdrawn": 0})
            src[st] += 1
    peers: dict[tuple, dict[str, Any]] = {}
    for key, by_company in idx["scored"].items():
        others = [(c, n) for c, n in by_company.items() if c != cik]
        peers[key] = {"ciks": {c for c, _ in others}, "n_scored": sum(n[0] for _, n in others),
                      "n_fulfilled": sum(n[1] for _, n in others)}
    rows = []
    for key in sorted(own, key=lambda k: (k[0] is None, k[0] or "", HORIZON_ORDER.get(k[1], 9))):
        g, p = own[key], peers.get(key, {"ciks": set(), "n_scored": 0, "n_fulfilled": 0})
        n_scored = g["fulfilled"] + g["not_fulfilled"] + g["withdrawn"]
        rows.append({
            "metric_family": key[0], "horizon": key[1], "n_claims": g["n_claims"], "n_scored": n_scored,
            "n_fulfilled": g["fulfilled"], "n_not_fulfilled": g["not_fulfilled"], "n_withdrawn": g["withdrawn"],
            "fulfilled_rate": round(g["fulfilled"] / n_scored, 4) if n_scored else None, "interval": _wilson(g["fulfilled"], n_scored),
            "peer": {"n_companies": len(p["ciks"]), "n_scored": p["n_scored"], "n_fulfilled": p["n_fulfilled"],
                     "fulfilled_rate": round(p["n_fulfilled"] / p["n_scored"], 4) if p["n_scored"] else None,
                     "interval": _wilson(p["n_fulfilled"], p["n_scored"])},
            "by_source": [_source_rate(src, c) for src, c in sorted(g["by_source"].items(), key=lambda x: SOURCE_ORDER.index(x[0]))],
        })
    ticker = next((c["ticker_2015"] for c in cos if c["cik"] == cik), None)
    return {**_versions(), "cik": cik, "ticker": ticker, "peer_group": LEDGER_PEER_GROUP, "n_rows": len(rows), "rows": rows,
            "note": note, "notice": _notice()}


# ---- contract 1.4.0 endpoints (M4-05, ADR-0048) ----------------------------------------------------------------------------

VerdictStatusParam = Literal["fulfilled", "not_fulfilled", "withdrawn", "indeterminate", "not_scored", "not_resolved"]
VerdictSourceParam = Literal["xbrl", "company_release", "sec_filing_text", "web"]
SEARCH_NOTE_EMPTY = "no claims match these filters"
_json_cache: dict[str, Any] = {}


def _bundle_json(name: str) -> dict[str, Any] | None:
    """A JSON table of the bundle (ladder.json, calibration.json; bundle.py), cached per modification time; None without it."""
    bundle = _bundle_dir()
    path = bundle / name if bundle else None
    if path is None or not path.is_file():
        return None
    key = (str(path), path.stat().st_mtime)
    if _json_cache.get(name, (None,))[0] != key:
        _json_cache[name] = (key, json.loads(path.read_text()))
    return _json_cache[name][1]


def _company_names() -> dict[str, str]:
    return {c["cik"]: " ".join(x for x in (c["ticker_2015"], c["name_universe"], c["name_sec_now"]) if x).lower() for c in _companies()}


@_route("GET", "/claims")
def search_claims(q: str | None = Query(None, min_length=2, max_length=100), cik: str | None = Query(None),
                  metric: MetricFamily | None = Query(None), horizon: Horizon | None = Query(None),
                  state: Literal["open", "resolved", "any"] = Query("any"), status: list[VerdictStatusParam] | None = Query(None),
                  source: VerdictSourceParam | None = Query(None), issued_from: dt.date | None = Query(None),
                  issued_to: dt.date | None = Query(None), sort: Literal["t0_desc", "t0_asc"] = Query("t0_desc"),
                  limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)) -> dict:
    """Search across companies (screen 3): filters on the served claims, newest first by default. `q` matches the ticker, the company
    name or the claim's metric text, never the filing text."""
    resolved = _resolved()
    note = None if resolved is not None else "no resolved claims yet: the resolver output (M2-06) does not exist"
    rows = (_index(resolved)["by_cik"].get(cik, []) if cik else resolved) if resolved is not None else []
    names = _company_names() if q else {}
    needle = q.lower() if q else None
    lo, hi = (issued_from.isoformat() if issued_from else None), (issued_to.isoformat() if issued_to else None)
    wanted = set(status) if status else None
    out = []
    for r in rows:
        st = _status(r)
        if ((metric is not None and r["metric_family"] != metric) or (horizon is not None and _horizon(r["target_period"]) != horizon)
                or (state == "open" and not (st != "not_scored" and _is_open(r)))
                or (state == "resolved" and st != "not_scored" and _is_open(r))
                or (wanted is not None and st not in wanted) or (source is not None and _verdict_source(r) != source)):
            continue
        t0 = _day(r["t0_date"]) or ""
        if (lo and t0 < lo) or (hi and t0 > hi):
            continue
        if needle and needle not in names.get(r["cik"], "") and needle not in (r["metric_text"] or "").lower():
            continue
        out.append(r)
    out.sort(key=lambda r: (_day(r["t0_date"]) or "", r["proposition_id"]), reverse=sort == "t0_desc")
    total, page = len(out), out[offset:offset + limit]
    tickers = {c["cik"]: c["ticker_2015"] for c in _companies()}
    filings, predictions = _filings_by_accession(), _predictions()
    items = [_claim_item(r, tickers, filings, predictions) for r in page]
    if not items and note is None:
        note = SEARCH_NOTE_EMPTY if total == 0 else "offset is past the last claim"
    filters = {"q": q, "cik": cik, "metric": metric, "horizon": horizon, "state": state, "status": status, "source": source,
               "issued_from": lo, "issued_to": hi, "sort": sort}
    return {**_versions(), "filters": filters, "total": total, "limit": limit, "offset": offset, "n": len(items), "items": items,
            "note": note, "notice": _notice()}


PEERS_NOTE = ("The ledger's peer rate pools every other served company with claims of the same metric family and horizon, unweighted "
              "(ADR-0021 decision 4). Industry (ff12) is listed for context; it does not change the peer group.")


@_route("GET", "/companies/{cik}/peers")
def company_peers(cik: str) -> dict:
    _company_or_404(cik)
    path = _table_path("dim_company.parquet", "companies.parquet")
    rows = _rows(path, ["cik", "ticker_2015", "name_universe", "name_sec_now", "ff12"]) or []
    with_claims = set(_index(_resolved() or [])["by_cik"])
    peers = [{"cik": c["cik"], "ticker": c["ticker_2015"], "name": c["name_universe"] or c["name_sec_now"],
              "ff12": c["ff12"] or None}
             for c in rows if c["cik"] != cik and c["cik"] in with_claims]
    return {**_versions(), "cik": cik, "peer_group": LEDGER_PEER_GROUP, "rule": "all_other_served", "n_companies": len(peers),
            "companies": peers, "note": PEERS_NOTE, "notice": _notice()}


def _unavailable(reason: str, producer: str) -> dict[str, Any]:
    return {"status": "unavailable", "reason": reason, "producer": producer, "computed_at": None}


NO_BUNDLE = "no serving bundle in this deployment (sample mode): the tables are built by src/api/bundle.py"


@_route("GET", "/calibration")
def calibration(metric: MetricFamily | None = Query(None),
                which: Literal["development", "heldout"] = Query("development", alias="set")) -> dict:
    """How accurate the served predictions and their uncertainty are (screen 4), reshaped at bundle time from the committed M4-01
    (development) and M4-02 (held-out) metrics; nothing is computed here."""
    family = metric or "revenue"
    data = _bundle_json("calibration.json")
    cell = ((data or {}).get("families") or {}).get(family, {}).get(which)
    producer = "M4-01: frozen candidates' development metrics" if which == "development" else "M4-02: held-out run records"
    if cell is None:
        reason = NO_BUNDLE if data is None else (f"no calibration table for {family}: M4-01 and M4-02 evaluated the revenue "
                                                 "predictors only")
        empty = {"table": _unavailable(reason, producer), "rows": []}
        cell = {"numeric": empty, "probability": empty, "note": reason}
    return {**_versions(), "metric_family": family, "set": which, "numeric": cell["numeric"], "probability": cell["probability"],
            "note": cell["note"], "notice": _notice()}


LADDER_NOTE = ("Development claims only (issued before 2025-01-01, outcome known before then). Claims that can be checked are not a "
               "random sample: managers are specific when confident, so the checked claims overstate how often claims in general "
               "come true; the corrected estimates are M4-03's.")


@_route("GET", "/ladder")
def ladder(metric: MetricFamily | None = Query(None)) -> dict:
    """What can and cannot be checked (screen 5): fulfilment by resolvability tier on ADR-0027's directional predicate, the share of
    claims nothing can falsify, the naive rate next to M4-03's corrected rates (unavailable until M4-03 runs), and rates by source."""
    family = metric or "revenue"
    data = _bundle_json("ladder.json")
    fam = ((data or {}).get("families") or {}).get(family)
    predicate = (data or {}).get("predicate") or "direction_v1"
    if fam is None:
        reason = NO_BUNDLE if data is None else f"no development claims of {family} in this bundle"
        status = _unavailable(reason, "M4-05: development rows of the label store")
        fam = {"tiers": {"table": status, "rows": []},
               "not_falsifiable": {"table": status, "share": _rate(0, 0), "definition": "Tier 0: nothing checkable."},
               "selection": [], "by_source": []}
    return {**_versions(), "metric_family": family, "predicate": predicate, "set": "development", "tiers": fam["tiers"],
            "not_falsifiable": fam["not_falsifiable"], "selection": fam["selection"], "by_source": fam["by_source"],
            "note": LADDER_NOTE, "notice": _notice()}


@_route("GET", "/claims/{claim_id}")
def claim(claim_id: str) -> dict:
    resolved = _resolved()
    if resolved is None:
        raise NotFound("no resolved claims yet: the resolver output (M2-06) does not exist")
    r = _index(resolved)["by_pid"].get(claim_id)
    if r is None:
        raise NotFound(f"claim {claim_id} not found")
    tickers = {c["cik"]: c["ticker_2015"] for c in _companies()}
    return {**_versions(), "item": _claim_item(r, tickers, _filings_by_accession(), _predictions()), "notice": _notice()}


@_route("GET", "/claims/{claim_id}/explanation")
def claim_explanation(claim_id: str) -> dict:
    """The explanation of the probability shown for one claim (ADR-0048 decision 4): M4-10's cached LLM explanation when it was written
    for the probability shown now (M4-05.9), else the labelled template, or `unavailable` with the reason; never an LLM call at
    request time."""
    resolved = _resolved()
    if resolved is None:
        raise NotFound("no resolved claims yet: the resolver output (M2-06) does not exist")
    r = _index(resolved)["by_pid"].get(claim_id)
    if r is None:
        raise NotFound(f"claim {claim_id} not found")
    cached = _cached_explanation(r, _shown_probability(r, resolved)[0])
    if cached is not None:
        explanation, reason = cached, None
    else:
        tickers = {c["cik"]: c["ticker_2015"] for c in _companies()}
        explanation, reason = _template_explanation(r, resolved, tickers)
    return {**_versions(), "claim_id": claim_id, "status": "available" if explanation else "unavailable", "reason": reason,
            "explanation": explanation, "notice": _notice()}


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str = Field(min_length=1, max_length=200)


class PredictGuidance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["=", ">=", "<=", "between"]
    value: float | None = None
    low: float | None = None
    high: float | None = None
    unit: Literal["usd", "pct"] | None = None


class PredictClaimInput(BaseModel):
    """Contract 1.4.0: a claim the user types on the Live claim screen (M4-06.4; ADR-0048 decision 5)."""
    model_config = ConfigDict(extra="forbid")
    cik: str = Field(pattern=r"^[0-9]{10}$")
    metric_family: Literal["revenue", "gross_margin", "capex"]
    target_period: str = Field(pattern=r"^FY[0-9]{4}(Q[1-4])?$")
    comparison: Literal["level", "yoy_pct"]
    guidance: PredictGuidance


MIN_SUPPORT = 20   # fewer development claims than this behind a base rate -> insufficient_support
BASE_RATE_METHOD = ("baseline: development base rate of the metric family (claims issued before 2025-01-01 whose outcome was "
                    "reported before 2025-01-01 and before this claim's t0); not the trained predictor (M3-04), whose estimate of "
                    "the value is in `outcome`")
INPUT_METHOD = ("baseline: development base rate of the metric family (claims issued before 2025-01-01 whose outcome was reported "
                "before 2025-01-01); a typed claim has no filing, so no t0 features and no trained predictor (ADR-0048 decision 5)")
TYPED_REASON = ("not computed for a typed claim: the read-only API holds no t0 features for it (ADR-0048 decision 5); the "
                "probability is the family's development base rate")
NO_EXPLANATION = {"status": "unavailable", "kind": None, "href": None}


def _typed_blocks() -> dict[str, Any]:
    empty = {"status": "not_available", "display": None, "p_fulfilled": None, "horizon": None, "as_of": None, "expected_release": None,
             "model": None, "model_version": None, "previous": None, "changes": [], "history": [], "label_run_id": None,
             "reason": TYPED_REASON}
    return {"dynamic": {**empty, "published": [], "events": []}, "analyst_probability": dict(empty), "combined_probability": dict(empty)}


def _predict_input(body: PredictClaimInput, resolved: list[dict[str, Any]]) -> dict:
    _company_or_404(body.cik)
    normalized = body.model_dump(exclude_none=True)
    claim_id = "input:" + hashlib.sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()[:12]
    g = body.guidance
    out = {**_versions(), "claim_id": claim_id, "status": "insufficient_support",
           "target": {"metric_family": body.metric_family, "target_period": body.target_period,
                      "horizon": _horizon(body.target_period), "t0_date": None},
           "threshold": {"op": g.op, "value": g.value, "low": g.low, "high": g.high, "unit": g.unit}, "prediction": None,
           **_typed_blocks(), "reason": None, "notice": _notice(), "input": normalized, "explanation": NO_EXPLANATION}
    k, n = _base_rate(resolved, body.metric_family, HELD_OUT_FROM)
    if n < MIN_SUPPORT:
        out["reason"] = f"{n} development claims of this metric family have a reported outcome; at least {MIN_SUPPORT} are needed"
        return out
    outcome = {"status": "not_available", "model_version": None, "kind": "number", "value": None, "low": None, "high": None,
               "level": None, "unit": None, "fit": None, "note": None, "as_of": None, "first_issue_id": None, "reason": TYPED_REASON}
    out.update(status="available", prediction={"kind": "probability", "p_fulfilled": round(k / n, 4), "interval": _wilson(k, n),
                                               "n": n, "method": INPUT_METHOD, "as_of": HELD_OUT_FROM, "outcome": outcome})
    return out


@_route("POST", "/predict")
def predict(body: PredictRequest | PredictClaimInput) -> dict:
    """The probability that the claim's guidance is met, from outcomes reported before its t0 (ADR-0021 decision 5): the development
    base rate of the metric family, labelled as a baseline. With the M3-04 predictions in the bundle, `outcome` adds the predictor's
    estimate of the realized value and its interval (decision 7). Since 1.4.0 the body may be a typed claim instead of a claim id."""
    resolved = _resolved()
    if resolved is None:
        raise NotFound("no resolved claims yet: the resolver output (M2-06) does not exist")
    if isinstance(body, PredictClaimInput):
        return _predict_input(body, resolved)
    r = _index(resolved)["by_pid"].get(body.claim_id)
    if r is None:
        raise NotFound(f"claim {body.claim_id} not found")
    t0 = _day(r["t0_date"])
    out = {**_versions(), "claim_id": body.claim_id, "status": "insufficient_support",
           "target": {"metric_family": r["metric_family"], "target_period": r["target_period"],
                      "horizon": _horizon(r["target_period"]), "t0_date": t0},
           "threshold": _guidance(r), "prediction": None, "dynamic": _dynamic_block(r),
           "analyst_probability": _dynamic_block(r, "analyst_probability"),
           "combined_probability": _dynamic_block(r, "combined_probability"), "reason": None, "notice": _notice(),
           "input": None, "explanation": _explanation_ref(r)}
    if t0 is not None and t0 >= HELD_OUT_FROM and _is_scored(r):
        out.update(status="withheld", reason=("held-out test claim (issued from 2025-01-01) with a verdict: its prediction is scored "
                                              "once in the final evaluation (M4-02) and not served before"))
        return out
    if t0 is None:
        out["reason"] = "the claim has no t0, so no point-in-time prediction can be made"
        return out
    if r["unscorable_reason"]:
        out["reason"] = f"the claim is not scorable ({r['unscorable_reason']}), so there is no outcome to predict"
        return out
    k, n = _base_rate(resolved, r["metric_family"], min(t0, HELD_OUT_FROM))
    if n < MIN_SUPPORT:
        out["reason"] = (f"{n} development claims of this metric family had their outcome reported before t0; "
                         f"at least {MIN_SUPPORT} are needed")
        return out
    out.update(status="available", prediction={"kind": "probability", "p_fulfilled": round(k / n, 4), "interval": _wilson(k, n),
                                               "n": n, "method": BASE_RATE_METHOD, "as_of": t0, "outcome": _model_block(r)})
    return out


def _openapi() -> dict:
    """The hand-written contract (docs/api/openapi.yaml) at /openapi.json and /docs; FastAPI's generated schema if the file is absent."""
    if app.openapi_schema is None:
        path = Path(os.environ.get("OPENAPI_PATH", str(REPO_ROOT / "docs" / "api" / "openapi.yaml")))
        app.openapi_schema = (yaml.safe_load(path.read_text()) if path.is_file()
                              else get_openapi(title=app.title, version=app.version, routes=app.routes))
    return app.openapi_schema


app.openapi = _openapi

_origins = [o.strip() for o in os.environ.get("CORS_ALLOW_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "X-Request-ID"], expose_headers=["X-Request-ID"])
