"""Count study for D6, the second metric family (plan task M3-01.10). Read-only.

    uv run --project src/resolve python -m src.resolve.d6_counts count \
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
        --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 \
        --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' \
        --out-dir docs/evidence/ms3/d6_counts
    # after the sheet is filled by a person:
    uv run --project src/resolve python -m src.resolve.d6_counts score \
        --sheet docs/evidence/ms3/d6_counts/gm_basis_sheet.csv \
        --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' --out-dir docs/evidence/ms3/d6_counts

Claims: the label store's propositions of the families revenue (reference), gross_margin and capex, de-duplicated
  in a filing     cik + accession + family + target period + comparison + magnitude (the plan's key)
  across filings  the same without the accession: guidance restated in later filings counts once
Basis is the extractor's `metric.basis`. Gross margin is resolvable with the processed run only for companies with a first-reported gross
margin in `fin_periods` (an upper bound: the target period itself may be missing); capex has no column in `processed/`.
The blind sheet holds 80 gross-margin claims of tiers 2-3 issued before 2025-01-01, without the extractor's basis; a person fills
`human_basis` (GAAP, non_GAAP or unclear, the schema's values) and `score` compares it with the extractor.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .run import sha256
from .split import HELDOUT_START

ROOT = Path(__file__).resolve().parents[2]
UNIVERSE_ALL = ROOT / "data/universe/universe_ingest_all.csv"
FAMILIES = ("revenue", "gross_margin", "capex")
SHEET_N, SHEET_SEED = 80, 20261110
BASES = ("GAAP", "non_GAAP", "unclear")            # the extraction schema's enum (metric.basis)
LABEL_COLUMNS = ["proposition_id", "cik", "t0_date", "split", "metric_family", "extractor_tier", "label_run_id"]
SHEET_COLUMNS = ["item", "proposition_id", "cik", "ticker", "t0_date", "doc_type", "accession", "filing_index", "sentence", "human_basis",
                 "notes"]


def _num(x):
    return "" if x is None else repr(round(float(x), 6))


def load_records(patterns: list[str], families=FAMILIES) -> pd.DataFrame:
    rows, files = [], sorted({Path(p) for pat in patterns for p in glob.glob(pat)})
    if not files:
        raise SystemExit(f"STOP: no record files match {patterns}")
    for f in files:
        with open(f) as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                fam = (r.get("metric") or {}).get("family")
                if fam not in families:
                    continue
                m, tp, cmp_ = r.get("magnitude") or {}, r.get("target_period") or {}, r.get("comparison") or {}
                rows.append({
                    "proposition_id": r["proposition_id"], "accession": r["source"]["accession"], "doc_type": r["source"]["doc_type"],
                    "family": fam, "basis": (r["metric"].get("basis") or "null"), "target": tp.get("label") or "",
                    "comparison": cmp_.get("type") or "", "op": m.get("op") or "", "unit": m.get("unit") or "",
                    "mag": "|".join(_num(m.get(k)) for k in ("value", "low", "high")), "sentence": r.get("raw_span") or "",
                })
    return pd.DataFrame(rows)


def claims(labels: pd.DataFrame, recs: pd.DataFrame) -> pd.DataFrame:
    """One row per proposition of the three families, with the label store's t0, split and tier and the two claim keys."""
    d = recs.merge(labels, on="proposition_id", how="inner", validate="one_to_one")
    assert (d["family"] == d["metric_family"]).all(), "record family differs from the label store"
    body = d["family"] + "|" + d["target"] + "|" + d["comparison"] + "|" + d["op"] + "|" + d["unit"] + "|" + d["mag"]
    d["key_filing"] = d["cik"] + "|" + d["accession"] + "|" + body
    d["key_claim"] = d["cik"] + "|" + body
    d["issue_year"] = pd.to_datetime(d["t0_date"]).dt.year
    d["tier"] = [("none" if pd.isna(v) else str(int(v))) for v in d["extractor_tier"]]
    d["before_2025"] = pd.to_datetime(d["t0_date"]) < pd.Timestamp(HELDOUT_START)
    return d


def family_tier_basis(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby(["family", "tier", "basis"])
    out = pd.DataFrame({"rows": g.size(), "claims_in_filing": g["key_filing"].nunique(), "claims": g["key_claim"].nunique(),
                        "claims_before_2025": d[d["before_2025"]].groupby(["family", "tier", "basis"])["key_claim"].nunique()})
    return out.fillna(0).astype(int).reset_index()


def first_issue(d: pd.DataFrame) -> pd.DataFrame:
    """One row per claim: its first issue (earliest t0, then proposition_id)."""
    return d.sort_values(["t0_date", "proposition_id"]).drop_duplicates("key_claim").reset_index(drop=True)


def company_year(d: pd.DataFrame) -> pd.DataFrame:
    fi = first_issue(d[d["tier"].isin(["2", "3"])])
    t = fi.groupby(["family", "cik", "issue_year", "tier"]).size().unstack("tier", fill_value=0)
    t = t.reindex(columns=["2", "3"], fill_value=0).rename(columns={"2": "tier2_claims", "3": "tier3_claims"})
    return t.reset_index()


def gm_companies(processed_dir: Path) -> set[str]:
    f = pd.read_parquet(processed_dir / "fin_periods.parquet", columns=["cik", "gross_margin"])
    return set(f.loc[f["gross_margin"].notna(), "cik"])


def summary(d: pd.DataFrame, cy: pd.DataFrame, gm_ciks: set[str]) -> pd.DataFrame:
    rows = []
    for fam in FAMILIES:
        x = d[d["family"] == fam]
        for tiers, name in ((["3"], "tier 3"), (["2", "3"], "tiers 2-3")):
            y = first_issue(x[x["tier"].isin(tiers)])
            c = cy[cy["family"] == fam]
            per = c[["tier2_claims", "tier3_claims"]].sum(axis=1) if tiers == ["2", "3"] else c["tier3_claims"]
            c = c[per > 0]
            per = per[per > 0]
            dev = y[y["before_2025"]]
            resolv = "n/a (no column in processed/)" if fam == "capex" else (
                str(int(dev["cik"].isin(gm_ciks).sum())) if fam == "gross_margin" else "revenue (resolver v0)")
            gaap = dev[dev["basis"] != "non_GAAP"]                       # every family: non-GAAP claims are not scored (AGENTS.md 5)
            rows.append({"family": fam, "tiers": name, "claims": len(y), "claims_before_2025": len(dev),
                         "claims_before_2025_basis_not_non_gaap": len(gaap),
                         "companies": y["cik"].nunique(), "company_years": len(c),
                         "median_claims_per_company_year": float(np.median(per)) if len(per) else 0.0,
                         "before_2025_from_companies_with_gm_in_processed": resolv})
    return pd.DataFrame(rows)


def make_sheet(d: pd.DataFrame, universe: dict[str, str], n: int = SHEET_N, seed: int = SHEET_SEED) -> pd.DataFrame:
    pool = first_issue(d[(d["family"] == "gross_margin") & d["tier"].isin(["2", "3"]) & d["before_2025"]])
    pool = pool.sort_values("proposition_id").reset_index(drop=True)
    pick = pool.iloc[np.random.default_rng(seed).choice(len(pool), size=min(n, len(pool)), replace=False)].sort_values("t0_date")
    s = pd.DataFrame({
        "item": [f"g{i:03d}" for i in range(1, len(pick) + 1)], "proposition_id": pick["proposition_id"].to_numpy(),
        "cik": pick["cik"].to_numpy(), "ticker": [universe.get(c, "") for c in pick["cik"]],
        "t0_date": pd.to_datetime(pick["t0_date"]).dt.date.astype(str).to_numpy(), "doc_type": pick["doc_type"].to_numpy(),
        "accession": pick["accession"].to_numpy(),
        "filing_index": [f"https://www.sec.gov/Archives/edgar/data/{int(c)}/{a.replace('-', '')}/" for c, a in zip(pick["cik"], pick["accession"])],
        "sentence": pick["sentence"].to_numpy(), "human_basis": "", "notes": ""})
    assert "basis" not in s.columns
    return s[SHEET_COLUMNS]


def count(labels_path: Path, processed_dir: Path, patterns: list[str], out_dir: Path) -> dict:
    with open(UNIVERSE_ALL, newline="") as f:
        universe = {r["cik"].strip().zfill(10): r["ticker"] for r in csv.DictReader(f)}
    labels = pd.read_parquet(labels_path, columns=LABEL_COLUMNS)
    recs = load_records(patterns)
    d = claims(labels, recs)
    want = labels[labels["metric_family"].isin(FAMILIES)]
    assert len(d) == len(want), f"{len(want) - len(d)} label-store rows of the three families have no record"
    ftb, cy = family_tier_basis(d), company_year(d)
    sm = summary(d, cy, gm_companies(processed_dir))
    out_dir.mkdir(parents=True, exist_ok=True)
    ftb.to_csv(out_dir / "family_tier_basis.csv", index=False)
    cy.to_csv(out_dir / "company_year.csv", index=False)
    sm.to_csv(out_dir / "summary.csv", index=False)
    sheet, blank = out_dir / "gm_basis_sheet.csv", make_sheet(d, universe)
    if sheet.exists():                                                 # a rerun keeps the sheet; it may already be filled
        old = pd.read_csv(sheet, dtype=str, keep_default_na=False)
        if list(old["proposition_id"]) != list(blank["proposition_id"]):
            raise SystemExit(f"STOP: {sheet} holds other claims than this run would draw; it is never overwritten")
    else:
        blank.to_csv(sheet, index=False)
    meta = {"label_run_id": str(labels["label_run_id"].iloc[0]), "labels_sha256": sha256(labels_path),
            "fin_periods_sha256": sha256(processed_dir / "fin_periods.parquet"), "rows": {f: int((d["family"] == f).sum()) for f in FAMILIES},
            "sheet": {"n": SHEET_N, "seed": SHEET_SEED, "pool": "gross_margin, tiers 2-3, first issue, t0 before 2025-01-01"}}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    return meta


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p, den = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / den, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (round(c - h, 4), round(c + h, 4))


def score(sheet_path: Path, patterns: list[str], out_dir: Path) -> dict:
    s = pd.read_csv(sheet_path, dtype=str, keep_default_na=False)
    bad = s[~s["human_basis"].isin(BASES)]
    if len(bad):
        raise SystemExit(f"STOP: {len(bad)} rows without a human_basis in {BASES} (first: {bad['item'].iloc[0]})")
    recs = load_records(patterns, families=("gross_margin",)).set_index("proposition_id")
    s["extractor_basis"] = s["proposition_id"].map(recs["basis"])
    conf = pd.crosstab(s["human_basis"], s["extractor_basis"])
    k, n = int((s["human_basis"] == s["extractor_basis"]).sum()), len(s)
    res = {"n": n, "agree": k, "agreement": round(k / n, 4), "wilson95": wilson(k, n),
           "human_counts": s["human_basis"].value_counts().to_dict(), "confusion": conf.to_dict()}
    (out_dir / "gm_basis_score.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str) + "\n")
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("--labels", type=Path, required=True)
    c.add_argument("--processed-dir", type=Path, required=True)
    c.add_argument("--extraction", action="append", required=True, help="glob of record files; repeatable")
    c.add_argument("--out-dir", type=Path, required=True)
    s = sub.add_parser("score")
    s.add_argument("--sheet", type=Path, required=True)
    s.add_argument("--extraction", action="append", required=True)
    s.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "count":
        print(json.dumps(count(a.labels, a.processed_dir, a.extraction, a.out_dir), indent=1))
        print(pd.read_csv(a.out_dir / "summary.csv").to_string(index=False))
    else:
        print(json.dumps(score(a.sheet, a.extraction, a.out_dir), indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
