"""Revenue-concept selection policy for `xbrl.build_company` (Stage C).

`BASELINE`: per accession, the first concept of the priority list that the accession reports; every period of that accession then uses
that concept. The production rule (`PRODUCTION`, D7 decided in ADR-0030) is `R2_GUARD90`: the baseline, except that when the chosen
concept is below 90 % of the largest priority concept of the same accession and period, that largest concept is used. The other rules
exist so that candidate fixes can be *simulated* (see `qc_revenue_audit`).

A rule is data (frozen dataclass), loadable from YAML (`config/revenue_concept_overrides.yaml` is a draft, nothing reads it at run time).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class RevenueRule:
    name: str = "baseline_first_in_priority"
    priority: tuple[str, ...] | None = None          # None -> the caller's default priority list
    guard_ratio: float | None = None                 # switch to the largest guard concept of the same (accession, period) if selected < ratio * largest
    guard_concepts: tuple[str, ...] | None = None    # concepts the guard may pick; None -> the priority list
    cik_priority: tuple[tuple[str, tuple[str, ...]], ...] = ()  # ((cik, priority list), ...) replaces `priority` for that company


BASELINE = RevenueRule()
# Candidate R2 of the 2026-10-08 audit (docs/worklog/juyuan/1008.md): 151/151 adjudicated periods; in proc_20261002_r2 it changes only the
# 8 CHTR FY2022-25 periods (4 FY + 4 derived Q4).
R2_GUARD90 = RevenueRule(name="R2_guard90_priority", guard_ratio=0.9)
# The rule stage C uses (D7, ADR-0030; STATUS open decision 1). tests/process/test_revenue_rules.py requires every adjudicated period in
# tests/process/fixtures/revenue_adjudicated.csv to be selected correctly by it.
PRODUCTION = R2_GUARD90


def priority_for(rule: RevenueRule, cik: str, default: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    return tuple(dict(rule.cik_priority).get(cik, rule.priority or tuple(default)))


def rev_concept_by_accession(df: pd.DataFrame, priority: tuple[str, ...]) -> dict[str, str]:
    """First concept of `priority` that the accession reports (the accession-level choice of the baseline rule)."""
    present = df[df.concept.isin(priority)].groupby("accn").concept.agg(set)
    out = {}
    for accn, cs in present.items():
        for c in priority:
            if c in cs:
                out[accn] = c
                break
    return out


def select_revenue(df: pd.DataFrame, rule: RevenueRule, cik: str, default_priority: tuple[str, ...] | list[str]) -> tuple[pd.DataFrame, dict[str, str]]:
    """Rows of `df` (duration facts with columns concept, start, end, val, accn, ...) that carry the revenue of each (accession, period),
    in the original row order, plus the accession-level concept map (diagnostics). With BASELINE and the default priority the result is
    identical to the pre-refactor inline code."""
    priority = priority_for(rule, cik, default_priority)
    rev_concept = rev_concept_by_accession(df, priority)
    rev = df[df.concept.isin(priority)].copy()
    # keep only the accession's chosen concept; a boolean Series, because an empty plain list (a company with none of the concepts) would
    # select zero columns instead of zero rows
    rev = rev[pd.Series([rev_concept.get(a) == c for a, c in zip(rev.accn, rev.concept)], index=rev.index, dtype=bool)]
    if rule.guard_ratio is None:
        return rev, rev_concept
    gc = tuple(rule.guard_concepts or priority)
    order = {c: i for i, c in enumerate(gc)}
    pool = df[df.concept.isin(gc)].copy()
    pool["_o"] = pool.concept.map(order)
    # largest value per (accession, period); ties go to the earlier concept of the guard list
    pool = pool.sort_values(["accn", "start", "end", "val", "_o"], ascending=[True, True, True, False, True], kind="mergesort")
    top = pool.drop_duplicates(["accn", "start", "end"], keep="first").set_index(["accn", "start", "end"])
    keep, repl = [], []
    for idx, (a, s, e, v) in zip(rev.index, zip(rev.accn, rev.start, rev.end, rev.val)):
        t = top.loc[(a, s, e)] if (a, s, e) in top.index else None
        if t is not None and v < rule.guard_ratio * t.val:
            repl.append((a, s, e))
        else:
            keep.append(idx)
    out = rev.loc[keep]
    if repl:
        rows = pool[[(a, s, e) in set(repl) for a, s, e in zip(pool.accn, pool.start, pool.end)]]
        rows = rows.sort_values(["accn", "start", "end", "val", "_o"], ascending=[True, True, True, False, True], kind="mergesort")
        rows = rows.drop_duplicates(["accn", "start", "end"], keep="first").drop(columns="_o")
        out = pd.concat([out, rows]).sort_index(kind="mergesort")
    return out, rev_concept


def rule_from_dict(d: dict, default_priority: tuple[str, ...] | list[str] = ()) -> RevenueRule:
    """Build a rule from the YAML structure of config/revenue_concept_overrides.yaml (see the draft file for the schema)."""
    cik_pr = tuple((str(c).zfill(10), tuple(v["priority"])) for c, v in (d.get("company_overrides") or {}).items())
    return RevenueRule(
        name=d.get("name", "unnamed"),
        priority=tuple(d["priority"]) if d.get("priority") else None,
        guard_ratio=(d.get("guard") or {}).get("ratio"),
        guard_concepts=tuple((d.get("guard") or {}).get("concepts") or ()) or None,
        cik_priority=cik_pr,
    )


def load_candidate_rules(path, default_priority: tuple[str, ...] | list[str] = ()) -> dict[str, RevenueRule]:
    """Read the `candidates` section of revenue_concept_overrides.yaml (a draft; the pipeline never calls this)."""
    import yaml
    with open(path) as f:
        doc = yaml.safe_load(f)
    out = {}
    for name, d in (doc.get("candidates") or {}).items():
        d = dict(d)
        d["name"] = name
        out[name] = rule_from_dict(d, default_priority)
    return out
