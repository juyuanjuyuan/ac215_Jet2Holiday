"""Coverage tables of a label store (plan task M3-01.8): what the guidance looks like and what the resolver could score.

    uv run --project src/resolve python -m src.resolve.coverage \
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
        --manifest ingest_outputs/labels/labels_20261106_r1/manifest.json \
        --out-dir docs/evidence/ms3/labels_20261106_r1/coverage

Writes `metric_year_tier.csv`, `verdict_reason.csv`, `per_company.csv` and `coverage.md`. Definitions:
  forward-looking  rows whose resolver reason is not `not_forward_looking` (the extractor's `is_forward_looking`)
  tier             the extractor's `resolvability_tier` (column `extractor_tier`, docs/annotation/label_set.md): 3 direction or level +
                   magnitude + explicit period, 2 direction + period, 1 direction + vague period, 0 otherwise. The M3-01.3 ladder on the
                   common directional predicate is not built yet.
  cannot falsify   forward-looking rows of tier 0, or that the extractor marked unscorable (`unscorable_by_extractor`)
  issue year       calendar year of t0
Held-out rows (AGENTS.md 6.6) are counted where only extractor fields are used (metric x year x tier, tier shares) and never in a verdict
or reason count; the verdict table shows their total only.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import pandas as pd

from .run import sha256

ROOT = Path(__file__).resolve().parents[2]
UNIVERSE_ALL = ROOT / "data/universe/universe_ingest_all.csv"
SCORED = ("fulfilled", "not_fulfilled")
NOT_FL = "not_forward_looking"
UNSCORABLE = "unscorable_by_extractor"
VISIBLE_SPLITS = ("development", "purged", "live")       # splits whose verdicts may be counted
COLUMNS = ["proposition_id", "cik", "t0_date", "verdict", "reason", "split", "company_group", "metric_family", "extractor_tier", "claim_key"]


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    d = df[COLUMNS].copy()
    d["issue_year"] = pd.to_datetime(d["t0_date"]).dt.year
    d["tier"] = [("none" if pd.isna(v) else str(int(v))) for v in d["extractor_tier"]]
    d["metric_family"] = d["metric_family"].fillna("none")
    d["forward_looking"] = d["reason"].ne(NOT_FL)
    d["cannot_falsify"] = d["forward_looking"] & (d["tier"].eq("0") | d["reason"].eq(UNSCORABLE))
    d["scored"] = d["verdict"].isin(SCORED)
    return d


def metric_year_tier(d: pd.DataFrame) -> pd.DataFrame:
    fl = d[d["forward_looking"]]
    return fl.groupby(["metric_family", "issue_year", "tier"]).size().rename("rows").reset_index()


def verdict_reason(d: pd.DataFrame) -> pd.DataFrame:
    v = d[d["split"].isin(VISIBLE_SPLITS)].copy()
    v["reason"] = v["reason"].fillna("(scored)")
    t = v.groupby(["verdict", "reason", "split"]).size().unstack(fill_value=0)
    t = t.reindex(columns=list(VISIBLE_SPLITS), fill_value=0)
    t["total"] = t.sum(axis=1)
    return t.reset_index().sort_values(["verdict", "total"], ascending=[True, False]).reset_index(drop=True)


def per_company(d: pd.DataFrame, universe: dict[str, str]) -> pd.DataFrame:
    vis = d["split"].isin(VISIBLE_SPLITS)
    g = d.groupby("cik")
    out = pd.DataFrame({
        "company_group": g["company_group"].first(),
        "rows": g.size(),
        "forward_looking": g["forward_looking"].sum(),
        "tier0": d[d["forward_looking"] & d["tier"].eq("0")].groupby("cik").size(),
        "cannot_falsify": g["cannot_falsify"].sum(),
        "scored_outside_heldout": d[vis & d["scored"]].groupby("cik").size(),
        "scored_claims_outside_heldout": d[vis & d["scored"]].groupby("cik")["claim_key"].nunique(),
        "forward_looking_outside_heldout": d[vis & d["forward_looking"]].groupby("cik").size(),
    }).fillna(0)
    for c in out.columns.drop("company_group"):
        out[c] = out[c].astype(int)
    out["share_cannot_falsify"] = (out["cannot_falsify"] / out["forward_looking"]).where(out["forward_looking"] > 0).round(4)
    out["share_scored"] = (out["scored_outside_heldout"] / out["forward_looking_outside_heldout"]).where(
        out["forward_looking_outside_heldout"] > 0).round(4)
    missing = sorted(set(universe) - set(out.index))
    if missing:
        out = pd.concat([out, pd.DataFrame(index=missing, data={"company_group": "no rows"})])
    out.insert(0, "ticker", [universe.get(c, "") for c in out.index])
    return out.rename_axis("cik").reset_index().sort_values("cik").reset_index(drop=True)


def gates(d: pd.DataFrame, myt: pd.DataFrame, vr: pd.DataFrame, pc: pd.DataFrame) -> None:
    assert int(myt["rows"].sum()) == int(d["forward_looking"].sum()), "metric x year x tier does not add up"
    assert int(vr["total"].sum()) == int(d["split"].isin(VISIBLE_SPLITS).sum()), "verdict table does not add up"
    assert "heldout" not in vr.columns, "a held-out verdict count"
    assert int(pc["rows"].fillna(0).sum()) == len(d), "per-company rows do not add up"


def _cell(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NA:
        return ""
    if isinstance(v, (int,)) or (hasattr(v, "dtype") and pd.api.types.is_integer_dtype(type(v))):
        return f"{int(v):,}"
    if isinstance(v, float):
        return f"{int(v):,}" if v.is_integer() else f"{v:.4g}"
    return str(v)


def _md_table(df: pd.DataFrame, index_name: str | None = None) -> str:
    cols = ([index_name] if index_name else []) + [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for idx, row in df.iterrows():
        lines.append("| " + " | ".join(([str(idx)] if index_name else []) + [_cell(v) for v in row]) + " |")
    return "\n".join(lines)


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{100 * x:.1f}%"


def render(d: pd.DataFrame, myt: pd.DataFrame, vr: pd.DataFrame, pc: pd.DataFrame, source: dict) -> str:
    fl = d[d["forward_looking"]]
    mt = fl.pivot_table(index="metric_family", columns="tier", values="proposition_id", aggfunc="count", fill_value=0)
    mt["total"] = mt.sum(axis=1)
    mt = mt.sort_values("total", ascending=False)
    yt = fl[fl["metric_family"].eq("revenue")].pivot_table(index="issue_year", columns="tier", values="proposition_id", aggfunc="count",
                                                          fill_value=0)
    yt["total"] = yt.sum(axis=1)
    sc = d[d["split"].isin(VISIBLE_SPLITS) & d["scored"]]
    claims = sc.groupby("metric_family")["claim_key"].nunique()
    ho = int(d["split"].eq("heldout").sum())
    has = pc[pc["forward_looking"].fillna(0) > 0]
    big = has[has["forward_looking"] >= 20].sort_values("share_cannot_falsify", ascending=False)
    grp = has.groupby("company_group").agg(companies=("cik", "size"), forward_looking=("forward_looking", "sum"),
                                           cannot_falsify=("cannot_falsify", "sum"), scored=("scored_outside_heldout", "sum"))
    grp["share_cannot_falsify"] = (grp["cannot_falsify"] / grp["forward_looking"]).map(_pct)
    q = has["share_cannot_falsify"].quantile([0.25, 0.5, 0.75])
    lines = [
        f"# Label coverage: `{source['label_run_id']}`", "",
        f"Input `labels.parquet` sha256 `{source['sha256']}`; {len(d):,} rows, {int(d['forward_looking'].sum()):,} forward-looking. "
        "Tier is the extractor's `resolvability_tier` (3 direction or level + magnitude + explicit period, 2 direction + period, "
        "1 direction + vague period, 0 otherwise); the M3-01.3 ladder is not built yet. Made by `python -m src.resolve.coverage`.", "",
        "## Forward-looking rows by metric family and tier (all splits; extractor fields only)", "", _md_table(mt, "metric family"), "",
        "## Revenue: forward-looking rows by issue year and tier", "", _md_table(yt, "issue year"), "",
        f"Full metric x year x tier table: `metric_year_tier.csv`. Scored rows outside held-out by metric family: "
        + ", ".join(f"{m} {n:,} rows ({claims.get(m, 0):,} claims)" for m, n in sc.groupby("metric_family").size().items()) + ".", "",
        "## Verdicts by reason (development, purged, live)", "",
        f"Held-out rows: {ho:,} in total; their verdicts and reasons are not counted here (AGENTS.md 6.6).", "",
        _md_table(vr.assign(k=vr["verdict"] + " / " + vr["reason"]).set_index("k")[[*VISIBLE_SPLITS, "total"]], "verdict / reason"), "",
        "## Guidance that cannot be falsified, per company", "",
        f"Share of a company's forward-looking rows that are tier 0 or marked unscorable by the extractor. Companies with forward-looking "
        f"rows: {len(has)}; quartiles of the share: {_pct(q[0.25])}, {_pct(q[0.5])}, {_pct(q[0.75])}. "
        f"Companies without rows: {int((pc['company_group'] == 'no rows').sum())}.", "",
        _md_table(grp, "company group"), "",
        "Highest shares among companies with at least 20 forward-looking rows:", "",
        _md_table(big.head(10).set_index("ticker")[["forward_looking", "cannot_falsify", "share_cannot_falsify", "scored_outside_heldout"]]
                  .assign(share_cannot_falsify=lambda t: t["share_cannot_falsify"].map(_pct)), "ticker"), "",
        "Every company: `per_company.csv` (`share_scored` = scored rows / forward-looking rows, both outside held-out).", "",
    ]
    return "\n".join(lines)


def build(labels: Path, out_dir: Path, manifest: Path | None = None) -> dict:
    digest = sha256(labels)
    label_run_id = labels.parent.name
    if manifest is not None:
        m = json.loads(manifest.read_text())
        if m["outputs"]["labels.parquet"] != digest:
            raise SystemExit(f"STOP: {labels} does not match {manifest}")
        label_run_id = m["label_run_id"]
    with open(UNIVERSE_ALL, newline="") as f:
        universe = {r["cik"].strip().zfill(10): r["ticker"] for r in csv.DictReader(f)}
    d = prepare(pd.read_parquet(labels, columns=COLUMNS))
    myt, vr, pc = metric_year_tier(d), verdict_reason(d), per_company(d, universe)
    gates(d, myt, vr, pc)
    out_dir.mkdir(parents=True, exist_ok=True)
    myt.to_csv(out_dir / "metric_year_tier.csv", index=False)
    vr.to_csv(out_dir / "verdict_reason.csv", index=False)
    pc.to_csv(out_dir / "per_company.csv", index=False)
    (out_dir / "coverage.md").write_text(render(d, myt, vr, pc, {"label_run_id": label_run_id, "sha256": digest}))
    return {"label_run_id": label_run_id, "rows": len(d), "forward_looking": int(d["forward_looking"].sum()),
            "cannot_falsify": int(d["cannot_falsify"].sum()), "out_dir": str(out_dir)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, help="the label run's manifest.json; checks the labels sha256")
    ap.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    print(json.dumps(build(a.labels, a.out_dir, a.manifest), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
