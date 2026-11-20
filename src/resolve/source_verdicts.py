"""Verdicts from a source other than XBRL in the label store (schema `label_store_v5`, ADR-0042; ADR-0032 item "every verdict carries
its source").

The first source is `company_release` (M4-12, method spec in `src/resolve/README.md`, "Non-GAAP verdicts from the company's earnings
release"): the scored claim tables of a `nongaap_pilot.py score` run, as kept in `docs/evidence/` (`verdicts.csv` or `verdicts.csv.gz`
and `summary.json`). Step 1 (claims with a magnitude) fills the main verdict columns; step 2 (direction only, ADR-0027's predicate)
fills the directional ones. The XBRL verdict of the row is kept beside it.

Which rows: the run scored one row per claim (its first development mention). Every other mention of the same claim (the run's claim
key, recomputed from the record by the run's own `claim_row` / `direction_row`) issued before 2025-01-01 and before the release was
accepted gets the same verdict. Only rows whose XBRL verdict is `indeterminate` are changed; a held-out row is never changed.

Evidence columns are named for any source so M4-13's `sec_filing_text` and `web` verdicts can fill them (`evidence_url` is empty for
`company_release`).
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path

import pandas as pd

from . import nongaap_pilot
from . import split as splitmod

SOURCE = "company_release"
COLUMNS = ["source_run", "verdict_xbrl", "reason_xbrl", "resolved_at_xbrl", "evidence_accession", "evidence_url", "evidence_quote",
           "evidence_period", "evidence_computed"]
DIR_COLUMNS = ["dir_verdict_source", "dir_verdict_xbrl", "dir_reason_xbrl", "dir_resolved_at_xbrl"]
KEYS = {"magnitude": ["cik", "target", "measure", "quantity", "op", "low", "high"], "direction": ["cik", "target", "measure", "direction"]}
TARGET = {   # the label-store columns a step writes: verdict, reason, realized, resolved_at, source, and the columns keeping the XBRL values
    "magnitude": {"verdict": "verdict", "reason": "reason", "realized": "realized", "resolved_at": "resolved_at", "source": "verdict_source",
                  "keep": ("verdict_xbrl", "reason_xbrl", "resolved_at_xbrl")},
    "direction": {"verdict": "dir_verdict", "reason": "dir_reason", "realized": "dir_realized", "resolved_at": "dir_resolved_at",
                  "source": "dir_verdict_source", "keep": ("dir_verdict_xbrl", "dir_reason_xbrl", "dir_resolved_at_xbrl")},
}
VERDICTS = ("fulfilled", "not_fulfilled", "indeterminate")


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _num(v) -> float | None:
    if v is None or v == "" or (isinstance(v, float) and pd.isna(v)):
        return None
    return round(float(v), 6)


def _key(row, kind: str) -> tuple:
    return tuple(_num(row[k]) if k in ("low", "high") else str(row[k]) for k in KEYS[kind])


def _day(v) -> dt.date | None:
    return None if v in (None, "") or (isinstance(v, float) and pd.isna(v)) else dt.date.fromisoformat(str(v)[:10])


def load(run_dir: Path) -> tuple[pd.DataFrame, dict]:
    """The scored claims of one `nongaap_pilot.py score` run and its provenance. `kind` comes from the table (a `direction` column)."""
    run_dir = Path(run_dir)
    files = [p for p in (run_dir / "verdicts.csv", run_dir / "verdicts.csv.gz") if p.is_file()]
    if len(files) != 1 or not (run_dir / "summary.json").is_file():
        raise SystemExit(f"STOP: {run_dir} needs exactly one of verdicts.csv / verdicts.csv.gz and a summary.json")
    f = files[0]
    with (gzip.open(f, "rt") if f.suffix == ".gz" else open(f)) as fh:
        v = pd.read_csv(fh, dtype=str, keep_default_na=False)
    summary = json.loads((run_dir / "summary.json").read_text())
    kind = "direction" if "direction" in v.columns else "magnitude"
    if not v["verdict"].isin(VERDICTS).all() or not v["proposition_id"].is_unique:
        raise SystemExit(f"STOP: {f}: verdicts outside {VERDICTS} or a repeated proposition_id")
    if (v["t0_date"] >= splitmod.HELDOUT_START.isoformat()).any() or (v["release_t0"].ne("")
                                                                         & (v["release_t0"] >= splitmod.HELDOUT_START.isoformat())).any():
        raise SystemExit(f"STOP: {f} has a claim or a release on or after {splitmod.HELDOUT_START}: development verdicts only")
    if len({_key(r, kind) for r in v.to_dict("records")}) != len(v):
        raise SystemExit(f"STOP: {f}: two rows with the same claim key")
    prov = {"kind": kind, "run_id": summary["reader"]["run_id"], "reader": summary["reader"], "file": f.name, "file_sha256": _sha256(f),
            "summary_sha256": _sha256(run_dir / "summary.json"), "claims": len(v)}
    return v, prov


def apply(df: pd.DataFrame, recs: list[dict], v: pd.DataFrame, prov: dict) -> tuple[pd.DataFrame, dict]:
    """A copy of the label rows with the source's verdicts on the rows of its claims (module docstring). The `COLUMNS` and, for a
    direction run, `DIR_COLUMNS` must already exist (`init`)."""
    kind = prov["kind"]
    t = TARGET[kind]
    row_of = {"magnitude": nongaap_pilot.claim_row, "direction": nongaap_pilot.direction_row}[kind]
    by_key = {_key(r, kind): r for r in v.to_dict("records")}
    pos = pd.Series(range(len(df)), index=df["proposition_id"].to_numpy())
    out = df.copy()
    hits: dict[int, dict] = {}
    direct = 0
    for rec in recs:
        row, _ = row_of(rec)
        if not row:
            continue
        hit = by_key.get(_key(row, kind))
        if hit is None or rec["proposition_id"] not in pos.index:
            continue
        i = int(pos[rec["proposition_id"]])
        t0, rel = _day(out.iloc[i]["t0_date"]), _day(hit["release_t0"])
        if t0 >= splitmod.HELDOUT_START or (rel is not None and t0 >= rel):
            continue
        hits[i] = hit
        direct += rec["proposition_id"] == hit["proposition_id"]
    if direct != len(v):
        matched = {h["proposition_id"] for i, h in hits.items() if out.iloc[i]["proposition_id"] == h["proposition_id"]}
        missing = sorted(set(v["proposition_id"]) - matched)
        raise SystemExit(f"STOP: {len(v) - direct} scored claims of {prov['run_id']} are not rows of this label store "
                         f"(first: {missing[:3]}); build from the same extraction runs")
    idx = sorted(hits)
    rows = out.index[idx]
    xbrl = out.loc[rows, t["verdict"]]
    if not xbrl.eq("indeterminate").all():
        raise SystemExit(f"STOP: {prov['run_id']} would replace a decided XBRL verdict ({int((~xbrl.eq('indeterminate')).sum())} rows)")
    for col, src in zip(t["keep"], (t["verdict"], t["reason"], t["resolved_at"])):
        out.loc[rows, col] = out.loc[rows, src].to_numpy()
    hv = [hits[i] for i in idx]
    out.loc[rows, t["verdict"]] = [h["verdict"] for h in hv]
    out.loc[rows, t["reason"]] = [h["reason"] or None for h in hv]
    out.loc[rows, t["realized"]] = [_num(h["realized"]) if _num(h["realized"]) is not None else float("nan") for h in hv]
    out.loc[rows, t["resolved_at"]] = pd.Series([_day(h["release_t0"]) for h in hv], index=rows, dtype=object)
    out.loc[rows, t["source"]] = SOURCE
    out.loc[rows, "source_run"] = prov["run_id"]
    out.loc[rows, "evidence_accession"] = [h["release_accession"] or None for h in hv]
    out.loc[rows, "evidence_quote"] = [h["quote"] or None for h in hv]
    out.loc[rows, "evidence_period"] = [h["actual_period"] or None for h in hv]
    out.loc[rows, "evidence_computed"] = pd.Series([h["computed"] == "True" for h in hv], index=rows, dtype=object)
    stats = {**{k: prov[k] for k in ("run_id", "kind", "reader", "file", "file_sha256", "summary_sha256", "claims")},
             "rows": len(idx), "rows_other_mentions": len(idx) - direct,
             "rows_by_verdict": dict(sorted(pd.Series([h["verdict"] for h in hv]).value_counts().items()))}
    return out, stats


def init(df: pd.DataFrame) -> pd.DataFrame:
    """The `COLUMNS` and `DIR_COLUMNS`, empty, with `dir_verdict_source` = `xbrl` (the directional verdict of ADR-0027 is from XBRL)."""
    out = df.copy()
    for c in COLUMNS + DIR_COLUMNS:
        out[c] = pd.Series([None] * len(out), index=out.index, dtype=object)
    out["dir_verdict_source"] = "xbrl"
    return out


def check(df: pd.DataFrame) -> None:
    """Gates of `label_store_v5` on the final table (after withdrawals and splits)."""
    main = df["source_run"].notna() & df["verdict_xbrl"].notna()
    dirr = df["dir_verdict_xbrl"].notna()
    assert not (main & dirr).any(), "a row with a company_release verdict in both the main and the directional columns"
    assert df.loc[~main, ["verdict_xbrl", "reason_xbrl", "resolved_at_xbrl"]].isna().all().all()
    for m, v, xs in ((main, "verdict", "verdict_xbrl"), (dirr, "dir_verdict", "dir_verdict_xbrl")):
        r = df[m]
        assert r[xs].eq("indeterminate").all(), "a decided XBRL verdict replaced"
        assert (pd.to_datetime(r["t0_date"]).dt.date < splitmod.HELDOUT_START).all(), "a held-out row with a company_release verdict"
        src = "verdict_source" if v == "verdict" else "dir_verdict_source"
        assert r[src].isin([SOURCE, "sec_filing_text"]).all() and r["source_run"].notna().all()
        assert (r[v].eq("withdrawn") | r[src].eq(SOURCE)).all()
        rel = r[r[src].eq(SOURCE) & r[v].ne("indeterminate")]
        ra = "resolved_at" if v == "verdict" else "dir_resolved_at"
        assert (pd.to_datetime(rel["t0_date"]) < pd.to_datetime(rel[ra])).all(), "a decided verdict from a release not after the claim"
    split_col = {"verdict_source": "split", "dir_verdict_source": "dir_split"}
    for src, sc in split_col.items():
        assert not (df[src].eq(SOURCE) & df[sc].eq("heldout")).any()
    assert df["dir_verdict_source"].isin(["xbrl", SOURCE, "sec_filing_text"]).all()
    assert df.loc[~dirr, ["dir_reason_xbrl", "dir_resolved_at_xbrl"]].isna().all().all()
    assert df.loc[~(main | dirr), ["source_run", *COLUMNS[4:]]].isna().all().all(), "evidence on a row without a non-XBRL verdict"
