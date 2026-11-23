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
# The same rule on the directional verdict of ADR-0027 (`tiers.py`), for schema label_store_v4 (ewu18, M3-01 owner, 2026-11-12):
DIR_COLUMNS = ["dir_verdict_without_withdrawal", "dir_resolved_at_without_withdrawal", "dir_withdrawn_at", "dir_withdrawal_accession",
               "dir_withdrawal_sent_id"]
MAIN = {"verdict": "verdict", "reason": "reason", "resolved_at": "resolved_at", "out": COLUMNS, "source": "verdict_source",
        "split": "split", "checked": "withdrawal_checked"}
DIRECTIONAL = {"verdict": "dir_verdict", "reason": "dir_reason", "resolved_at": "dir_resolved_at", "out": DIR_COLUMNS, "source": "dir_verdict_source",
               "split": "dir_split", "checked": None}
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
    """Does withdrawal event `ev` withdraw claim `row` (ADR-0022 item 3)? A row marked `non_numeric` (its verdict comes from M4-13, a
    non-numeric event claim) is reached only by an event that names its metric family: a withdrawal that names no metric withdraws
    the company's financial guidance, not its event claims (ADR-0035 item 5, amendment proposed 2026-11-20)."""
    if row["cik"] != ev["cik"]:
        return False
    scope = set(ev["metric_scope"])
    if row.get("non_numeric"):
        if row["metric_family"] not in scope - {"all"}:
            return False
    elif "all" not in scope and row["metric_family"] not in scope:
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


def apply(df: pd.DataFrame, ev: pd.DataFrame, cols: dict = MAIN, non_numeric: pd.Series | None = None) -> pd.DataFrame:
    """A copy of the label rows with the withdrawal columns (`cols["out"]`) and `withdrawn` where an event reaches the claim. `cols`
    names the verdict, reason and outcome-date columns the rule reads and writes: `MAIN` (the default) or `DIRECTIONAL`. The split
    column `cols["split"]` is recomputed when the frame has one; `withdrawal_checked` is set True on every row (`MAIN`).
    `non_numeric` (boolean, on `df`'s index) marks the rows whose verdict comes from M4-13; see `reaches`."""
    v, rs, ra, oc = cols["verdict"], cols["reason"], cols["resolved_at"], cols["out"]
    out = df.copy()
    out[oc[0]] = out[v]
    out[oc[1]] = out[ra]
    for c in oc[2:]:
        out[c] = None
    if cols["checked"]:
        out[cols["checked"]] = True
    if ev.empty:
        return out
    t0 = _date(out["t0_date"])
    resolved = _date(out[ra])
    by_cik = {c: g.to_dict("records") for c, g in ev.groupby("cik", sort=False)}
    hit = {}
    for i in out.index[out["cik"].isin(by_cik)]:
        row = {"cik": out.at[i, "cik"], "metric_family": out.at[i, "metric_family"], "verdict": out.at[i, v],
               "reason": out.at[i, rs], "target_label": out.at[i, "target_label"],
               "t0": None if pd.isna(t0[i]) else t0[i], "resolved": None if pd.isna(resolved[i]) else resolved[i],
               "non_numeric": bool(non_numeric.at[i]) if non_numeric is not None else False}
        for e in by_cik[row["cik"]]:              # events are in date order: the first that reaches the claim is the earliest
            if reaches(row, e):
                hit[i] = e
                break
    if not hit:
        return out
    idx = list(hit)
    dates = pd.Series([hit[i]["withdrawn_at"] for i in idx], index=idx, dtype=object)
    out.loc[idx, v] = "withdrawn"
    out.loc[idx, rs] = None
    out.loc[idx, oc[2]] = dates
    out.loc[idx, ra] = dates
    out.loc[idx, oc[3]] = [hit[i]["accession"] for i in idx]
    out.loc[idx, oc[4]] = [hit[i]["sent_id"] for i in idx]
    if cols is MAIN:
        out.loc[idx, "withdrawal_scope"] = [hit[i]["period_scope"] for i in idx]
        out.loc[idx, "withdrawal_quote"] = [hit[i]["quote"] for i in idx]
    if cols["source"] and cols["source"] in out:
        out.loc[idx, cols["source"]] = VERDICT_SOURCE
    if cols["split"] in out:
        out[cols["split"]] = splitmod.assign_split(out, resolved_col=ra, reason_col=rs)["split"]
    return out


def check(df: pd.DataFrame, cols: dict = MAIN) -> None:
    """Gates on a frame `apply` returned with the same `cols`."""
    v, ra, oc = cols["verdict"], cols["resolved_at"], cols["out"]
    w = df[df[v] == "withdrawn"]
    rest = df[df[v] != "withdrawn"]
    if cols["checked"]:
        assert df[cols["checked"]].all()
    assert (rest[v] == rest[oc[0]]).all(), "a verdict changed to something other than withdrawn"
    assert rest[oc[2]].isna().all() and rest[oc[3]].isna().all()
    if len(w):
        assert w[oc[2:5]].notna().all().all()
        assert w[cols["reason"]].isna().all()
        before = w[oc[0]]
        open_ = (before == "indeterminate")
        assert before.isin(list(ELIGIBLE) + ["indeterminate"]).all()
        assert (_date(w["t0_date"]) < _date(w[oc[2]])).all(), "a claim withdrawn on or before its own t0"
        assert (open_ | (_date(w[oc[2]]) < _date(w[oc[1]]))).all(), "a claim withdrawn after its outcome was public"
        assert (_date(w[ra]) == _date(w[oc[2]])).all()
        if cols is MAIN:
            assert w["withdrawal_quote"].notna().all()
