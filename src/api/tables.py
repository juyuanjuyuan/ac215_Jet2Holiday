"""Precomputed tables of contract 1.4.0 (M4-05.4, ADR-0048 decision 3): the calibration screen's tables and the resolvability ladder.

Both are built once, by the serving-bundle builder (`bundle.py`), never at request time.

- **Calibration** reshapes metrics that M4-01 (development) and M4-02 (the one held-out evaluation) already computed and committed;
  it computes no metric and reads no held-out row. Inputs, all in the repository:
  - development: `docs/evidence/ms4/freeze_20261123/A0/metrics.json` (the frozen A0, rolling folds 2019-2024) and
    `docs/evidence/ms4/predictor/m401r2_20261123/groupb_metrics.json` (B0, B2, B2p at t0 and 90, 30, 7 days before the release);
  - held-out: `docs/evidence/ms4/heldout/a0/run.json` and `b2/run.json` (M4-02's run records, byte-identical to its ledger).
- **Ladder** counts the development rows of the label store by resolvability tier on the directional predicate of ADR-0027
  (`direction_v1`, `src/resolve/tiers.py`); held-out and live rows are never counted (AGENTS.md section 5). The selection rows
  (naive, ladder extrapolation, IPW, worst-case and monotone bounds) are M4-03's committed estimates when
  `docs/evidence/ms4/m4-03_selection/summary.csv` and `diagnostics.json` exist and have a row for the family (`selection_rows`); else
  the naive row is counted here and the four corrected rows are `unavailable`.

No FastAPI import here, so the builder does not need the web stack.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
# the committed metric files of the served models (A0 m401_A0_frozen_20261123_r1; B2 / B2p m401_*_frozen_20261123_r1)
CALIBRATION_INPUTS = {
    "development_a0": REPO / "docs/evidence/ms4/freeze_20261123/A0/metrics.json",
    "development_b2": REPO / "docs/evidence/ms4/predictor/m401r2_20261123/groupb_metrics.json",
    "heldout_a0": REPO / "docs/evidence/ms4/heldout/a0/run.json",
    "heldout_b2": REPO / "docs/evidence/ms4/heldout/b2/run.json",
}
CALIBRATED_FAMILIES = ("revenue",)          # M4-01 and M4-02 evaluate the revenue predictors only
POINTS = ("t0", "90", "30", "7")
NUMERIC_MODELS = (("A0", "A0 quantile model (served value and 80% interval)"), ("B3", "B3 guidance midpoint"),
                  ("B4", "B4 prior surprise"))
LADDER_PREDICATE = "direction_v1"             # src/resolve/tiers.py DIR_RULE_VERSION (ADR-0027)
LADDER_FAMILIES = ("revenue",)               # direction_v1 scores revenue only (ADR-0027; capex: ADR-0045 item 7)
SCORED = ("fulfilled", "not_fulfilled", "withdrawn")
VERDICT_SOURCES = ("xbrl", "company_release", "sec_filing_text", "web")
SELECTION_METHODS = (("ladder_extrapolated", "Rate extrapolated down the ladder to tier 0"),
                     ("ipw", "Inverse-probability weighted rate"),
                     ("bounds_worst_case", "Worst-case bounds (no assumption)"),
                     ("bounds_monotone", "Bounds under monotone selection"))
NOT_FALSIFIABLE_DEFINITION = ("Tier 0: forward-looking statements that name no direction, no magnitude and no checkable period, so "
                              "no outcome can prove them wrong. The share is of all forward-looking claims of the family.")
M403 = "M4-03: selection-corrected rates (src/selection)"
# M4-03's committed output (src/selection/run.py): summary.csv (one row per family) and diagnostics.json (meta: label run, code, assumptions)
SELECTION_DIR = REPO / "docs/evidence/ms4/m4-03_selection"
SELECTION_FILES = ("summary.csv", "diagnostics.json")
REPO_SELECTION = "repo"                      # default of `selection_dir`: SELECTION_DIR, read when the ladder is built


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def wilson(k: int, n: int, z: float = 1.959963984540054) -> dict[str, Any] | None:
    """95% Wilson score interval for k successes in n; None when n is 0 (the API's ledger uses the same)."""
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"low": round(max(0.0, centre - half), 4), "high": round(min(1.0, centre + half), 4), "level": 0.95, "method": "wilson"}


def rate(k: int, n: int) -> dict[str, Any]:
    """The contract's `Rate`."""
    return {"n": n, "k": k, "rate": round(k / n, 4) if n else None, "interval": wilson(k, n)}


def table_status(available: bool, producer: str, reason: str | None = None, computed_at: str | None = None) -> dict[str, Any]:
    """The contract's `TableStatus`."""
    return {"status": "available" if available else "unavailable", "reason": None if available else reason, "producer": producer,
            "computed_at": computed_at if available else None}


def _r(v: Any, nd: int = 4) -> float | None:
    if v is None:
        return None
    if isinstance(v, list):               # M4-02's [estimate, 95% low, 95% high]
        v = v[0]
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), nd)


def _bins(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reliability bins in the contract's shape (M4-01 writes `share_fulfilled`, M4-02's dynamic scorer `observed`)."""
    return [{"low": float(b["bin"][0]), "high": float(b["bin"][1]), "n": int(b["n"]), "mean_p": _r(b.get("mean_p")),
             "observed": _r(b.get("observed", b.get("share_fulfilled")))} for b in rows]


def _difference(v: Any) -> dict[str, float] | None:
    if not v or not isinstance(v, list) or len(v) != 3:
        return None
    return {"value": round(float(v[0]), 4), "low": round(float(v[1]), 4), "high": round(float(v[2]), 4)}


def _dynamic_rows(points: dict[str, Any]) -> list[dict[str, Any]]:
    """B0 (the development base rate), B2 and B2p at each evaluation point, from M4-01's or M4-02's dynamic scorer output."""
    rows = []
    for point in POINTS:
        cell = points.get(point)
        if not cell:
            continue
        for key, source in (("B0", "base_rate"), ("B2", "dynamic_B2"), ("B2p", "dynamic_B2p")):
            m = cell.get(key)
            if not m:
                continue
            n = sum(int(b["n"]) for b in m.get("reliability", [])) or int(cell.get("n_claims") or 0)
            rows.append({"source": source, "horizon": point, "n": n, "brier": _r(m.get("brier")),
                         "brier_minus_base_rate": None if key == "B0" else _difference(m.get("d_vs_b0")),
                         "ece": _r(m.get("ece")), "bins": _bins(m.get("reliability", []))})
    return rows


def _numeric_development(a0: dict[str, Any]) -> list[dict[str, Any]]:
    cells = [("all", a0["pooled"])] + sorted(a0.get("by_year", {}).items())
    rows = []
    for year, c in cells:
        n = int(c.get("n_value") or c.get("n") or 0)
        rows.append({"model": "A0", "model_label": NUMERIC_MODELS[0][1], "year": year, "n": n, "unit": "pp", "mae": _r(c.get("ae")),
                     "pinball": _r(c.get("pinball")), "coverage": _r(c.get("cov")), "mean_width": _r(c.get("width")), "level": 0.8})
        for model, label in NUMERIC_MODELS[1:]:
            rows.append({"model": model, "model_label": label, "year": year, "n": n, "unit": "pp",
                         "mae": _r(c.get(f"ae_{model.lower()}")), "pinball": None, "coverage": None, "mean_width": None, "level": None})
    return rows


def _numeric_heldout(main: dict[str, Any]) -> list[dict[str, Any]]:
    cells = [("all", main["pooled"])] + sorted(main.get("by_year", {}).items())
    rows = []
    for year, c in cells:
        n = int(c.get("n_value") or c.get("n") or 0)
        rows.append({"model": "A0", "model_label": NUMERIC_MODELS[0][1], "year": year, "n": n, "unit": "pp",
                     "mae": _r(c.get("candidate.mae")), "pinball": _r(c.get("candidate.pinball")),
                     "coverage": _r(c.get("candidate.coverage80")), "mean_width": _r(c.get("candidate.width80")), "level": 0.8})
        for model, label in NUMERIC_MODELS[1:]:
            rows.append({"model": model, "model_label": label, "year": year, "n": n, "unit": "pp",
                         "mae": _r(c.get(f"{model.lower()}.mae")), "pinball": None, "coverage": None, "mean_width": None, "level": None})
    return rows


def _llm_heldout(a0_run: dict[str, Any]) -> list[dict[str, Any]]:
    common = a0_run.get("llm_common") or {}
    pooled, bins = common.get("pooled") or {}, (common.get("reliability") or {}).get("llm")
    if not pooled or not bins:
        return []
    return [{"source": "llm_baseline", "horizon": "t0", "n": int(pooled.get("n") or 0), "brier": _r(pooled.get("llm.brier")),
             "brier_minus_base_rate": None, "ece": _r(pooled.get("llm.ece")), "bins": _bins(bins)}]


CALIBRATION_NOTE = {
    "development": ("Development: rolling out-of-sample folds 2019-2024 of claims issued before 2025-01-01, from the frozen models' "
                    "M4-01 runs. The value rows are A0's claims (growth in percentage points, 80% interval); the probability rows are "
                    "the dynamic claims at t0 and 90, 30 and 7 days before the release, against the development base rate (B0). "
                    "Development results are not the held-out test."),
    "heldout": ("Held-out: the one M4-02 evaluation of the frozen models on claims issued from 2025-01-01 whose outcome is known "
                "(protocol ms4_heldout_v1). Value rows: A0 against B3 and B4; probability rows: B0, B2 and B2p at each point, and the "
                "zero-shot LLM baseline at t0. Reported once; never used for model work (AGENTS.md section 5)."),
}


def calibration(inputs: dict[str, Path] | None = None) -> dict[str, Any]:
    """The calibration tables by family and set, as bundle.json-ready data, with the inputs' sha256. A missing input file makes its
    tables `unavailable` with the reason; nothing is estimated."""
    inputs = CALIBRATION_INPUTS if inputs is None else inputs
    loaded = {k: json.loads(p.read_text()) for k, p in inputs.items() if p is not None and p.is_file()}
    producer_dev, producer_held = "M4-01: frozen candidates' development metrics", "M4-02: held-out run records (ms4_heldout_v1)"
    out: dict[str, Any] = {"inputs": {k: {"path": str(p.relative_to(REPO)) if p.is_relative_to(REPO) else str(p), "sha256": sha256(p)}
                                      for k, p in inputs.items() if p is not None and p.is_file()},
                           "families": {}}
    for family in CALIBRATED_FAMILIES:
        fam: dict[str, Any] = {}
        a0, b2 = loaded.get("development_a0"), loaded.get("development_b2")
        fam["development"] = {
            "numeric": {"table": table_status(a0 is not None, producer_dev, "the development A0 metrics file is not in this bundle"),
                        "rows": _numeric_development(a0) if a0 else []},
            "probability": {"table": table_status(b2 is not None, producer_dev,
                                                  "the development B2 / B2p metrics file is not in this bundle"),
                            "rows": _dynamic_rows(b2["points"]) if b2 else []},
            "note": CALIBRATION_NOTE["development"]}
        ha0, hb2 = loaded.get("heldout_a0"), loaded.get("heldout_b2")
        fam["heldout"] = {
            "numeric": {"table": table_status(ha0 is not None, producer_held, "the M4-02 A0 run record is not in this bundle"),
                        "rows": _numeric_heldout(ha0["metrics"]["main"]) if ha0 else []},
            "probability": {"table": table_status(hb2 is not None, producer_held, "the M4-02 B2 run record is not in this bundle"),
                            "rows": (_dynamic_rows(hb2["metrics"]["points"]) if hb2 else []) + (_llm_heldout(ha0["metrics"]) if ha0 else [])},
            "note": CALIBRATION_NOTE["heldout"]}
        out["families"][family] = fam
    return out


def _tier(v: Any) -> int | None:
    try:
        t = int(v)
    except (TypeError, ValueError):
        return None
    return t if 0 <= t <= 3 else None


def _num(v: Any) -> float | None:
    """A finite number from a summary.csv cell, else None (empty cells, `inf`, `nan`)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, 4) if math.isfinite(f) else None


def _int(v: Any) -> int | None:
    f = _num(v)
    return int(f) if f is not None else None


def read_selection(selection_dir: Path | str | None) -> dict[str, Any] | None:
    """M4-03's summary.csv rows by family and diagnostics.json's meta, or None when either file is missing."""
    if selection_dir is None or not all((Path(selection_dir) / f).is_file() for f in SELECTION_FILES):
        return None
    selection_dir = Path(selection_dir)
    with (selection_dir / "summary.csv").open(newline="") as f:
        by_family = {r["family"]: r for r in csv.DictReader(f)}
    meta = json.loads((selection_dir / "diagnostics.json").read_text())["meta"]
    return {"families": by_family, "meta": meta, "sha256": {f: sha256(selection_dir / f) for f in SELECTION_FILES}}


def selection_rows(row: dict[str, str], meta: dict[str, Any]) -> list[dict[str, Any]]:
    """The five selection rows of the contract from one summary.csv row of M4-03 (column names: src/selection/run.py)."""
    a = meta.get("assumptions", {})
    producer = (f"M4-03: src/selection at {str(meta.get('code_commit', ''))[:12]} on {meta.get('label_run')} "
                f"(development claims; docs/evidence/ms4/m4-03_selection/summary.csv)")
    n_all, n_checkable = _int(row.get("rows_N")), _int(row.get("checkable_rows"))

    def est(method: str, label: str, value: Any, low: Any, high: Any, n: int | None, assumption: str | None) -> dict[str, Any]:
        ok = any(x is not None for x in (_num(value), _num(low), _num(high)))
        return {"method": method, "label": label, "value": _num(value), "low": _num(low), "high": _num(high), "n": n if ok else None,
                "assumption": assumption, "status": table_status(ok, producer, "M4-03 gives no value for this method and family")}
    return [
        est("naive", "Naive: fulfilled share of the scored claims", row.get("naive"), row.get("naive_low"), row.get("naive_high"),
            _int(row.get("scored_n")), a.get("naive")),
        est("ladder_extrapolated", "Rate extrapolated down the ladder to all claims (tiers 1-3)", row.get("ladder"), None, None, n_all,
            a.get("ladder")),
        est("ipw", "Inverse-probability weighted rate of the checkable claims (logistic; company bootstrap interval)",
            row.get("ipw_logistic"), row.get("ipw_logistic_low"), row.get("ipw_logistic_high"), n_checkable, a.get("ipw")),
        est("bounds_worst_case", "Worst-case bounds for all claims (no assumption)", None, row.get("manski_low"), row.get("manski_high"),
            n_all, a.get("worst case")),
        est("bounds_monotone", "Bounds for all claims under monotone selection", None, row.get("monotone_low"), row.get("monotone_high"),
            n_all, a.get("monotone")),
    ]


def ladder(rows: list[dict[str, Any]], selection_dir: Path | str | None = REPO_SELECTION) -> dict[str, Any]:
    """The ladder by metric family, from flat claim rows (`rows.FLAT_COLUMNS` plus `split`): development rows only. The selection
    rows come from M4-03's committed files in `selection_dir` (default SELECTION_DIR; None: never) when they have the family."""
    if selection_dir == REPO_SELECTION:
        selection_dir = SELECTION_DIR
    dev = [r for r in rows if r.get("split") == "development"]
    sel = read_selection(selection_dir)
    out: dict[str, Any] = {"predicate": LADDER_PREDICATE, "rows_counted": len(dev), "families": {},
                           "selection": None if sel is None else {"label_run": sel["meta"].get("label_run"),
                                                                   "code_commit": sel["meta"].get("code_commit"),
                                                                   "input": sel["sha256"], "families": []}}
    for family in sorted({r["metric_family"] for r in dev if r["metric_family"]}):
        fr = [r for r in dev if r["metric_family"] == family]
        tiered = [r for r in fr if _tier(r.get("extractor_tier")) is not None]
        has_tiers, directional = bool(tiered), family in LADDER_FAMILIES and any(r.get("dir_verdict") for r in fr)
        tiers = []
        for t in (3, 2, 1):
            tr = [r for r in tiered if _tier(r["extractor_tier"]) == t]
            scored = [r for r in tr if r.get("dir_verdict") in SCORED]
            tiers.append({"tier": t, "n_claims": len(tr), "fulfilled": rate(sum(r["dir_verdict"] == "fulfilled" for r in scored),
                                                                              len(scored))})
        tiers_reason = ("no directional verdict for this family: direction_v1 scores revenue only (ADR-0027; capex: ADR-0045 item 7)"
                        if family not in LADDER_FAMILIES else "the label store of this bundle has no directional verdict (label_store_v4+)")
        by_source = []
        for src in VERDICT_SOURCES:
            sr = [r for r in fr if r["verdict"] in SCORED and (r.get("verdict_source") or "xbrl") == src]
            if sr:
                k = sum(r["verdict"] == "fulfilled" for r in sr)
                by_source.append({"verdict_source": src, "n_scored": len(sr), "n_fulfilled": k,
                                  "n_not_fulfilled": sum(r["verdict"] == "not_fulfilled" for r in sr),
                                  "n_withdrawn": sum(r["verdict"] == "withdrawn" for r in sr),
                                  "fulfilled_rate": round(k / len(sr), 4), "interval": wilson(k, len(sr))})
        checked = [r for r in tiered if _tier(r["extractor_tier"]) in (1, 2, 3) and r.get("dir_verdict") in SCORED]
        k_naive = sum(r["dir_verdict"] == "fulfilled" for r in checked)
        naive_ok = directional and bool(checked)
        naive = {"method": "naive", "label": "Naive: fulfilled share of the checked claims (tiers 1-3)",
                 "value": round(k_naive / len(checked), 4) if naive_ok else None,
                 "low": (wilson(k_naive, len(checked)) or {}).get("low") if naive_ok else None,
                 "high": (wilson(k_naive, len(checked)) or {}).get("high") if naive_ok else None,
                 "n": len(checked) if naive_ok else None,
                 "assumption": "The checked claims stand for all claims; selection is ignored, so this overstates the rate (M4-03)",
                 "status": table_status(naive_ok, f"M4-05: {LADDER_PREDICATE} on development rows", tiers_reason)}
        if sel is not None and family in sel["families"]:
            selection = selection_rows(sel["families"][family], sel["meta"])
            out["selection"]["families"].append(family)
        else:
            reason = ("M4-03 has not published its estimates yet" if sel is None
                      else f"M4-03 estimates no rate for this family (its population is the families {LADDER_PREDICATE} scores: "
                      f"ADR-0027, ADR-0050)")
            selection = [naive] + [{"method": m, "label": label, "value": None, "low": None, "high": None, "n": None, "assumption": None,
                                    "status": table_status(False, M403, reason)} for m, label in SELECTION_METHODS]
        out["families"][family] = {
            "tiers": {"table": table_status(directional, f"M4-05: {LADDER_PREDICATE} on development rows (src/resolve/tiers.py)",
                                            tiers_reason), "rows": tiers if directional else []},
            "not_falsifiable": {"table": table_status(has_tiers, "M4-05: extractor tier on development rows",
                                                      "the claims of this bundle have no extractor tier"),
                                "share": rate(sum(_tier(r["extractor_tier"]) == 0 for r in tiered), len(tiered)),
                                "definition": NOT_FALSIFIABLE_DEFINITION},
            "selection": selection,
            "by_source": by_source,
        }
    return out
