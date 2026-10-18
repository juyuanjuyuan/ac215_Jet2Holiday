"""Claim Ledger read-only API (M2-07.2): companies and claims over the sample data.

Reads, never writes:
- SAMPLE_DIR: the sample `processed` tables (dim_company, filings, sentences), default data/sample/processed;
- RESOLVED_PATH: the resolver output resolved_v0.parquet (M2-06), default out/resolve/resolved_v0.parquet;
- EXTRACTIONS_PATH: the extraction records (schema v0 JSONL, ext_doc_v1) the resolver ran on, default data/sample/extractions/ext_doc_v1.records.jsonl;
  the resolver output has the verdicts and numbers, the records have the claim fields and the source sentence, joined by proposition_id;
- PREDICTIONS_PATH: the M2-09 numeric baselines on development claims (baselines_dev.parquet), default out/predict/baselines_dev.parquet;
  one row per evaluation claim at its first issue (t0 2018-2024), keyed by proposition_id; held-out rows (t0 from 2025) are never in it.
A missing resolver or predictions file is not an error: claims are then empty, or shown without a prediction, and the response says why.
A missing extraction file only leaves the claim fields and the source sentence empty. A claim without a baseline row is shown without a prediction and the reason.

Other config: GIT_COMMIT (set at build), DATA_VERSION_API (the container's start-up line from data_versions.yaml, passed by compose),
STAGE_STATUS_DIR (where the batch stages wrote their stage_status.json). Every response carries data_version.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Literal

import pyarrow.parquet as pq
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI(title="Claim Ledger API", version="0.2.0")
log = logging.getLogger("claimledger.api")
if not log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)

NOTICE = "Sample data. Not investment advice. A miss is not an accusation of bad faith."
SCORED_VERDICTS = {"fulfilled", "not_fulfilled", "withdrawn", "indeterminate"}
MetricFamily = Literal["revenue", "gross_margin", "capex", "other", "none"]
Horizon = Literal["quarter", "half", "year"]


class NotFound(Exception):
    def __init__(self, message: str):
        self.message = message


# ---- configuration --------------------------------------------------------------------------------------------------

def _data_version() -> str:
    return os.environ.get("DATA_VERSION_API", "unknown")


def _sample_dir() -> Path:
    return Path(os.environ.get("SAMPLE_DIR", "data/sample/processed"))


def _resolved_path() -> Path:
    return Path(os.environ.get("RESOLVED_PATH", "out/resolve/resolved_v0.parquet"))


def _extractions_path() -> Path:
    return Path(os.environ.get("EXTRACTIONS_PATH", "data/sample/extractions/ext_doc_v1.records.jsonl"))


def _predictions_path() -> Path:
    return Path(os.environ.get("PREDICTIONS_PATH", "out/predict/baselines_dev.parquet"))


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


def _companies() -> list[dict[str, Any]]:
    return _rows(_sample_dir() / "dim_company.parquet", ["cik", "ticker_2015", "name_universe", "name_sec_now", "fye_month", "n_10k", "n_10q", "n_8k"]) or []


def _filings_by_accession() -> dict[str, dict[str, Any]]:
    rows = _rows(_sample_dir() / "filings.parquet", ["accession", "cik", "form", "filing_date", "t0_date"]) or []
    return {r["accession"]: r for r in rows}


_sent_index: dict[str, Any] = {"key": None, "text": {}}


def _sentence_text(sent_id: str | None) -> str | None:
    """Source sentence text by sent_id from the sample sentences table (index rebuilt when the file changes)."""
    path = _sample_dir() / "sentences.parquet"
    if not sent_id or not path.is_file():
        return None
    key = (str(path), path.stat().st_mtime)
    if _sent_index["key"] != key:
        t = pq.read_table(path, columns=["sent_id", "text"])
        _sent_index.update(key=key, text=dict(zip(t.column("sent_id").to_pylist(), t.column("text").to_pylist())))
    return _sent_index["text"].get(sent_id)


# Columns read from the real resolver output (src/resolve/README.md) and from the M2-09 baselines file (src/predict/README.md).
RESOLVER_COLUMNS = [
    "proposition_id", "cik", "accession", "t0_date", "comparison_type", "unit", "op", "conditionality", "verdict", "reason",
    "quantity", "guided_low", "guided_high", "realized", "base_revenue", "fact_accession", "resolved_at", "rule_version",
]
PREDICTION_COLUMNS = ["proposition_id", "b1_p", "b1_label", "b2_p", "b2_label", "b2_n_train", "b3_pred", "b3_label",
                      "b4_pred", "b4_label", "b4_n_history", "b4_fallback"]
BASELINE_VERDICTS = {"fulfilled", "not_fulfilled"}   # M2-09 builds baselines on these scored verdicts only
BASELINE_FIRST_EVAL_YEAR = 2018   # M2-09 default: earlier claims have no history, so no baseline row
HELD_OUT_FROM = "2025-01-01"      # the held-out test; M2-09 never loads these rows
# unit of the realized number by the resolver's `quantity`
REALIZED_UNIT = {"level": "usd", "yoy_usd": "usd", "yoy_pct": "pct", "qoq_pct": "pct"}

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
    """One flat row per proposition: the resolver's verdict and numbers joined with the claim fields and the source text of its record."""
    res = _rows(_resolved_path(), RESOLVER_COLUMNS)
    if res is None:
        return None
    recs = _records()
    out = []
    for r in res:
        rec = recs.get(r["proposition_id"]) or {}
        src, metric, target = rec.get("source") or {}, rec.get("metric") or {}, rec.get("target_period") or {}
        comp, mag = rec.get("comparison") or {}, rec.get("magnitude") or {}
        out.append({
            "proposition_id": r["proposition_id"], "cik": r["cik"], "accession": r["accession"] or src.get("accession"),
            "sent_id": src.get("sent_id"), "t0_date": r["t0_date"] or src.get("t0_date"), "raw_span": rec.get("raw_span"),
            "metric_family": metric.get("family"), "metric_text": metric.get("concept"), "basis": metric.get("basis"),
            "target_period": target.get("label"), "target_period_kind": target.get("kind"),
            "comparison": comp.get("type") or r["comparison_type"], "base_period": comp.get("base_period"),
            "op": mag.get("op") or r["op"], "value": mag.get("value"), "low": mag.get("low"), "high": mag.get("high"),
            "unit": mag.get("unit") or r["unit"], "conditionality": rec.get("conditionality") or r["conditionality"],
            "unscorable_reason": rec.get("unscorable_reason"),
            "verdict": r["verdict"], "verdict_reason": r["reason"],
            "realized_value": r["realized"], "base_value": r["base_revenue"], "actual_unit": REALIZED_UNIT.get(r["quantity"]),
            "fact_accession": r["fact_accession"], "fact_filed_date": r["resolved_at"], "resolver_version": r["rule_version"],
        })
    return out


def _predictions() -> dict[str, dict[str, Any]] | None:
    rows = _rows(_predictions_path(), PREDICTION_COLUMNS)
    return None if rows is None else {r["proposition_id"]: r for r in rows}


# ---- response shapes ------------------------------------------------------------------------------------------------

def _iso(v: Any) -> Any:
    return v.isoformat() if hasattr(v, "isoformat") else v


def _filing_url(cik: str | None, accession: str | None) -> str | None:
    if not cik or not accession:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"


def _horizon(target_period: str | None) -> str | None:
    if not target_period:
        return None
    m = re.fullmatch(r"FY\d{4}(?:(Q)[1-4]|(H)[12])?", target_period)
    if not m:
        return None
    return "quarter" if m.group(1) else "half" if m.group(2) else "year"


def _prediction_block(r: dict[str, Any], predictions: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    """The M2-09 baseline estimates for a claim, kept apart from the actual; or why there are none."""
    unit = r["actual_unit"] or r["unit"]
    p = (predictions or {}).get(r["proposition_id"])
    if p is None:
        t0 = str(_iso(r["t0_date"]) or "")
        if predictions is None:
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
        return {"status": "not_available", "source": "m2_09_numeric_baselines", "unit": None, "baselines": [], "reason": reason}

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
    return {"status": "available", "source": "m2_09_numeric_baselines", "unit": unit, "baselines": baselines, "reason": None}


def _status(r: dict[str, Any]) -> str:
    """The claim's status as shown in the item: not_scored (extractor marked it unscorable), a resolver verdict, or not_resolved."""
    if r["unscorable_reason"]:
        return "not_scored"
    return r["verdict"] if r["verdict"] in SCORED_VERDICTS else "not_resolved"


def _is_scored(r: dict[str, Any]) -> bool:
    """Counted as scored: a verdict that says whether the guidance was met (not indeterminate, not unscorable)."""
    return _status(r) in {"fulfilled", "not_fulfilled", "withdrawn"}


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
            "guidance": {"op": r["op"], "value": r["value"], "low": r["low"], "high": r["high"], "unit": r["unit"]},
            "conditionality": r["conditionality"],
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
        "resolver_version": r["resolver_version"],
    }


# ---- errors, headers and request logs -------------------------------------------------------------------------------

def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"status": status, "code": code, "message": message},
                                                     "data_version": _data_version()})


@app.exception_handler(NotFound)
async def _not_found(_: Request, exc: NotFound) -> JSONResponse:
    return _error(404, "not_found", exc.message)


@app.exception_handler(StarletteHTTPException)
async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error(exc.status_code, "not_found" if exc.status_code == 404 else "http_error", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = ", ".join(".".join(str(x) for x in e["loc"][1:]) or "request" for e in exc.errors())
    return _error(422, "invalid_parameter", f"invalid value for: {fields}")


@app.middleware("http")
async def _headers_and_log(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    # one structured line per request; never the filing text or query values
    log.info(json.dumps({"event": "request", "method": request.method, "path": request.url.path,
                         "status": response.status_code, "ms": round((time.perf_counter() - start) * 1000, 1)}))
    return response


# ---- endpoints ------------------------------------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "data_version": _data_version()}


@app.get("/version")
def version() -> dict:
    status_dir = Path(os.environ.get("STAGE_STATUS_DIR", "out"))
    stages = {}
    for p in sorted(status_dir.glob("*/stage_status.json")):
        s = json.loads(p.read_text())
        stages[s["stage"]] = {"implemented": s["implemented"], "note": s.get("note", "")}
    sample_meta = _sample_dir().parent / "SAMPLE.json"
    processed_run = json.loads(sample_meta.read_text()).get("source_run_id") if sample_meta.is_file() else None
    return {
        "code_commit": os.environ.get("GIT_COMMIT", "unknown"),
        "data_version": _data_version(),
        "processed_run": processed_run,
        "resolved_file": _resolved_path().is_file(),
        "predictions_file": _predictions_path().is_file(),
        "stages": stages,
        "note": "M2-07: read-only claim endpoints over the sample data; verdicts come from M2-06, predictions from M2-09",
    }


@app.get("/companies")
def companies() -> dict:
    resolved = _resolved() or []
    counts: dict[str, int] = {}
    for r in resolved:
        counts[r["cik"]] = counts.get(r["cik"], 0) + 1
    items = [{
        "cik": c["cik"], "ticker": c["ticker_2015"], "name": c["name_universe"] or c["name_sec_now"], "fye_month": c["fye_month"],
        "n_filings": sum(int(c[k] or 0) for k in ("n_10k", "n_10q", "n_8k")), "n_claims": counts.get(c["cik"], 0),
    } for c in _companies()]
    return {"data_version": _data_version(), "n": len(items), "items": items, "notice": NOTICE}


@app.get("/companies/{cik}/claims")
def company_claims(cik: str, metric: MetricFamily | None = Query(None), horizon: Horizon | None = Query(None),
                   scored: bool | None = Query(None)) -> dict:
    cos = _companies()
    if cik not in {c["cik"] for c in cos}:
        raise NotFound(f"company {cik} is not in the sample")
    resolved = _resolved()
    note = None
    if resolved is None:
        resolved, note = [], "no resolved claims yet: the resolver output (M2-06) does not exist"
    rows = [r for r in resolved if r["cik"] == cik and (metric is None or r["metric_family"] == metric)
            and (horizon is None or _horizon(r["target_period"]) == horizon)]
    counts = {"propositions": len(rows), "scored": sum(_is_scored(r) for r in rows), "by_status": {}}
    for r in rows:
        counts["by_status"][_status(r)] = counts["by_status"].get(_status(r), 0) + 1
    if scored is not None:
        rows = [r for r in rows if _is_scored(r) == scored]
    tickers = {c["cik"]: c["ticker_2015"] for c in cos}
    filings, predictions = _filings_by_accession(), _predictions()
    items = [_claim_item(r, tickers, filings, predictions) for r in rows]
    if not items and note is None:
        note = "no claims for this company and filter"
    return {"data_version": _data_version(), "cik": cik, "filters": {"metric": metric, "horizon": horizon, "scored": scored},
            "counts": counts, "n": len(items), "items": items, "note": note, "notice": NOTICE}


@app.get("/claims/{claim_id}")
def claim(claim_id: str) -> dict:
    resolved = _resolved()
    if resolved is None:
        raise NotFound("no resolved claims yet: the resolver output (M2-06) does not exist")
    r = next((x for x in resolved if x["proposition_id"] == claim_id), None)
    if r is None:
        raise NotFound(f"claim {claim_id} not found")
    tickers = {c["cik"]: c["ticker_2015"] for c in _companies()}
    return {"data_version": _data_version(), "item": _claim_item(r, tickers, _filings_by_accession(), _predictions()), "notice": NOTICE}
