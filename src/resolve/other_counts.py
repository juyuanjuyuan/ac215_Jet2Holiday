"""Count study of the `other` metric family: which metrics in it are GAAP- and XBRL-checkable. Read-only; decides nothing.

    uv run --project src/resolve python -m src.resolve.other_counts count \
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
        --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' \
        --out-dir docs/evidence/ms3/other_counts

Rows come from the label store through `split.read_split(..., "development")` only: no held-out row is loaded and no verdict column is
read (AGENTS.md 6.6). The extractor leaves `metric.concept` null, so the class of an `other` row comes from a keyword lexicon over its
sentence (`LEXICON`, first match wins; its sha256 is in meta.json). The lexicon is a rough sorter, not a classifier: `lexicon_check.csv`
holds a seeded sample of sentences per class so a person can see what each class catches.
Two quality hints per class, over its tier 2-3 claims: the share whose sentence names a segment or division (guidance for part of the
company, which consolidated XBRL facts do not check) and the share that comes from a table row (columns joined by " | ", where
guidance and historical columns can mix). Both are keyword hints, not checks.
Claims are de-duplicated as in `d6_counts`: cik + class + target period + comparison + magnitude, counted at the first issue.
`gaap_checkable` and `xbrl_concepts` say which us-gaap concepts *could* check a class; whether a company reports them is not counted here
(that needs the raw companyfacts, the `src/process` owner's data).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import split as splitmod
from .run import sha256

# (class, pattern, gaap_checkable, candidate us-gaap concepts). Order matters: first match wins.
LEXICON: list[tuple[str, str, bool, str]] = [
    ("ebitda", r"\bEBITDA\b", False, "none (non-GAAP by definition)"),
    ("free_cash_flow", r"free cash flow", False, "none (non-GAAP by definition)"),
    ("ffo", r"\bA?FFO\b|funds from operations", False, "none (non-GAAP, REIT)"),
    ("noi", r"net operating income|\bNOI\b", False, "none (non-GAAP, real estate)"),
    ("dividend", r"dividend", True, "CommonStockDividendsPerShareDeclared"),
    ("share_count", r"diluted shares|share count|shares outstanding|weighted[- ]average (?:diluted )?shares", True,
     "WeightedAverageNumberOfDilutedSharesOutstanding"),
    ("eps", r"\bEPS\b|earnings per (?:diluted |basic )?(?:common )?share|(?:income|earnings|loss) per (?:diluted |basic )?(?:common )?share"
     r"|per diluted (?:common )?share", True, "EarningsPerShareDiluted, EarningsPerShareBasic"),
    ("effective_tax_rate", r"(?<!property )(?<!sales )tax rate", True, "EffectiveIncomeTaxRateContinuingOperations"),
    ("stock_compensation", r"(?:stock|share)[- ]based compensation", True, "ShareBasedCompensation"),
    ("income_taxes_paid", r"cash (?:paid for (?:income )?taxes|taxes)", True, "IncomeTaxesPaidNet"),
    ("restructuring", r"restructuring|exit costs|severance|impairment", True, "RestructuringCharges, AssetImpairmentCharges"),
    ("other_income", r"other income|non-?operating (?:income|expense)", True, "NonoperatingIncomeExpense, OtherNonoperatingIncomeExpense"),
    ("share_repurchase", r"repurchase|buyback", True, "PaymentsForRepurchaseOfCommonStock"),
    ("operating_income", r"operating (?:income|loss|losses|profit|margin)s?\b|income from operations|(?:loss|earnings) from operations", True,
     "OperatingIncomeLoss (margin: / revenue)"),
    ("rnd_expense", r"research and development|\bR&D\b", True, "ResearchAndDevelopmentExpense"),
    ("sga_expense", r"selling,? general|\bSG&A\b|sales and marketing|selling and marketing|general and administrative|marketing expense",
     True, "SellingGeneralAndAdministrativeExpense, SellingAndMarketingExpense, GeneralAndAdministrativeExpense"),
    ("operating_expenses", r"operating expenses?\b|operating costs?\b|total (?:costs and )?expenses|costs and expenses", True,
     "OperatingExpenses, CostsAndExpenses"),
    ("cost_of_revenue", r"cost of (?:revenue|revenues|sales|goods)", True, "CostOfRevenue, CostOfGoodsAndServicesSold"),
    ("depreciation_amortization", r"depreciation|amortization", True, "DepreciationDepletionAndAmortization, AmortizationOfIntangibleAssets"),
    ("interest", r"interest (?:expense|income)|net interest", True, "InterestExpense, InvestmentIncomeInterest, InterestIncomeExpenseNet"),
    ("net_income", r"\bnet (?:income|earnings|loss)\b", True, "NetIncomeLoss"),
    ("operating_cash_flow", r"cash (?:flows?|provided|generated) (?:from|by) operat", True, "NetCashProvidedByUsedInOperatingActivities"),
    ("operational", r"headcount|employees|\bstores?\b|\busers?\b|subscribers|customers|shipments|backlog|bookings|\bunits\b", False,
     "none (operational, AGENTS.md 5)"),
    ("revenue_like", r"revenue|\bsales\b", False, "segment or product revenue: dimensional facts, not read by processed/"),
]
UNMATCHED = ("unmatched", "", False, "")
CLASSES = [c for c, *_ in LEXICON] + [UNMATCHED[0]]
_RX = [(c, re.compile(p, re.I)) for c, p, *_ in LEXICON]
SEGMENT_RX = re.compile(r"\bsegments?\b|\bdivision\b", re.I)   # a hint that the guidance is for part of the company, not consolidated
TABLE_MARK = "|"                                               # sentence comes from a table row (columns joined by " | ")
LABEL_COLUMNS = ["proposition_id", "cik", "t0_date", "metric_family", "extractor_tier", "label_run_id"]
CHECK_N, CHECK_SEED = 15, 20261112


def lexicon_sha256() -> str:
    return hashlib.sha256(json.dumps(LEXICON).encode()).hexdigest()


def classify(sentence: str) -> str:
    for c, rx in _RX:
        if rx.search(sentence or ""):
            return c
    return UNMATCHED[0]


def _num(x):
    return "" if x is None else repr(round(float(x), 6))


def load_records(patterns: list[str]) -> pd.DataFrame:
    """Every record (all families), with the fields the count needs."""
    rows, files = [], sorted({Path(p) for pat in patterns for p in glob.glob(pat)})
    if not files:
        raise SystemExit(f"STOP: no record files match {patterns}")
    for f in files:
        with open(f) as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                m, tp, cmp_ = r.get("magnitude") or {}, r.get("target_period") or {}, r.get("comparison") or {}
                rows.append({
                    "proposition_id": r["proposition_id"], "accession": r["source"]["accession"],
                    "family": (r.get("metric") or {}).get("family"), "basis": ((r.get("metric") or {}).get("basis") or "null"),
                    "target": tp.get("label") or "", "comparison": cmp_.get("type") or "", "op": m.get("op") or "",
                    "unit": m.get("unit") or "", "mag": "|".join(_num(m.get(k)) for k in ("value", "low", "high")),
                    "sentence": r.get("raw_span") or ""})
    return pd.DataFrame(rows)


def development_rows(labels_path: Path, recs: pd.DataFrame) -> pd.DataFrame:
    """Development rows of the label store (read_split only) joined with their records; `cls` for the `other` family."""
    lab = splitmod.read_split(labels_path, "development", columns=LABEL_COLUMNS)
    d = lab.merge(recs, on="proposition_id", how="left", validate="one_to_one")
    missing = int(d["family"].isna().sum())
    if missing:
        raise SystemExit(f"STOP: {missing} development rows have no extraction record")
    assert (d["family"] == d["metric_family"]).all(), "record family differs from the label store"
    d["tier"] = [("none" if pd.isna(v) else str(int(v))) for v in d["extractor_tier"]]
    d["cls"] = np.where(d["family"] == "other", [classify(s) for s in d["sentence"]], d["family"])
    body = d["cls"] + "|" + d["target"] + "|" + d["comparison"] + "|" + d["op"] + "|" + d["unit"] + "|" + d["mag"]
    d["key_claim"] = d["cik"] + "|" + body
    return d


def first_issue(d: pd.DataFrame) -> pd.DataFrame:
    return d.sort_values(["t0_date", "proposition_id"]).drop_duplicates("key_claim").reset_index(drop=True)


def class_tier_basis(o: pd.DataFrame) -> pd.DataFrame:
    g = o.groupby(["cls", "tier", "basis"])
    return pd.DataFrame({"rows": g.size(), "claims": g["key_claim"].nunique()}).reset_index()


def summary(o: pd.DataFrame, total_dev_rows: int) -> pd.DataFrame:
    info = {c: (chk, concepts) for c, _, chk, concepts in LEXICON + [UNMATCHED]}
    rows = []
    for c in CLASSES:
        x = o[o["cls"] == c]
        ok = x[x["basis"] != "non_GAAP"]
        t3, t23 = first_issue(ok[ok["tier"] == "3"]), first_issue(ok[ok["tier"].isin(["2", "3"])])
        rows.append({"class": c, "gaap_checkable": info[c][0], "xbrl_concepts": info[c][1], "rows": len(x),
                     "share_of_development_rows": round(len(x) / total_dev_rows, 4) if total_dev_rows else 0.0,
                     "rows_non_gaap": int((x["basis"] == "non_GAAP").sum()),
                     "tier3_claims_not_non_gaap": len(t3), "tier23_claims_not_non_gaap": len(t23),
                     "tier23_companies": t23["cik"].nunique(),
                     "tier23_share_segment_hint": round(float(t23["sentence"].str.contains(SEGMENT_RX).mean()), 3) if len(t23) else 0.0,
                     "tier23_share_table_row": round(float(t23["sentence"].str.contains(TABLE_MARK, regex=False).mean()), 3) if len(t23) else 0.0})
    return pd.DataFrame(rows).sort_values("tier23_claims_not_non_gaap", ascending=False, kind="mergesort").reset_index(drop=True)


def lexicon_check(o: pd.DataFrame, n: int = CHECK_N, seed: int = CHECK_SEED) -> pd.DataFrame:
    out = []
    for i, c in enumerate(CLASSES):
        x = o[o["cls"] == c].sort_values("proposition_id")
        if not len(x):
            continue
        pick = x.iloc[np.random.default_rng(seed + i).choice(len(x), size=min(n, len(x)), replace=False)]
        out.append(pd.DataFrame({"class": c, "proposition_id": pick["proposition_id"], "tier": pick["tier"], "basis": pick["basis"],
                                 "sentence": pick["sentence"]}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["class", "proposition_id", "tier", "basis", "sentence"])


def count(labels_path: Path, patterns: list[str], out_dir: Path) -> dict:
    recs = load_records(patterns)
    d = development_rows(labels_path, recs)
    o = d[d["family"] == "other"]
    fam = d.groupby("family").size().rename("development_rows").reset_index()
    out_dir.mkdir(parents=True, exist_ok=True)
    fam.to_csv(out_dir / "families.csv", index=False)
    class_tier_basis(o).to_csv(out_dir / "class_tier_basis.csv", index=False)
    sm = summary(o, len(d))
    sm.to_csv(out_dir / "summary.csv", index=False)
    lexicon_check(o).to_csv(out_dir / "lexicon_check.csv", index=False)
    meta = {"label_run_id": str(d["label_run_id"].iloc[0]) if len(d) else None, "labels_sha256": sha256(labels_path),
            "split": "development (split.read_split)", "development_rows": len(d), "other_rows": len(o),
            "lexicon_sha256": lexicon_sha256(), "lexicon_check": {"n_per_class": CHECK_N, "seed": CHECK_SEED},
            "record_files": len({p for pat in patterns for p in glob.glob(pat)})}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("--labels", type=Path, required=True)
    c.add_argument("--extraction", action="append", required=True, help="glob of record files; repeatable")
    c.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    print(json.dumps(count(a.labels, a.extraction, a.out_dir), indent=1))
    print(pd.read_csv(a.out_dir / "summary.csv")[["class", "gaap_checkable", "rows", "tier3_claims_not_non_gaap",
                                                   "tier23_claims_not_non_gaap", "tier23_companies", "tier23_share_segment_hint",
                                                   "tier23_share_table_row"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
