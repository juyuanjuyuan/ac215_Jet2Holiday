"""Tiers on a common directional predicate (plan task M3-01.3; ADR-0027, accepted 2026-11-12; in the label store from label_store_v4).

The proposal's resolvability ladder (docs/requirements/proposal-detailed-2026-09-24.md, Path 1): to compare fulfilment across tiers,
every tier is also scored on the same, weaker test, "did revenue move in the stated direction over the target period". Rule v0
(`rule.py`) stays the magnitude verdict of tier 3; this module adds a second verdict, `dir_verdict`, next to it.

    uv run --project src/resolve python -m src.resolve.tiers count \
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
        --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 \
        --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' \
        --out-dir ingest_outputs/tiers/labels_20261106_r1

Scope (checked in this order; the reason of the first failed check is `dir_reason`): forward-looking; revenue; GAAP basis; tier 1-3;
no extractor `unscorable_reason` other than the one naming what the tier lacks by definition (ALLOWED_UNSCORABLE); not a second-order claim (the sentence speaks of a growth *rate* or of acceleration / deceleration,
SECOND_ORDER); a direction:
  tier 3, growth (yoy / qoq)  the sign of the signed guidance midpoint (rule v0's signed bounds); a stated direction that disagrees
                              stops with `direction_conflict`
  tier 3, level               implied by the guidance midpoint against the same period a year earlier, as first reported and public at
                              t0 (`implied_direction_unknown` when that revenue was not public at t0); within the flat band -> flat
  tier 2                      the stated direction; comparison yoy, or qoq / sequential for a quarter
  tier 1                      the stated direction; comparison yoy or unspecified; scored over the window below
Realized quantity, first-reported values, point in time as in rule v0:
  explicit target period      yoy (or qoq) revenue growth of that period, public at its known date (`resolved_at`)
  tier 1 window               growth of the sum of the first WINDOW_QUARTERS fiscal quarters ending after t0 over the sum of the
                              WINDOW_QUARTERS quarters before them; `resolved_at` = the latest known date among the window's quarters
Predicate: increase -> growth > 0; decrease -> growth < 0; flat -> |growth| <= FLAT_BAND_PCT points.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import re
import sys
from pathlib import Path

import pandas as pd

from . import rule
from . import split as splitmod

DIR_RULE_VERSION = "direction_v1"
FLAT_BAND_PCT = 2.0           # ADR-0027: "flat" is met within +-2 percentage points of growth
WINDOW_QUARTERS = 4           # ADR-0027 (plan M3-01.3's suggestion): tier 1 is scored over the next four fiscal quarters
EPS = rule.EPS
SECOND_ORDER = re.compile(r"\bgrowth rates?\b|\brates? of growth\b|\bpace of (?:revenue |sales )?growth\b|decelerat|accelerat|"
                          r"\bslow(?:er|ing|down)\b|\bgrowth (?:to|will|should|may) moderate\b|\bmoderat(?:e|ing|ion) (?:in|of) (?:the )?growth\b",
                          re.I)
# The extractor marks why a claim fails rule v0; for the ladder, the reason that only names what the tier lacks by definition is not a
# reason to drop it: tier 2 lacks a magnitude, tier 1 lacks an explicit period (scored over the window instead). ADR-0027 item 1.
ALLOWED_UNSCORABLE = {1: ("no_target_period", "no_direction_or_magnitude"), 2: ("no_direction_or_magnitude",)}
DIR_REASONS = ("not_forward_looking", "out_of_scope_metric", "non_gaap_basis", "basis_unclear", "tier_0", "unscorable_by_extractor",
               "second_order_claim", "no_direction", "comparison_not_directional", "no_target_period", "direction_conflict",
               "implied_direction_unknown", "company_unknown", "company_stopped_reporting", "not_yet_reported", "fact_missing",
               "target_period_ambiguous", "revenue_concept_suspect", "target_period_ended_before_t0", "base_fact_missing",
               "outcome_known_at_t0", "window_incomplete",
               # passed through from rule v0's target-period and quantity checks (tier 3 and tier 2 reuse them)
               "half_year_not_mapped_v0", "comparison_not_supported_v0", "unit_not_supported_v0", "no_magnitude",
               "base_period_not_prior_year")
OUT_KEYS = ("dir_rule_version", "dir_tier", "extractor_unscorable", "dir_verdict", "dir_reason", "dir_direction", "dir_direction_source", "dir_quantity",
            "dir_window", "dir_realized", "dir_resolved_at")


def predicate(direction: str, growth: float) -> str:
    if direction == "increase":
        ok = growth > EPS
    elif direction == "decrease":
        ok = growth < -EPS
    elif direction == "flat":
        ok = abs(growth) <= FLAT_BAND_PCT + EPS
    else:
        raise ValueError(direction)
    return "fulfilled" if ok else "not_fulfilled"


def _sign(x: float, band: float = 0.0) -> str:
    return "flat" if abs(x) <= band + EPS else ("increase" if x > 0 else "decrease")


def scope_reason(rec: dict) -> str | None:
    if not rec.get("is_forward_looking"):
        return "not_forward_looking"
    m = rec.get("metric") or {}
    if m.get("family") != "revenue":
        return "out_of_scope_metric"
    if m.get("basis") == "non_GAAP":
        return "non_gaap_basis"
    if m.get("basis") != "GAAP":
        return "basis_unclear"
    if rec.get("resolvability_tier") not in (1, 2, 3):
        return "tier_0"
    u = rec.get("unscorable_reason")
    if u is not None and u not in ALLOWED_UNSCORABLE.get(rec["resolvability_tier"], ()):
        return "unscorable_by_extractor"
    if SECOND_ORDER.search(rec.get("raw_span") or ""):
        return "second_order_claim"
    return None


class Ctx:
    """Per-run lookups, built once: fin_periods without *_latest, fiscal year end month, data cut-off, companies that stopped."""

    def __init__(self, fin: pd.DataFrame, fye_month: dict[str, int], last_known: dict[str, dt.date], stopped: frozenset[str]):
        self.fin, self.fye_month, self.last_known, self.stopped = fin, fye_month, last_known, stopped
        q = fin[(fin.period_type == "Q")].copy()
        q["k"] = q.fiscal_year * 4 + q.fiscal_quarter
        self.quarters = {c: g.sort_values("k") for c, g in q.groupby("cik")}


def _missing(ctx: Ctx, cik: str, period_end: dt.date) -> str:
    after = cik not in ctx.last_known or period_end > ctx.last_known[cik]
    if after and cik in ctx.stopped:
        return "company_stopped_reporting"
    return "not_yet_reported" if after else "fact_missing"


def _target_growth(rec: dict, ctx: Ctx, t0: dt.date, target: rule.Target, quantity: str, out: dict) -> str | None:
    """Fill realized growth of an explicit target period (yoy_pct or qoq_pct); return a stop reason or None."""
    cik = rec["cik"]
    rows = rule._rows(ctx.fin, cik, target)
    if rows.empty:
        return _missing(ctx, cik, rule.expected_period_end(target, ctx.fye_month[cik]))
    if len(rows) > 1 or (rows.period_status != "ok").any():
        return "target_period_ambiguous"
    row = rows.iloc[0]
    if bool(row.revenue_concept_suspect):
        return "revenue_concept_suspect"
    if row.period_end <= t0:
        return "target_period_ended_before_t0"
    at = rule._known(row, quantity)
    if at is None:
        return "base_fact_missing"
    if at <= t0:
        return "outcome_known_at_t0"
    base_rows = rule._rows(ctx.fin, cik, rule.base_of(target, quantity))
    base_rows = base_rows[base_rows.period_status == "ok"]
    if base_rows.empty or bool(base_rows.iloc[0].revenue_concept_suspect):
        return "revenue_concept_suspect" if not base_rows.empty else "base_fact_missing"
    pit = rule._pit_row(ctx.fin, cik, row, at)
    assert pit is not None
    out.update(dir_realized=float(pit.revenue_yoy if quantity == "yoy_pct" else pit.revenue_qoq) * 100, dir_resolved_at=at,
               dir_window=rule.label_of(target))
    return None


def _window_growth(rec: dict, ctx: Ctx, t0: dt.date, out: dict) -> str | None:
    cik = rec["cik"]
    q = ctx.quarters.get(cik)
    if q is None or q.empty:
        return _missing(ctx, cik, t0)
    after = q[q.period_end > t0]
    if len(after) < WINDOW_QUARTERS:
        return "not_yet_reported" if (cik not in ctx.stopped) else "company_stopped_reporting"
    k0 = int(after.k.iloc[0])
    want = list(range(k0 - WINDOW_QUARTERS, k0 + WINDOW_QUARTERS))
    inwin = q[q.k.isin(want)]
    if inwin.k.duplicated().any():
        return "target_period_ambiguous"                           # two rows for one fiscal quarter (as rule v0: never guess)
    sel = inwin.set_index("k").reindex(want)
    if sel.revenue_first_reported.isna().any() or (sel.period_status != "ok").any():
        return "window_incomplete"
    if sel.revenue_concept_suspect.astype(bool).any():
        return "revenue_concept_suspect"
    win, prev = sel.iloc[WINDOW_QUARTERS:], sel.iloc[:WINDOW_QUARTERS]
    known = pd.to_datetime(win.known_date_revenue)
    if known.isna().any():
        return "window_incomplete"
    at = known.max().date()
    if at <= t0:
        return "outcome_known_at_t0"
    if (pd.to_datetime(prev.known_date_revenue) > pd.Timestamp(at)).any():
        return "window_incomplete"                                 # a base quarter public only after the window: not point in time
    growth = (float(win.revenue_first_reported.sum()) / float(prev.revenue_first_reported.sum()) - 1) * 100
    first, last = win.iloc[0], win.iloc[-1]
    out.update(dir_realized=growth, dir_resolved_at=at,
               dir_window=f"FY{int(first.fiscal_year)}Q{int(first.fiscal_quarter)}-FY{int(last.fiscal_year)}Q{int(last.fiscal_quarter)}")
    return None


def _implied_direction(rec: dict, ctx: Ctx, t0: dt.date, target: rule.Target, mid: float) -> str | None:
    """Direction implied by a level guidance against the same period a year earlier, as public at t0."""
    rows = rule._rows(ctx.fin, rec["cik"], rule.prior_year(target))
    rows = rows[rows.period_status == "ok"]
    if rows.empty:
        return None
    pit = rule._pit_row(ctx.fin, rec["cik"], rows.iloc[0], t0)
    if pit is None or pd.isna(pit.revenue_first_reported) or float(pit.revenue_first_reported) <= 0 or bool(pit.revenue_concept_suspect):
        return None
    return _sign((mid / float(pit.revenue_first_reported) - 1) * 100, FLAT_BAND_PCT)


def resolve_direction(rec: dict, ctx: Ctx) -> dict:
    src = rec.get("source") or {}
    t0 = dt.date.fromisoformat(src["t0_date"])
    out = {k: None for k in OUT_KEYS}
    out.update(proposition_id=rec["proposition_id"], dir_rule_version=DIR_RULE_VERSION, dir_tier=rec.get("resolvability_tier"),
               extractor_unscorable=rec.get("unscorable_reason"),
               dir_verdict="indeterminate")

    def stop(reason: str) -> dict:
        out["dir_reason"] = reason
        return out

    if (r := scope_reason(rec)) is not None:
        return stop(r)
    tier, stated = rec["resolvability_tier"], rec.get("direction")
    ctype = (rec.get("comparison") or {}).get("type")
    if rec["cik"] not in ctx.fye_month:
        return stop("company_unknown")

    if tier == 3:
        status, target = rule.parse_label((rec.get("target_period") or {}).get("label"))
        if target is None:
            return stop(status)
        quantity, r = rule.quantity_reason(rec, target)
        if quantity is None:
            return stop(r)
        op, lo, hi = rule.signed_bounds(rec, quantity)
        mid = (lo + hi) / 2
        if quantity == "level":
            direction = _implied_direction(rec, ctx, t0, target, mid)
            if direction is None:
                return stop("implied_direction_unknown")
            source, quantity = "implied_from_level", "yoy_pct"
        else:
            if quantity == "yoy_usd":
                quantity = "yoy_pct"
            direction, source = _sign(mid), "guidance_sign"
            if op in (">=", "<=") and mid == 0:
                direction = "increase" if op == ">=" else "decrease"
            if stated in ("increase", "decrease", "flat") and stated != direction:
                return stop("direction_conflict")
        out.update(dir_direction=direction, dir_direction_source=source, dir_quantity=quantity)
        r = _target_growth(rec, ctx, t0, target, quantity, out)
    else:
        if stated not in ("increase", "decrease", "flat"):
            return stop("no_direction")
        out.update(dir_direction=stated, dir_direction_source="stated")
        if tier == 2:
            status, target = rule.parse_label((rec.get("target_period") or {}).get("label"))
            if target is None:
                return stop(status)
            if ctype == "yoy":
                quantity = "yoy_pct"
            elif ctype in ("qoq", "sequential") and target.period_type == "Q":
                quantity = "qoq_pct"
            else:
                return stop("comparison_not_directional")
            out["dir_quantity"] = quantity
            r = _target_growth(rec, ctx, t0, target, quantity, out)
        else:
            if ctype not in ("yoy", "unspecified", None):
                return stop("comparison_not_directional")
            out["dir_quantity"] = f"window_{WINDOW_QUARTERS}q_yoy_pct"
            r = _window_growth(rec, ctx, t0, out)
    if r is not None:
        return stop(r)
    out["dir_verdict"] = predicate(out["dir_direction"], out["dir_realized"])
    return out


# ---------------------------------------------------------------- run over a label store

def load_ctx(processed_dir: Path) -> Ctx:
    """The same lookups as `run.resolve_all` builds for rule v0."""
    from .run import load_fin
    fin = load_fin(processed_dir)
    dim = pd.read_parquet(processed_dir / "dim_company.parquet")
    fye = {r.cik: int(r.fye_month) for r in dim.itertuples() if not pd.isna(r.fye_month)}
    last_known = fin.groupby("cik").revenue_first_filed_date.max().to_dict()
    stopped = frozenset(dim.cik[dim.stopped_sec_reporting.fillna(False).astype(bool)]) if "stopped_sec_reporting" in dim.columns else frozenset()
    return Ctx(fin, fye, last_known, stopped)


def check(d: pd.DataFrame) -> None:
    """Run-time gates, as rule v0's: verdict set, reasons, point in time for every scored row."""
    assert set(d.dir_verdict) <= {"fulfilled", "not_fulfilled", "indeterminate"}
    assert set(d.dir_reason.dropna()) <= set(DIR_REASONS), set(d.dir_reason.dropna()) - set(DIR_REASONS)
    sc = d[d.dir_verdict != "indeterminate"]
    assert sc.dir_reason.isna().all() and d[d.dir_verdict == "indeterminate"].dir_reason.notna().all()
    assert (pd.to_datetime(sc.dir_resolved_at) > pd.to_datetime(sc.t0_date)).all(), "a directional verdict uses a value public at t0"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("--labels", type=Path, required=True)
    c.add_argument("--processed-dir", type=Path, required=True)
    c.add_argument("--extraction", action="append", required=True)
    c.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    labels = pd.read_parquet(a.labels, columns=["proposition_id", "t0_date", "verdict", "label_run_id"]).set_index("proposition_id")
    ctx = load_ctx(a.processed_dir)
    rows = []
    for f in sorted({Path(p) for pat in a.extraction for p in glob.glob(pat)}):
        with open(f) as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                if (r.get("metric") or {}).get("family") != "revenue":
                    continue
                r["source"]["t0_date"] = pd.Timestamp(labels.at[r["proposition_id"], "t0_date"]).date().isoformat()  # the label store's t0
                rows.append(resolve_direction(r, ctx))
    d = pd.DataFrame(rows)
    d["t0_date"] = d["proposition_id"].map(labels["t0_date"])
    d["v0_verdict"] = d["proposition_id"].map(labels["verdict"])
    check(d)
    d["split"] = splitmod.assign_split(d.rename(columns={"dir_resolved_at": "resolved_at", "dir_reason": "reason"}))["split"]
    a.out_dir.mkdir(parents=True, exist_ok=True)
    d.to_parquet(a.out_dir / "directions.parquet", index=False)
    (a.out_dir / "summary.md").write_text(summary_md(d, str(labels["label_run_id"].iloc[0])))
    print((a.out_dir / "summary.md").read_text())
    return 0


def summary_md(d: pd.DataFrame, label_run_id: str) -> str:
    dev = d[d["split"] == "development"]
    t = dev.groupby(["dir_tier", "dir_verdict"]).size().unstack(fill_value=0).reindex(columns=["fulfilled", "not_fulfilled", "indeterminate"],
                                                                                         fill_value=0)
    scored = t["fulfilled"] + t["not_fulfilled"]
    lines = [f"# Directional predicate over `{label_run_id}` ({DIR_RULE_VERSION}, ADR-0027)", "",
             f"Revenue propositions {len(d):,}; development rows {len(dev):,}. Held-out and live rows are not counted here (AGENTS.md 6.6); "
             f"purged rows ({int((d['split'] == 'purged').sum()):,}) are left out. Rows, not de-duplicated claims.", "",
             "## Development rows by tier and directional verdict", "", "| tier | fulfilled | not fulfilled | indeterminate | fulfilled share of scored |",
             "|---|---|---|---|---|"]
    for tier, row in t.iterrows():
        n = int(scored.loc[tier])
        lines.append(f"| {tier} | {int(row.fulfilled):,} | {int(row.not_fulfilled):,} | {int(row.indeterminate):,} | "
                     + (f"{row.fulfilled / n:.3f} (n={n:,})" if n else "n/a") + " |")
    r = dev[dev["dir_verdict"] == "indeterminate"].groupby(["dir_tier", "dir_reason"]).size().unstack(0, fill_value=0)
    lines += ["", "## Development rows not scored, by reason and tier", "", "| reason | " + " | ".join(str(c) for c in r.columns) + " |",
              "|---" * (len(r.columns) + 1) + "|"]
    lines += [f"| {k} | " + " | ".join(f"{int(v):,}" for v in row) + " |" for k, row in r.iterrows()]
    u = dev[dev["dir_tier"].isin([1, 2])].fillna({"extractor_unscorable": "(none)"}).groupby(["extractor_unscorable", "dir_tier"]).size().unstack(fill_value=0)
    lines += ["", "## Tiers 1-2, development rows by the extractor's unscorable_reason", "", "| unscorable_reason | " + " | ".join(str(c) for c in u.columns) + " |",
              "|---" * (len(u.columns) + 1) + "|"]
    lines += [f"| {k} | " + " | ".join(f"{int(v):,}" for v in row) + " |" for k, row in u.iterrows()]
    t3 = dev[(dev["dir_tier"] == 3) & dev["dir_verdict"].isin(["fulfilled", "not_fulfilled"]) & dev["v0_verdict"].isin(["fulfilled", "not_fulfilled"])]
    if len(t3):
        x = pd.crosstab(t3["v0_verdict"], t3["dir_verdict"])
        cols = list(x.columns)
        lines += ["", "## Tier 3: rule v0 verdict vs directional verdict, development rows scored by both", "",
                  "| v0 \\ direction | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
        lines += [f"| {k} | " + " | ".join(f"{int(v):,}" for v in row) + " |" for k, row in x.iterrows()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
