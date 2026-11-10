"""Claim identity and lineage (plan task M3-01.2), with ADR-0006's merge step (rule 2) and reaffirmation linker (rule 1).

    uv run --project src/resolve python -m src.resolve.lineage build \
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
        --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' \
        --out-dir ingest_outputs/lineage/labels_20261106_r1

Per proposition:
  claim_id       hash of cik, accession, character span and the canonical proposition (metric family, basis, target period,
                 comparison, direction, magnitude); stable across reruns. The same proposition extracted twice from one span shares it;
                 the repeat has `duplicate_of` set, so claim_id is unique among rows without `duplicate_of` (checked)
  duplicate_of   the first proposition (by character offset) in the same filing with the same metric family, basis, target period,
                 comparison and magnitude (ADR-0006 rule 2; the schema's definition); counting layers skip rows that have one
  lineage_id     hash of cik, metric family, basis, target period and comparison; only for an explicit target period and the families
                 revenue, gross_margin and capex (`other` and `none` hold many metrics under one family, the extractor leaves
                 metric.concept null, so their guidance cannot be chained)
  lineage_seq    1, 2, ... over the filings of the lineage, ordered by t0 then accession
  event          per filing of a lineage, against the previous filing (never a later one):
                 initial | reiterated (same magnitude) | raised / lowered (midpoint up / down) | narrowed / widened (same midpoint,
                 range shorter / longer) | not_comparable (no magnitude, or another unit or operator kind on either side)
                 A filing's first non-duplicate proposition carries the event; other distinct propositions of the same lineage in that
                 filing (e.g. scenario ranges) get `alternative_in_filing`.
  prev_proposition_id, days_since_prev   the previous filing's event row
  reaffirms      for a reaffirmation shell: the non-duplicate propositions of the most recent earlier filing of the same company that
                 share the shell's target period (ADR-0006 rule 1); link_status says why a shell stays unlinked
t0 is the label store's (EDGAR acceptance date, ADR-0019). The lineage uses extractor fields only, no verdict.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

LINEAGE_FAMILIES = ("revenue", "gross_margin", "capex")   # `other` and `none` mix metrics (metric.concept is null), so no lineage
EVENTS = ("initial", "reiterated", "raised", "lowered", "narrowed", "widened", "not_comparable", "alternative_in_filing")
REL_TOL = 1e-9
COLUMNS = ["proposition_id", "claim_id", "duplicate_of", "lineage_id", "lineage_seq", "event", "prev_proposition_id", "days_since_prev",
           "reaffirms", "link_status"]


def _h(*parts, n: int = 20) -> str:
    return hashlib.sha256("|".join("" if p is None or (isinstance(p, float) and np.isnan(p)) else str(p) for p in parts).encode()).hexdigest()[:n]


def _f(x):
    return None if x is None else float(x)


def records_frame(patterns: list[str]) -> pd.DataFrame:
    files = sorted({Path(p) for pat in patterns for p in glob.glob(pat)})
    if not files:
        raise SystemExit(f"STOP: no record files match {patterns}")
    rows = []
    for f in files:
        with open(f) as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                m, tp, c, s = r.get("magnitude") or {}, r.get("target_period") or {}, r.get("comparison") or {}, r["source"]
                rows.append({
                    "proposition_id": r["proposition_id"], "cik": r["cik"], "accession": s["accession"],
                    "char_start": s.get("char_start"), "char_end": s.get("char_end"),
                    "family": (r.get("metric") or {}).get("family"), "basis": (r.get("metric") or {}).get("basis"),
                    "target": tp.get("label") or None, "target_kind": tp.get("kind"), "comparison": c.get("type"),
                    "direction": r.get("direction"), "op": m.get("op"), "value": _f(m.get("value")), "low": _f(m.get("low")),
                    "high": _f(m.get("high")), "unit": m.get("unit"), "reaffirmation": r.get("reaffirmation") is not None,
                })
    return signed(pd.DataFrame(rows))


def signed(d: pd.DataFrame) -> pd.DataFrame:
    """Growth written as positive numbers with direction `decrease` ("down 2% to 3%") is negated, as the resolver does
    (`src/resolve/rule.py`), so that raised / lowered compare the stated outcome, not the printed digits."""
    d = d.copy()
    for c in ("value", "low", "high"):
        d[c] = pd.to_numeric(d[c], errors="coerce").astype(float)
    nonneg = d[["value", "low", "high"]].apply(lambda c: c.isna() | (c >= 0)).all(axis=1)
    flip = d["comparison"].ne("level") & d["direction"].eq("decrease") & nonneg & d[["value", "low", "high"]].notna().any(axis=1)
    v, lo, hi = d["value"].copy(), d["low"].copy(), d["high"].copy()
    d.loc[flip, "value"], d.loc[flip, "low"], d.loc[flip, "high"] = -v[flip], -hi[flip], -lo[flip]
    return d


def _mag_key(r) -> str:
    return "|".join("" if v is None or (isinstance(v, float) and np.isnan(v)) else repr(round(float(v), 9)) for v in (r.value, r.low, r.high))


def _interval(r) -> tuple[float, float] | None:
    """(low, high) of a stated magnitude, or None."""
    lo = r.low if pd.notna(r.low) else r.value
    hi = r.high if pd.notna(r.high) else r.value
    if pd.isna(lo) or pd.isna(hi):
        return None
    return (float(lo), float(hi))


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= REL_TOL * max(1.0, abs(a), abs(b))


def compare(prev, cur) -> str:
    """Event of `cur` against `prev` (rows with op, unit, value, low, high)."""
    a, b = _interval(prev), _interval(cur)
    if a is None or b is None or prev.unit != cur.unit:
        return "not_comparable"
    ma, mb = (a[0] + a[1]) / 2, (b[0] + b[1]) / 2
    if not _close(ma, mb):
        return "raised" if mb > ma else "lowered"
    wa, wb = a[1] - a[0], b[1] - b[0]
    if _close(wa, wb):
        return "reiterated"
    return "narrowed" if wb < wa else "widened"


def _join(df: pd.DataFrame, cols: list[str]) -> list[str]:
    def one(v):
        return "" if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA else str(v)
    return ["|".join(one(v) for v in row) for row in df[cols].itertuples(index=False, name=None)]


def _events(leads: pd.DataFrame) -> pd.DataFrame:
    """Vectorised `compare` of each lead row with the previous lead of its lineage. `leads` is sorted in t0 order."""
    lo = leads["low"].where(leads["low"].notna(), leads["value"]).astype(float)
    hi = leads["high"].where(leads["high"].notna(), leads["value"]).astype(float)
    leads = leads.assign(_lo=lo, _hi=hi)
    g = leads.groupby("lineage_id", sort=False)
    plo, phi, punit = g["_lo"].shift(1), g["_hi"].shift(1), g["unit"].shift(1)
    ppid, pt0 = g["proposition_id"].shift(1), g["t0"].shift(1)
    first = ppid.isna()
    comparable = ~first & lo.notna() & hi.notna() & plo.notna() & phi.notna() & (leads["unit"].astype(str) == punit.astype(str))
    tol = lambda a, b: (a - b).abs() <= REL_TOL * np.maximum(1.0, np.maximum(a.abs(), b.abs()))
    mid, pmid, w, pw = (lo + hi) / 2, (plo + phi) / 2, hi - lo, phi - plo
    same_mid, same_w = tol(mid, pmid), tol(w, pw)
    ev = np.select([first, ~comparable, ~same_mid & (mid > pmid), ~same_mid, same_w, w < pw],
                   ["initial", "not_comparable", "raised", "lowered", "reiterated", "narrowed"], default="widened")
    out = pd.DataFrame({"event": ev, "prev_proposition_id": ppid.where(~first, None),
                        "days_since_prev": (leads["t0"] - pt0).dt.days.astype("Int64")}, index=leads.index)
    return out


def build(recs: pd.DataFrame, t0: pd.Series) -> pd.DataFrame:
    """`recs`: records_frame rows; `t0`: proposition_id -> t0 date (the label store's)."""
    d = recs.copy()
    d["t0"] = pd.to_datetime(d["proposition_id"].map(t0))
    if d["t0"].isna().any():
        raise SystemExit(f"STOP: {int(d['t0'].isna().sum())} propositions have no t0 in the label store")
    d["mag"] = [_mag_key(r) for r in d.itertuples()]
    canon = _join(d, ["family", "basis", "target", "comparison", "direction", "op", "unit", "mag"])
    d["claim_id"] = [_h(c, a, s, e, k) for c, a, s, e, k in zip(d["cik"], d["accession"], d["char_start"], d["char_end"], canon)]

    # ADR-0006 rule 2: in-filing repeats
    d["_dk"] = _join(d, ["cik", "accession", "family", "basis", "target", "comparison", "op", "unit", "mag"])
    d = d.sort_values(["t0", "accession", "char_start", "proposition_id"], na_position="last").reset_index(drop=True)
    first = d.groupby("_dk", sort=False)["proposition_id"].transform("first")
    d["duplicate_of"] = pd.Series([f if f != p else None for f, p in zip(first, d["proposition_id"])], index=d.index, dtype=object)

    # lineages: explicit target period, not a reaffirmation shell
    has = d["target_kind"].eq("explicit") & d["target"].notna() & ~d["reaffirmation"] & d["family"].isin(LINEAGE_FAMILIES)
    d["lineage_id"] = None
    d.loc[has, "lineage_id"] = [_h(*row, n=16) for row in d.loc[has, ["cik", "family", "basis", "target", "comparison"]].itertuples(index=False, name=None)]
    live = d[d["lineage_id"].notna() & d["duplicate_of"].isna()]
    lead_mask = ~live.duplicated(["lineage_id", "accession"])
    leads = live[lead_mask]
    seq = leads.groupby("lineage_id", sort=False).cumcount() + 1
    seq_by = dict(zip(zip(leads["lineage_id"], leads["accession"]), seq))
    d["lineage_seq"] = pd.array([seq_by.get((l, a), pd.NA) if l is not None else pd.NA for l, a in zip(d["lineage_id"], d["accession"])],
                                dtype="Int64")
    ev = _events(leads)
    d["event"], d["prev_proposition_id"] = None, None
    d["days_since_prev"] = pd.array([pd.NA] * len(d), dtype="Int64")
    d.loc[ev.index, "event"] = ev["event"].to_numpy()
    d.loc[ev.index, "prev_proposition_id"] = ev["prev_proposition_id"].to_numpy()
    d.loc[ev.index, "days_since_prev"] = ev["days_since_prev"]
    d.loc[live.index[~lead_mask.to_numpy()], "event"] = "alternative_in_filing"

    # ADR-0006 rule 1: reaffirmation shells
    d["reaffirms"], d["link_status"] = None, None
    base = d[d["duplicate_of"].isna() & ~d["reaffirmation"] & d["target"].notna()]
    for i in d.index[d["reaffirmation"]]:
        r = d.loc[i]
        if r["target"] is None or pd.isna(r["target"]):
            d.loc[i, "link_status"] = "no_target_period"
            continue
        cand = base[(base["cik"] == r["cik"]) & (base["target"] == r["target"]) & (base["t0"] < r["t0"])]
        if cand.empty:
            d.loc[i, "link_status"] = "no_earlier_guidance"
            continue
        last_acc = cand.sort_values(["t0", "accession"]).iloc[-1]["accession"]
        d.loc[i, "reaffirms"] = ",".join(sorted(cand.loc[cand["accession"] == last_acc, "proposition_id"]))
        d.loc[i, "link_status"] = "linked"
    assert d.loc[d["duplicate_of"].isna(), "claim_id"].is_unique, "two non-duplicate propositions share a claim_id"
    return d.drop(columns=["_dk"]).sort_values("proposition_id").reset_index(drop=True)


def summary_md(d: pd.DataFrame, source: dict) -> str:
    lin = d[d["lineage_id"].notna()]
    ev = lin.groupby(["family", "event"]).size().unstack(fill_value=0).reindex(columns=list(EVENTS), fill_value=0)
    sizes = lin[lin["duplicate_of"].isna()].groupby("lineage_id")["lineage_seq"].max()
    sh = d[d["reaffirmation"]]
    lines = [f"# Claim lineage over `{source['label_run_id']}`", "",
             f"Input `labels.parquet` sha256 `{source['labels_sha256']}`. Made by `python -m src.resolve.lineage build`.", "",
             f"- propositions {len(d):,}; in-filing duplicates (`duplicate_of`) {int(d['duplicate_of'].notna().sum()):,};",
             f"- propositions in a lineage (revenue, gross margin, capex; explicit target period) {len(lin):,}; lineages {lin['lineage_id'].nunique():,}; filings per "
             f"lineage: median {float(sizes.median()) if len(sizes) else 0:.0f}, 90th percentile {float(sizes.quantile(0.9)) if len(sizes) else 0:.0f}, "
             f"max {int(sizes.max()) if len(sizes) else 0};",
             f"- reaffirmation shells {len(sh):,}" + (": " + ", ".join(f"{k} {v:,}" for k, v in sh["link_status"].value_counts().items()) if len(sh) else "")
             + ".", "",
             "## Events by metric family (non-duplicate propositions in a lineage)", "",
             "| family | " + " | ".join(EVENTS) + " |", "|" + "---|" * (len(EVENTS) + 1)]
    lines += [f"| {f} | " + " | ".join(f"{int(v):,}" for v in row) + " |" for f, row in ev.iterrows()]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    from .run import sha256
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--labels", type=Path, required=True)
    b.add_argument("--extraction", action="append", required=True)
    b.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    labels = pd.read_parquet(a.labels, columns=["proposition_id", "t0_date", "label_run_id"])
    recs = records_frame(a.extraction)
    if set(recs["proposition_id"]) != set(labels["proposition_id"]):
        raise SystemExit("STOP: the records and the label store hold different propositions")
    d = build(recs, labels.set_index("proposition_id")["t0_date"])
    a.out_dir.mkdir(parents=True, exist_ok=True)
    d[["proposition_id", *[c for c in COLUMNS if c != "proposition_id"]]].to_parquet(a.out_dir / "lineage.parquet", index=False)
    src = {"label_run_id": str(labels["label_run_id"].iloc[0]), "labels_sha256": sha256(a.labels)}
    (a.out_dir / "summary.md").write_text(summary_md(d, src))
    print((a.out_dir / "summary.md").read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
