"""`withdrawn` verdicts (plan task M3-01.5, ADR-0022; rule version `resolve_v2`). Pure functions, no I/O beyond reading answers.

`events` turns the classifier's answers (`withdrawal_classify.py`) into withdrawal events: only answers with status `ok` (valid, quote
found in the text) and `is_withdrawal == "yes"`. `apply` assigns `withdrawn` to the label rows those events reach (ADR-0022 items 3-4):

- same CIK, and the claim's metric family is in the event's metric scope (`all` when the statement names no metric; item 1, decided
  2026-11-12);
- the claim was issued before the withdrawal: `t0_date < withdrawn_at` (dates; guidance issued with or after it is a new claim);
- the claim's outcome was not public yet: it is open (`not_yet_reported`) or `withdrawn_at < resolved_at`;
- period: the event names no period (`all_open`), or the claim's `target_label` is one of the periods it names;
- only claims the resolver scored (`fulfilled`, `not_fulfilled`) or that are open; claims `indeterminate` for any other reason stay so.

When several events reach one claim, the earliest (`withdrawn_at`, accession, sent_id) is used. A withdrawn row keeps the resolver's
realized value; its verdict before the withdrawal is in `verdict_without_withdrawal` and its outcome date in
`resolved_at_without_withdrawal`. Its `resolved_at` becomes `withdrawn_at` (the date the verdict became public, which the split uses), its
`reason` is null and its `verdict_source` is `sec_filing_text` (ADR-0032). Downstream, a withdrawn claim counts as `not_fulfilled` in
every rate and binary label (ADR-0035); this module does not apply that.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import split as splitmod
from .withdrawal_classify import load_answers

RULE_VERSION = "resolve_v2"
VERDICT_SOURCE = "sec_filing_text"
ELIGIBLE = ("fulfilled", "not_fulfilled")
COLUMNS = ["verdict_without_withdrawal", "resolved_at_without_withdrawal", "withdrawn_at", "withdrawal_accession", "withdrawal_sent_id",
           "withdrawal_scope", "withdrawal_quote"]
EVENT_COLUMNS = ["cik", "withdrawn_at", "accession", "sent_id", "metric_scope", "period_scope", "periods", "quote", "candidate_id"]


def events(answers: pd.DataFrame | str | Path) -> pd.DataFrame:
    """One row per answer that is a grounded `yes`, sorted by (withdrawn_at, accession, sent_id)."""
    a = load_answers(answers) if isinstance(answers, (str, Path)) else answers
    if a.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)
    ok = a[(a["status"] == "ok") & a["answer"].map(lambda x: isinstance(x, dict) and x.get("is_withdrawal") == "yes")]
    ev = pd.DataFrame({
        "cik": ok["cik"].astype(str).str.zfill(10),
        "withdrawn_at": pd.to_datetime(ok["t0_date"]).dt.date,
        "accession": ok["accession"], "sent_id": ok["sent_id"],
        "metric_scope": ok["answer"].map(lambda x: tuple(x["metric_scope"])),
        "period_scope": ok["answer"].map(lambda x: x["period_scope"]),
        "periods": ok["answer"].map(lambda x: tuple(x["periods"])),
        "quote": ok["answer"].map(lambda x: x["evidence_quote"]),
        "candidate_id": ok["candidate_id"],
    })
    return ev.sort_values(["withdrawn_at", "accession", "sent_id"], kind="mergesort").reset_index(drop=True)[EVENT_COLUMNS]


def _date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce").dt.date


def reaches(row: dict, ev: dict) -> bool:
    """Does withdrawal event `ev` withdraw claim `row` (ADR-0022 item 3)?"""
    if row["cik"] != ev["cik"]:
        return False
    if "all" not in ev["metric_scope"] and row["metric_family"] not in ev["metric_scope"]:
        return False
    is_open = row["verdict"] == "indeterminate" and row["reason"] == splitmod.OPEN_REASON
    if not (row["verdict"] in ELIGIBLE or is_open):
        return False
    t0 = row["t0"]
    if t0 is None or not t0 < ev["withdrawn_at"]:
        return False
    if not is_open and not (row["resolved"] is not None and ev["withdrawn_at"] < row["resolved"]):
        return False
    if ev["period_scope"] == "periods" and row["target_label"] not in ev["periods"]:
        return False
    return True


def apply(df: pd.DataFrame, ev: pd.DataFrame) -> pd.DataFrame:
    """A copy of the label rows with the withdrawal columns (`COLUMNS`) and `withdrawn` where an event reaches the claim; `split` is
    recomputed when the frame has one. `withdrawal_checked` is set True on every row."""
    out = df.copy()
    out["verdict_without_withdrawal"] = out["verdict"]
    out["resolved_at_without_withdrawal"] = out["resolved_at"]
    for c in COLUMNS[2:]:
        out[c] = None
    out["withdrawal_checked"] = True
    if ev.empty:
        return out
    t0 = _date(out["t0_date"])
    resolved = _date(out["resolved_at"])
    by_cik = {c: g.to_dict("records") for c, g in ev.groupby("cik", sort=False)}
    hit = {}
    cand = out.index[out["cik"].isin(by_cik)]
    for i in cand:
        row = {"cik": out.at[i, "cik"], "metric_family": out.at[i, "metric_family"], "verdict": out.at[i, "verdict"],
               "reason": out.at[i, "reason"], "target_label": out.at[i, "target_label"],
               "t0": None if pd.isna(t0[i]) else t0[i], "resolved": None if pd.isna(resolved[i]) else resolved[i]}
        for e in by_cik[row["cik"]]:              # events are in date order: the first that reaches the claim is the earliest
            if reaches(row, e):
                hit[i] = e
                break
    if not hit:
        return out
    idx = list(hit)
    out.loc[idx, "verdict"] = "withdrawn"
    out.loc[idx, "reason"] = None
    out.loc[idx, "withdrawn_at"] = pd.Series([hit[i]["withdrawn_at"] for i in idx], index=idx, dtype=object)
    out.loc[idx, "resolved_at"] = pd.Series([hit[i]["withdrawn_at"] for i in idx], index=idx, dtype=object)
    out.loc[idx, "withdrawal_accession"] = [hit[i]["accession"] for i in idx]
    out.loc[idx, "withdrawal_sent_id"] = [hit[i]["sent_id"] for i in idx]
    out.loc[idx, "withdrawal_scope"] = [hit[i]["period_scope"] for i in idx]
    out.loc[idx, "withdrawal_quote"] = [hit[i]["quote"] for i in idx]
    if "verdict_source" in out:
        out.loc[idx, "verdict_source"] = VERDICT_SOURCE
    if "split" in out:
        out["split"] = splitmod.assign_split(out)["split"]
    return out


def check(df: pd.DataFrame) -> None:
    """Gates on a frame `apply` returned."""
    w = df[df["verdict"] == "withdrawn"]
    rest = df[df["verdict"] != "withdrawn"]
    assert df["withdrawal_checked"].all()
    assert (rest["verdict"] == rest["verdict_without_withdrawal"]).all(), "a verdict changed to something other than withdrawn"
    assert rest["withdrawn_at"].isna().all() and rest["withdrawal_accession"].isna().all()
    if len(w):
        assert w[["withdrawn_at", "withdrawal_accession", "withdrawal_sent_id", "withdrawal_quote"]].notna().all().all()
        assert w["reason"].isna().all()
        before = w["verdict_without_withdrawal"]
        open_ = (before == "indeterminate")
        assert before.isin(list(ELIGIBLE) + ["indeterminate"]).all()
        assert (_date(w["t0_date"]) < _date(w["withdrawn_at"])).all(), "a claim withdrawn on or before its own t0"
        ra = _date(w["resolved_at_without_withdrawal"])
        assert (open_ | (_date(w["withdrawn_at"]) < ra)).all(), "a claim withdrawn after its outcome was public"
        assert (_date(w["resolved_at"]) == _date(w["withdrawn_at"])).all()
