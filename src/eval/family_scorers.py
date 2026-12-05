"""ADR-0043 item 8 (amendment of 2026-11-30): the held-out scorer of M4-15's served family bundle (`families_bundle`), for the one-time
held-out evaluation of protocol `m415_heldout_v1` (`src/eval/config/m415_heldout.yaml`, `docs/experiments/m415-heldout-protocol.md`).
`src/eval/heldout.py` calls it; nothing here reads held-out rows by itself.

Candidate directory (`--candidate-dir`; every file is pinned with its sha256 under the candidate's `artifacts` in the protocol):
  bundle/run.json, bundle/context_pooled.parquet, bundle/track.parquet   `gs://claimledger/models/m415_bundle_20261124_r1/`
  tabpfn/tabpfn-v3.5-20260909.safetensors                             `gs://claimledger/models/tabpfn_weights/` (Prior Labs' licence)
  processed/dim_company.parquet, processed/fin_periods.parquet         `proc_20261122_r1`, as the bundle's run.json records
  evidence/<table>/<n>.<ext>                                          M4-12 and M4-13's evidence tables (which claims each reader run
                                                                       scored), the files the bundle's run.json records; the candidate's
                                                                       `inputs.evidence` lists them per table

Held-out claims, with the development definitions of `src/predict/families.py` (`candidates`, `resolve_claims`) applied to the held-out
rows: each family's decided verdict (`fulfilled`, `not_fulfilled`, `withdrawn` = not fulfilled, ADR-0035), the family assigned by the
reader run that set the verdict (`origin`), one family per proposition (FAMILIES order), first issues by the family key, keys with
conflicting outcomes dropped. A row whose verdict comes from a reader run outside the development mapping is counted, not scored. The
held-out rows are those of the main verdict's split (`split.read_split(..., "heldout")`): a directional claim whose main verdict is
still open is not in them. An outcome after the protocol's cut-off is the prospective set (ADR-0036): counted, not scored. M4-12's and
M4-13's readers ran on development claims only, so in `labels_20261123_r2` held-out non-GAAP and non-numeric claims have no verdict and
those families score no claim (n = 0).

Probabilities: the bundle exactly as served (`families.predict_live`): features at t0 with the development claims as history
(`track.parquet`), TabPFN 3.5 refitted on the stored context, its Platt calibration; a family the bundle cannot fit gets its base rate.
Metrics per family and pooled (every claim weighted equally): n, companies, share fulfilled; Brier, ECE, AUC and Murphy decomposition of
the model and of B0 (the family's development base rate in the bundle); model - B0 with a company-clustered 95% interval.
Tables written to `--out`: identifiers, family, dates, outcome, the probability and B0 (ADR-0025: held-out verdicts are public).

Run under `src/predict`'s environment (TabPFN): `uv run --project src/predict --group research --frozen python -m src.eval.heldout ...`.
The bundle has no LightGBM group, so LightGBM is never imported in this process (macOS: LightGBM and torch in one process hang).
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.predict import families as fam
from src.predict import predictor

from . import heldout

BUNDLE = ("bundle/run.json", "bundle/context_pooled.parquet", "bundle/track.parquet")
WEIGHTS = "tabpfn/tabpfn-v3.5-20260909.safetensors"
PROCESSED = ("processed/dim_company.parquet", "processed/fin_periods.parquet")
EVIDENCE_TABLES = ("nongaap_full", "nongaap_direction", "non_numeric")
N_BOOT, BOOT_SEED = fam.N_BOOT, fam.BOOT_SEED
GROUPS = ("scored", "after_cutoff", "before_window")   # before_window only with a window start (protocol `outcome_after`)
TABLE_COLUMNS = ["proposition_id", "cik", "family", "t0_date", "resolved_at", "eval_group", "verdict", "y", "p_fulfilled", "p_raw",
                 "base_rate", "fit", "shown_in_api"]


@dataclass
class State:
    bundle_dir: Path
    B: dict
    large: dict
    dim: pd.DataFrame
    fin: pd.DataFrame
    history: pd.DataFrame
    ev: dict
    runs: dict
    record: dict


def evidence_files(ctx: heldout.Context) -> dict[str, list[str]]:
    ev = (ctx.candidate.get("inputs") or {}).get("evidence") or {}
    if set(ev) != set(EVIDENCE_TABLES) or not all(ev.values()):
        raise heldout.Refused(f"inputs.evidence must list the files of {list(EVIDENCE_TABLES)}")
    return {k: [str(x) for x in ev[k]] for k in EVIDENCE_TABLES}


def _all_pinned(ctx: heldout.Context) -> None:
    from . import candidates
    for rel in (*BUNDLE, WEIGHTS, *PROCESSED, *[f for v in evidence_files(ctx).values() for f in v]):
        candidates._pinned(ctx, rel)


def development_runs(labels: Path, ev: dict, n_files: dict) -> dict:
    """Each evidence table's reader run ids, from the development rows (`families.source_runs`, as the bundle's training table)."""
    main, direc = fam.read_labels(labels)
    return fam.source_runs(main, direc, ev, n_files)


def prepare(ctx: heldout.Context) -> dict:
    """Pre-run checks (no held-out row): every file pinned; the bundle trained on the protocol's labels and processed run; the evidence
    files the bundle's run.json records; TabPFN 3.5 set up; the development reader runs. -> {"record", "state"}"""
    _all_pinned(ctx)
    d = ctx.candidate_dir
    files = evidence_files(ctx)
    B = json.loads((d / "bundle/run.json").read_text())
    sha = B.get("inputs_sha256") or {}
    if sha.get("labels") != [heldout.training_sha256(ctx.protocol)]:
        raise heldout.Refused(f"bundle/run.json: labels sha256 {sha.get('labels')}, the protocol freezes "
                              f"{heldout.training_sha256(ctx.protocol)}")
    for rel, key in zip(PROCESSED, ("dim_company_sha256", "fin_periods_sha256")):
        if heldout.sha256(d / rel) != B.get(key):
            raise heldout.Refused(f"{rel}: sha256 differs from the bundle's {key}")
    for k, rels in files.items():
        if sorted(heldout.sha256(d / r) for r in rels) != sorted(sha.get(k) or []):
            raise heldout.Refused(f"evidence {k}: the files differ from those of the bundle's run.json")
    kinds = {g["kind"] for g in B["groups"].values()}
    if kinds - set(fam.LARGE_KINDS):
        raise heldout.Refused(f"the bundle has groups of kinds {sorted(kinds)}; this scorer serves TabPFN 2.5/3.5 groups only")
    large, info = fam._large_setup(argparse.Namespace(tabpfn35_checkpoint=str(d / WEIGHTS), tabpfn25_checkpoint=None, threads=None))
    dim, fin = pd.read_parquet(d / PROCESSED[0]), pd.read_parquet(d / PROCESSED[1])
    history = pd.read_parquet(d / "bundle/track.parquet")
    history["resolved_at"] = fam._date(history.resolved_at)
    paths = {k: [str(d / r) for r in rels] for k, rels in files.items()}
    ev = fam.read_evidence(paths["nongaap_full"], paths["nongaap_direction"], paths["non_numeric"])
    runs = development_runs(heldout.development_labels(ctx), ev, {k: len(v) for k, v in files.items()})
    record = {"bundle": B.get("bundle_id"), "model_version": B.get("model_version"), "groups": {g: v["kind"] for g, v in B["groups"].items()},
              "tabpfn": info, "development_reader_runs": runs, "history_claims": int(len(history))}
    return {"record": record, "state": State(d / "bundle", B, large, dim, fin, history, ev, runs, record)}


def origin_tolerant(lab: pd.DataFrame, runs: dict, directional: bool = False) -> pd.Series:
    """`families.origin` without its stops: a verdict of a reader run outside `runs`, or a source that does not match its run, is
    'unmapped' (counted, not scored) instead of stopping the attempt."""
    verdict = "dir_verdict" if directional else "verdict"
    source = f"{verdict}_source" if directional else "verdict_source"
    own = {r: n for n in fam.EVIDENCE if fam.EVIDENCE[n][0] == verdict for r in runs[n]}
    others = {r for n in fam.EVIDENCE if fam.EVIDENCE[n][0] != verdict for r in runs[n]}
    o = lab.source_run.map(own).astype(object)
    xbrl = lab.source_run.isna() | lab.source_run.isin(others)
    o[xbrl] = "xbrl"
    ok = xbrl & (lab[source].eq("xbrl") | (lab[source].eq(fam.WITHDRAWAL_SOURCE) & lab[verdict].eq("withdrawn")))
    for name in own.values():
        ok |= (o == name) & lab[source].isin(fam.EVIDENCE[name][2])
    o[~ok] = "unmapped"
    return o


def heldout_candidates(main: pd.DataFrame, ev: dict, runs: dict) -> tuple[pd.DataFrame, dict]:
    """`families.candidates` on held-out rows (the main split's rows carry both verdicts), with `origin_tolerant`."""
    direc = main
    mo, do = origin_tolerant(main, runs), origin_tolerant(direc, runs, directional=True)
    counts: dict = {"unmapped_rows": {"verdict": fam._vc(main.loc[mo == "unmapped", "verdict"]),
                                      "dir_verdict": fam._vc(direc.loc[(do == "unmapped") & direc.dir_verdict.notna(), "dir_verdict"])},
                    "verdicts": {}, "other_mentions_dropped": {}}
    parts = []
    for f in fam.XBRL_FAMILIES:
        d = main[(mo == "xbrl") & (main.metric_family == f)]
        counts["verdicts"][f] = fam._vc(d.verdict)
        d = d[d.verdict.isin(fam.Y_OF)]
        parts.append(fam._label_part(d, f, d.verdict, d.resolved_at))
    d = direc[(do == "xbrl") & direc.dir_verdict.notna()]
    counts["verdicts"]["directional"] = fam._vc(d.dir_verdict)
    d = d[d.dir_verdict.isin(fam.Y_OF)]
    p = fam._label_part(d, "directional", d.dir_verdict, d.dir_resolved_at)
    p["quantity"], p["dir_window"], p["dir_direction"] = d.dir_quantity.to_numpy(), d.dir_window.to_numpy(), d.dir_direction.to_numpy()
    p["low"], p["high"] = np.nan, np.nan
    parts.append(p)
    a = fam._scored(main[mo == "nongaap_full"], ev["nongaap_full"], "verdict", "nongaap", counts)
    b = fam._scored(direc[do == "nongaap_direction"], ev["nongaap_direction"], "dir_verdict", "nongaap", counts)
    counts["verdicts"]["nongaap"] = fam._vc(pd.concat([a.verdict, b.dir_verdict], ignore_index=True))
    a, b = a[a.verdict.isin(fam.Y_OF)], b[b.dir_verdict.isin(fam.Y_OF)]
    side = pd.concat([ev["nongaap_full"].assign(ng_direction=None), ev["nongaap_direction"]], ignore_index=True)
    side = side[["proposition_id", "target", "measure", "quantity", "op", "low", "high", "ng_direction"]].rename(
        columns={"target": "ng_target", "quantity": "ng_quantity", "op": "ng_op", "low": "ng_low", "high": "ng_high"})
    side = side.drop_duplicates("proposition_id")
    for rows, verdict, outcome in ((a, a.verdict, a.resolved_at), (b, b.dir_verdict, b.dir_resolved_at)):
        p = fam._label_part(rows, "nongaap", verdict, outcome).drop(columns=["measure", "ng_target", "ng_direction"])
        p = p.merge(side, on="proposition_id", how="left", validate="many_to_one")
        p["quantity"], p["op"], p["low"], p["high"] = p.ng_quantity, p.ng_op, fam._num(p.ng_low), fam._num(p.ng_high)
        parts.append(p)
    d = fam._scored(main[mo == "non_numeric"], ev["non_numeric"], "verdict", "non_numeric", counts)
    counts["verdicts"]["non_numeric"] = fam._vc(d.verdict)
    d = d[d.verdict.isin(fam.Y_OF)]
    p = fam._label_part(d, "non_numeric", d.verdict, d.resolved_at)
    p["stratum"] = p.proposition_id.map(dict(zip(ev["non_numeric"].proposition_id, ev["non_numeric"].stratum)))
    p["low"], p["high"] = np.nan, np.nan
    parts.append(p)
    cols = ["proposition_id", "family", "verdict", "resolved_at", "t0_date", "label_run_id", *fam.CLAIM_FIELDS, "low", "high",
            *fam.SIDE_FIELDS]
    c = pd.concat([p.reindex(columns=cols) for p in parts], ignore_index=True)
    c["t0_date"], c["resolved_at"] = fam._date(c.t0_date), fam._date(c.resolved_at)
    c["low"], c["high"], c["extractor_tier"] = fam._num(c.low), fam._num(c.high), fam._num(c.extractor_tier)
    c["y"] = c.verdict.map(fam.Y_OF).astype(int)
    return c, counts


def heldout_table(c: pd.DataFrame, cutoff, start=fam.DEV_END, after=None) -> tuple[pd.DataFrame, dict]:
    """`families.resolve_claims` for held-out rows: t0 on or after `start`, an outcome after t0; one family per proposition; first
    issues by key, keys with conflicting outcomes dropped; `eval_group` scored (outcome on or before `cutoff`) or after_cutoff, and
    before_window when `after` is set (outcome on or before it: an earlier protocol's claims, counted and not scored, ADR-0036)."""
    counts: dict = {}
    rank = {f: i for i, f in enumerate(fam.FAMILIES)}
    bad = (c.t0_date < start) | c.resolved_at.isna() | (c.resolved_at <= c.t0_date)
    counts["dropped_no_outcome_after_t0"] = {f: int((bad & (c.family == f)).sum()) for f in fam.FAMILIES}
    c = c[~bad].copy()
    c["rank"] = c.family.map(rank)
    c = c.sort_values(["proposition_id", "rank"], kind="mergesort")
    counts["propositions_in_more_than_one_family"] = int(c.proposition_id.duplicated().sum())
    c = c.drop_duplicates("proposition_id", keep="first")
    c["key"] = None
    for f, cols in fam.KEYS.items():
        m = c.family == f
        if m.any():
            c.loc[m, "key"] = (f + "|" + fam._key(c[m], cols)).to_numpy()
    conflict = c.groupby("key").y.transform("nunique") > 1
    counts["conflicting_keys"] = {f: int(c[conflict & (c.family == f)].key.nunique()) for f in fam.FAMILIES}
    c = c[~conflict].sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort")
    T = c.drop_duplicates("key", keep="first").drop(columns=["rank"])
    T = T.sort_values(["t0_date", "cik", "proposition_id"], kind="mergesort").reset_index(drop=True)
    T["eval_group"] = np.where(T.resolved_at <= pd.Timestamp(cutoff), "scored", "after_cutoff")
    if after not in (None, ""):
        T.loc[T.resolved_at <= pd.Timestamp(after), "eval_group"] = "before_window"
    counts["mentions_collapsed"] = int(len(c) - len(T))
    counts["claims"] = {g: {f: int(((T.eval_group == g) & (T.family == f)).sum()) for f in fam.FAMILIES}
                        for g in GROUPS if g != "before_window" or after not in (None, "")}
    return T, counts


def probabilities(T: pd.DataFrame, S: State) -> pd.DataFrame:
    """The served bundle's probability at t0 for each claim of `T` (as `families.predict_live`): features with the development claims
    as history only, then each group's model and calibration; the base rate where the bundle could not fit a family."""
    L = T.drop(columns=["y", "verdict", "eval_group", "key"], errors="ignore").copy()
    L["resolved_at"] = pd.NaT                               # the outcome is never an input: the track record comes from `history`
    X = fam.features(L, S.dim, S.fin if S.B["features"]["xbrl_features"] else None, history=S.history)
    nums = S.B["features"]["numeric"]
    X["p_raw"], X["p_fulfilled"], X["fit"] = np.nan, np.nan, None
    for g, entry in S.B["groups"].items():
        rows = X.index if g == "pooled" else X.index[X.family == g]
        if not len(rows):
            continue
        m = fam.load_group(S.bundle_dir, entry, nums, None, S.large)
        X.loc[rows, "p_raw"] = fam.platt_apply(m.predict(X.loc[rows]), None)
        if "calibration" in entry:
            X.loc[rows, "p_fulfilled"] = fam.calibration_apply(entry["calibration"], X.loc[rows, "p_raw"].to_numpy(float),
                                                               X.loc[rows, "family"], entry["calibration_map"])
        else:
            X.loc[rows, "p_fulfilled"] = fam.platt_apply(X.loc[rows, "p_raw"].to_numpy(float), entry["platt"])
        X.loc[rows, "fit"] = entry["kind"]
    fams = S.B["families"]
    base = X.family.map({f: v["base_rate"] for f, v in fams.items()}).astype(float)
    b0 = X.p_fulfilled.isna()
    X.loc[b0, "p_fulfilled"], X.loc[b0, "fit"] = base[b0], "b0"
    out = T.copy()
    out["p_raw"], out["p_fulfilled"], out["fit"] = X.p_raw.to_numpy(float), X.p_fulfilled.to_numpy(float), X.fit.to_numpy()
    out["base_rate"] = base.to_numpy(float)
    out["shown_in_api"] = out.family.map({f: bool(v["shown"]) for f, v in fams.items()}).astype(bool) & out.fit.ne("b0")
    if out.p_fulfilled.isna().any() or not out.p_fulfilled.between(0, 1).all():
        raise AssertionError("a held-out claim has no probability in [0, 1]")
    return out


def block(P: pd.DataFrame, n_boot: int = N_BOOT, seed: int = BOOT_SEED) -> dict:
    """Metrics of one set of scored claims: the model and B0, and model - B0 with a company-clustered 95% interval."""
    y = P.y.to_numpy(float)
    res = {"n": int(len(P)), "companies": int(P.cik.nunique()), "share_fulfilled": float(y.mean()) if len(P) else None}
    if len(P) == 0:
        return res
    br = {m: (P[c].to_numpy(float) - y) ** 2 for m, c in (("model", "p_fulfilled"), ("b0", "base_rate"))}
    ci = fam.cluster_cis(P.cik.to_numpy(), {"model_minus_b0": br["model"] - br["b0"]}, n_boot, seed)
    for m, c in (("model", "p_fulfilled"), ("b0", "base_rate")):
        p = P[c].to_numpy(float)
        ece, _ = predictor.reliability(p, y, fam.BINS)
        res[m] = {"brier": float(br[m].mean()), "ece": ece, "auc": fam.auc(y.astype(int), p) if len(set(y)) > 1 else None,
                  "murphy": fam.murphy(p, y)}
    res["model_minus_b0 [mean, 95% low, high]"] = ci["model_minus_b0"]
    return fam._r(res)


def metrics(D: pd.DataFrame, n_boot: int = N_BOOT, seed: int = BOOT_SEED) -> dict:
    S = D[D.eval_group == "scored"]
    out = {"pooled": block(S, n_boot, seed), "by_family": {f: block(S[S.family == f], n_boot, seed) for f in fam.FAMILIES}}
    out["claims_by_group_and_family"] = {g: {f: int(((D.eval_group == g) & (D.family == f)).sum()) for f in fam.FAMILIES}
                                         for g in GROUPS if g != "before_window" or (D.eval_group == g).any()}
    out["fit_by_family"] = {f: sorted(set(D.loc[D.family == f, "fit"].astype(str))) for f in fam.FAMILIES if (D.family == f).any()}
    return out


def score_rows(rows: pd.DataFrame, S: State, cutoff, start=fam.DEV_END, n_boot: int = N_BOOT, after=None) -> dict:
    c, cnt = heldout_candidates(rows, S.ev, S.runs)
    T, cnt2 = heldout_table(c, cutoff, start, after)
    D = probabilities(T, S)
    tab = D.reindex(columns=TABLE_COLUMNS).sort_values(["t0_date", "proposition_id"]).reset_index(drop=True)
    return {"metrics": {**metrics(D, n_boot), "construction": {**cnt, **cnt2}}, "tables": {"predictions": tab}}


def score(rows: pd.DataFrame, ctx: heldout.Context, *, n_boot: int = N_BOOT) -> dict:
    return score_rows(rows, ctx.prepared, ctx.protocol["outcome_cutoff"], fam.DEV_END, n_boot, ctx.protocol.get("outcome_after"))


SCORERS = {"families_bundle": heldout.Scorer(columns=None, score=score, preflight=prepare)}


def rehearse(protocol: str | Path, candidate: str, labels: str | Path, candidate_dir: str | Path, out: str | Path, years: int = 1,
             n_boot: int = 200) -> dict:
    """A rehearsal on development rows only (no held-out row): the rows issued in 2024, every date moved forward by `years`, scored as
    if held out, so that every step of `score` runs before the one held-out attempt. The numbers mean nothing (the context holds these
    claims' outcomes); only that it runs, and the counts, are of use."""
    from src.resolve import split
    log_before = predictor.heldout_log_lines()
    import yaml
    P = yaml.safe_load(Path(protocol).read_text())
    cand = P["candidates"][candidate]
    ctx = heldout.Context(P, candidate, cand, Path(candidate_dir), Path(labels))
    S = prepare(ctx)["state"]
    rows = split.read_split(labels, "development")
    rows = rows[pd.to_datetime(rows.t0_date) >= pd.Timestamp(2024, 1, 1)].copy()
    for col in ("t0_date", "resolved_at", "dir_resolved_at"):
        rows[col] = pd.to_datetime(rows[col], errors="coerce") + pd.DateOffset(years=years)
    res = score_rows(rows, S, P["outcome_cutoff"], fam.DEV_END, n_boot)
    if predictor.heldout_log_lines() != log_before:
        raise AssertionError("the held-out access log changed during the rehearsal")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rehearsal.json").write_text(json.dumps(res["metrics"], indent=1, default=str) + "\n")
    return res["metrics"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="rehearse the families_bundle scorer on development rows (no held-out row)")
    ap.add_argument("--protocol", required=True)
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--candidate-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    m = rehearse(a.protocol, a.candidate, a.labels, a.candidate_dir, a.out)
    print(json.dumps({"pooled": m["pooled"].get("n"), "claims": m["claims_by_group_and_family"], "fit": m["fit_by_family"]}, indent=1))
