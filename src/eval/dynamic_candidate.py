"""M4-02.6/.7: the held-out scorer of a frozen dynamic probability, group B of the M4-01 protocol (M4-11): B2p (`tpfnt_dyn_xg`, SEC
filings only), with B0 (the development base rate by claim kind) and B1 (the frozen group A model, at t0) on the same snapshots.
`src/eval/heldout.py` calls it; nothing here reads held-out rows by itself.

Candidate directory (every file it uses is pinned with its sha256 under the candidate's `artifacts`; `heldout preflight` prints them):
  bundle/bundle.json, bundle/context.parquet, bundle/run.json   the frozen bundle as `python -m src.predict.freeze fit --out` writes it
  reference/run.json, reference/model/...                       optional: the frozen group A candidate (A0), scored at t0 as B1

Inputs: the processed run and the extraction records that bundle/run.json names (paths relative to the repository root, or the
candidate's `inputs` in the protocol: `processed_dir`, `records` globs), checked against its sha256 (labels, filings, fin_periods,
dim_company, every record file). `features.build` also reads filing_context and sentences, which freeze.py does not record: their
sha256 come from reference/run.json when the reference was trained on the same processed run (its preflight checks them), else from the
candidate's `inputs.processed_sha256` in the protocol.

B2 (`tpfnt_dyn_xg_px_cons`) is refused, as `src/predict/serve.py` refuses it: its held-out snapshots need I/B/E/S statistics from the
held-out period, which `consensus.load_ibes` rejects by design, and CRSP returns after 2026-09-30, and no loader for either exists for the
final evaluation.

Scoring, as group B was scored on development (M4-01 protocol sections 2, 4, 5 and 6 item 7; `src/predict/groupb.py`):
  claims     the scored held-out claims of `candidates.heldout_claims` (one per guidance, numeric revenue level / yoy_pct, a claim that
             cannot be built excluded and listed); a withdrawn claim counts as not fulfilled (ADR-0035 item 2). As on development
             (`dynamic.drop_without_release`), a withdrawn claim with neither an earnings release nor a reported value is left out and
             counted.
  snapshots  t0 and 90, 30 and 7 days before the claim's release (`dynamic.calendar`: the earnings 8-K after the period end and before
             the XBRL report, else the XBRL report; a withdrawn claim's release is placed by its reported value's date and its snapshots
             end at the withdrawal, so at each point only the claims still open are scored).
  features   `features.build` with group B's development claims (`withdrawn="not_fulfilled"`) as the track-record history, then
             `dynamic.build` and `xguide.block`. Mentions (`dynamic.mention_table`) are every development and held-out row's guidance:
             identity, bounds and acceptance date, never a verdict or a realized value, so a snapshot sees the guidance public by its
             date. Every block's known date must be on or before its snapshot (`dynamic.check_point_in_time`, `xguide.block`), and
             `VERIFY` snapshots' guidance blocks are recomputed from data truncated at tau.
  model      `freeze.Frozen.load` (TabPFN refitted on the saved context, nothing else stored): issue year 2025 from the 2025 context
             (development claims resolved before 2024-01-01), 2026 and later from the 2026 context (every development claim).
  baselines  B0 the base rate by claim kind (full year, single quarter) of the development claims the context year's fold may use, as
             `points.run`'s `p_base`; B1 the reference model's p at t0 from group A's features (history built with its own withdrawn
             handling), on the claims it scores (not `insufficient_support`).
  metrics    per point, `scoring.evaluate` on one row per open claim: Brier with the Murphy decomposition, ECE and the reliability
             table, B2p minus B0 (and at t0 minus B1) with company-clustered 95% intervals, by quantity, issue year and the three ADR-0020
             columns, plus by claim kind; the mean Brier over the four points.

Rehearsal without a held-out read (`python -m src.eval.dynamic_candidate rehearse ...`): development claims issued in one year go
through the same builder (`snapshot_table`) and are compared with `points.development_tables`, the development path the bundle was
fitted on; then the bundle's 2025 context predicts them (leak free: it holds only claims resolved before 2024-01-01).
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.predict import data, dataset, dynamic, features, freeze, points, predictor, xguide
from src.resolve import split

from . import candidates, heldout, scoring

BUNDLE = "bundle/"
BUNDLE_FILES = ("bundle.json", "context.parquet", "run.json")
RECORDED = ("filings.parquet", "fin_periods.parquet", "dim_company.parquet")   # freeze.py records these processed tables' sha256
UNRECORDED = ("filing_context.parquet", "sentences.parquet")                   # read by features.build, not recorded by freeze.py
WITHDRAWN = "not_fulfilled"           # group B's handling (M4-01 protocol section 2); the bundle must have been fitted with it
MENTION_COLUMNS = ["proposition_id", "cik", "metric_family", "target_label", "quantity", "op", "guided_low", "guided_high", "t0_date"]
COLUMNS = sorted(set(candidates.COLUMNS) | set(data.WITHDRAWAL_COLUMNS))
POINTS = points.POINTS
VERIFY = 200                          # snapshots whose guidance block is recomputed from truncated data (points.development_tables)
FACTORY = None                        # the TabPFN classifier factory (None: the real one); offline tests set a stub
NAME = "b2p"                          # the scored model's column prefix in the per-claim frames


# ---- preflight: bundle, inputs, development claims ---------------------------------------------------------------------------------

@dataclass
class Bundle:
    meta: dict
    run: dict
    model: str
    processed_dir: Path
    records: list[Path]
    record: dict = field(default_factory=dict)


def frozen_bundle(ctx: heldout.Context) -> Bundle:
    """The pinned bundle under bundle/, checked against its run record and the protocol, with its verified inputs."""
    if ctx.candidate_dir is None:
        raise heldout.Refused("a dynamic_model candidate needs --candidate-dir")
    for f in BUNDLE_FILES:
        candidates._pinned(ctx, BUNDLE + f)
    d = ctx.candidate_dir / "bundle"
    extra = sorted(p.name for p in d.iterdir() if p.name not in BUNDLE_FILES)
    if extra:
        raise heldout.Refused(f"unexpected files in bundle/: {extra}")
    meta, run = json.loads((d / "bundle.json").read_text()), json.loads((d / "run.json").read_text())
    model = meta.get("model")
    if model not in points.M411:
        raise heldout.Refused(f"bundle.json: {model!r} is not an M4-11.4 candidate")
    if run.get("model") != model:
        raise heldout.Refused(f"bundle/run.json fitted {run.get('model')!r}, bundle.json holds {model!r}")
    if heldout.sha256(d / "context.parquet") != meta.get("context_sha256"):
        raise heldout.Refused("bundle/context.parquet differs from the sha256 bundle.json recorded")
    licensed = sorted(set(points.M411[model]) & set(points.LICENSED))
    if licensed:
        raise heldout.Refused(f"{model} needs the licensed blocks {licensed}: their held-out inputs (I/B/E/S statistics from 2025, CRSP "
                              "after 2026-09-30) have no loader for the final evaluation; only B2p is scored here")
    if run.get("withdrawn") != WITHDRAWN:
        raise heldout.Refused(f"bundle/run.json: withdrawn {run.get('withdrawn')!r}; group B's bundles are fitted with {WITHDRAWN!r}")
    sha, inp = run.get("inputs_sha256") or {}, run.get("inputs") or {}
    P = ctx.protocol
    if sha.get("labels") != P["labels"]["sha256"]:
        raise heldout.Refused(f"bundle/run.json: fitted on labels with sha256 {sha.get('labels')}, the protocol freezes "
                              f"{P['labels']['sha256']} ({P['labels'].get('label_run_id')})")
    repo, over = ctx.repo or Path.cwd(), ctx.candidate.get("inputs") or {}
    pdir = candidates._path(repo, over.get("processed_dir") or inp.get("processed_dir") or "")
    miss = [f for f in RECORDED if not sha.get(f)]
    if miss:
        raise heldout.Refused(f"bundle/run.json records no sha256 for {miss}")
    candidates._verify({pdir / f: sha[f] for f in RECORDED}, "processed run")
    records = candidates.verified_records(repo, over, sha.get("records") or {}, "bundle/run.json")
    record = {"model": model, "protocol_id": {v: k for k, v in freeze.SERVED.items()}.get(model, model),
              "context_years": meta.get("years"), "points": meta.get("points"), "seed": meta.get("seed"), "stable": meta.get("stable"),
              "context_rows": meta.get("context_rows"), "context_sha256": meta.get("context_sha256"),
              "code_commit": run.get("code_commit"), "uncommitted_changes_in_src": run.get("uncommitted_changes_in_src"),
              "tabpfn": run.get("tabpfn"), "withdrawn": run.get("withdrawn"), "processed_dir": str(pdir),
              "records": [str(r) for r in records]}
    return Bundle(meta, run, model, pdir, records, record)


def verify_unrecorded(ctx: heldout.Context, B: Bundle, ref) -> dict[str, str]:
    """The sha256 of the processed tables freeze.py does not record, from the protocol or the reference's checked run record."""
    want = dict(((ctx.candidate.get("inputs") or {}).get("processed_sha256") or {}))
    if ref is not None and ref.processed_dir.resolve() == B.processed_dir.resolve():
        for f, h in ((ref.run.get("inputs") or {}).get("processed_sha256") or {}).items():
            if want.setdefault(f, h) != h:
                raise heldout.Refused(f"inputs.processed_sha256 gives {f} another sha256 than reference/run.json")
    miss = [f for f in UNRECORDED if not want.get(f)]
    if miss:
        got = {f: heldout.sha256(B.processed_dir / f) for f in miss if (B.processed_dir / f).is_file()}
        raise heldout.Refused(f"no sha256 for {miss}: add a reference/ trained on the same processed run, or list them under "
                              f"candidates.{ctx.candidate_id}.inputs.processed_sha256 (here: {got})")
    candidates._verify({B.processed_dir / f: want[f] for f in UNRECORDED}, "processed run")
    return {f: want[f] for f in UNRECORDED}


def processed_tables(pdir: Path) -> dict:
    """What the snapshots need from the processed run: company dimension, first-reported quarters, earnings release dates, SIC."""
    filings = pd.read_parquet(pdir / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis",
                                                                 "t0_date"])
    dim = pd.read_parquet(pdir / "dim_company.parquet")
    return {"dim": dim, "Q": dynamic.quarters(pd.read_parquet(pdir / "fin_periods.parquet")), "rel": dynamic.release_dates(filings),
            "sic2": dict(zip(dim.cik, dim.sic2))}


def kind(claims: pd.DataFrame) -> pd.Series:
    """True for a full-year claim, as `features.claim`'s `target_is_fy`."""
    return ~claims.target_label.str.contains("Q")


def base_rates(dev: pd.DataFrame, tables: dict, years) -> tuple[dict, dict]:
    """B0 per context year and claim kind: the share fulfilled among the development claims the year's fold may use (train and
    calibration of `dataset.folds`), after the claims without a release date are left out, as `points.run`'s `p_base`."""
    cal = dynamic.calendar(dev, tables["dim"], tables["rel"])
    kept, _, n = dynamic.drop_without_release(dev, cal)
    rates, record = {}, {"left_out_without_release": n}
    for y in years:
        f = dataset.folds(kept, years=(int(y),))[int(y)]
        known = kept[f["train"] | f["calib"]]
        r = known.groupby(kind(known)).fulfilled.mean()
        rates[int(y)] = {bool(k): float(v) for k, v in r.items()}
        record[str(int(y))] = {"full_year": round(rates[int(y)].get(True, math.nan), 6),
                               "single_quarter": round(rates[int(y)].get(False, math.nan), 6), "n": int(len(known))}
    return rates, record


def one_openmp_thread() -> str | None:
    """LightGBM (B1) and torch (TabPFN) each load their own OpenMP runtime (libomp) on macOS. In one process with more than one OpenMP
    thread, torch then deadlocks after LightGBM ran, and the process crashes when LightGBM runs after torch (probed on 2026-11-23,
    docs/worklog/juyuanjuyuan/1123.md); with one thread both run. Set before either runtime starts (the scorer's preflight is the first
    to use them). Returns the previous value."""
    prev = os.environ.get("OMP_NUM_THREADS")
    os.environ["OMP_NUM_THREADS"] = "1"
    return prev


def preflight(ctx: heldout.Context) -> dict:
    """Everything that needs no held-out row: the bundle and its inputs, the reference (B1), group B's development claims (history and
    B0) and the development mentions, and the frozen model loaded (TabPFN refitted on the context), so a missing library or weight file
    is refused before the attempt is reserved."""
    B = frozen_bundle(ctx)
    has_ref = ctx.candidate_dir is not None and (ctx.candidate_dir / "reference").exists()
    omp_before = one_openmp_thread() if has_ref else os.environ.get("OMP_NUM_THREADS")
    ref = candidates.frozen_model(ctx, "reference/") if has_ref else None
    if ref is not None and (ref.processed_dir.resolve(), sorted(p.resolve() for p in ref.records)) != \
            (B.processed_dir.resolve(), sorted(p.resolve() for p in B.records)):
        raise heldout.Refused("reference/ was trained on other inputs than the bundle: they are not compared on the same claims")
    unrec = verify_unrecorded(ctx, B, ref)
    log = split.ACCESS_LOG
    before = sum(1 for _ in open(log)) if log.exists() else 0
    dev_b, dcounts, _, drows = dataset.development_claims(str(ctx.labels), [str(r) for r in B.records], WITHDRAWN)
    dev_b = dev_b[dev_b.metric_family == dynamic.METRIC_FAMILY].reset_index(drop=True)
    dev_a = None
    if ref is not None:
        dev_a = dataset.development_claims(str(ctx.labels), [str(r) for r in ref.records], ref.record["withdrawn_handling"])[0]
    if (sum(1 for _ in open(log)) if log.exists() else 0) != before:
        raise AssertionError("the development read wrote to the held-out access log")
    tables = processed_tables(B.processed_dir)
    b0, b0_record = base_rates(dev_b, tables, B.meta["years"])
    t = time.time()
    frozen = freeze.Frozen.load(ctx.candidate_dir / "bundle", factory=FACTORY)
    record = {"bundle": B.record, "reference": ref.record if ref else None, "processed_sha256_not_in_bundle": unrec,
              "development": {"withdrawn_handling": WITHDRAWN, "revenue_claims": int(len(dev_b)),
                              "withdrawn_claims": int(dev_b.withdrawn.sum()), "mention_rows": int(len(drows)), "counts": dcounts},
              "b0": b0_record, "context_fits": frozen.counts(), "load_seconds": round(time.time() - t, 1),
              "verify_snapshots": VERIFY,
              "openmp": {"OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"), "before": omp_before,
                         "why": "one thread when LightGBM (B1) and torch (TabPFN) share the process (one_openmp_thread)"}}
    state = {"bundle": B, "reference": ref, "frozen": frozen, "dev_b": dev_b, "dev_a": dev_a,
             "dev_mentions": drows[MENTION_COLUMNS].copy(), "tables": tables, "b0": b0}
    return {"record": record, "state": state}


# ---- held-out snapshots ------------------------------------------------------------------------------------------------------------

def snapshot_table(claims: pd.DataFrame, recs: dict, mentions: pd.DataFrame, pdir: Path, history: pd.DataFrame, tables: dict,
                   qn: list[str], verify: int = VERIFY) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(claims with their t0 features, snapshots with group B's features, counts). `claims` need `reported_at` and `withdrawn`;
    `mentions` hold MENTION_COLUMNS only."""
    X = features.build(claims.reset_index(drop=True), recs, str(pdir), None, history=history)
    for c in predictor.known_cols(X):                    # the split is asserted by the caller (held-out in `score`)
        bad = pd.to_datetime(X[c]).notna() & (pd.to_datetime(X[c]) > X.t0_date)
        if bad.any():
            raise AssertionError(f"{c}: {int(bad.sum())} claims use information dated after t0, e.g. {X.loc[bad, 'proposition_id'].iloc[0]}")
    cal =dynamic.calendar(X, tables["dim"], tables["rel"])
    X, cal, n_norel = dynamic.drop_without_release(X, cal)
    D = dynamic.build(X, mentions, cal, tables["Q"], tables["sic2"], list(qn))
    G = xguide.block(D, X, cal, mentions, tables["Q"], tables["dim"], n_verify=verify)
    D = pd.concat([D, G.drop(columns="xguide_known")], axis=1)
    counts = {"claims": int(len(X)), "withdrawn_without_release": n_norel, "snapshots": int(len(D)),
              "release_basis": cal.release_basis.value_counts(dropna=False).to_dict()}
    return X, D, counts


def b1_at_t0(claims: pd.DataFrame, recs: dict, pdir: Path, ref, dev_a: pd.DataFrame) -> pd.Series:
    """proposition_id -> the reference model's p(fulfilled) at t0 (NaN where its calibration has insufficient support)."""
    Xa = features.build(claims.reset_index(drop=True), recs, str(pdir), str(ref.macro_dir) if ref.macro_dir else None, history=dev_a)
    candidates.check_point_in_time(Xa)
    _, src, p = candidates._predict(ref, Xa)
    return pd.Series(np.where(src == "insufficient_support", np.nan, p), index=Xa.proposition_id.to_numpy())


def per_claim(E: pd.DataFrame, X: pd.DataFrame) -> pd.DataFrame:
    """`scoring`'s per-claim frame of one point: identity, weight and outcome from the claims, no value metric."""
    C = X.loc[E.i.to_numpy()].reset_index(drop=True)
    d = candidates.frame(C, False)
    d["value_ok"] = False
    d["kind"] = np.where(C.target_is_fy.astype(bool), "full_year", "single_quarter")
    d[f"{NAME}.p"] = E.p.to_numpy()
    d["b0.p"] = E.b0.to_numpy()
    if "b1" in E:
        d["b1.p"] = E.b1.to_numpy()
    return d


def evaluate(E: pd.DataFrame, X: pd.DataFrame, n_boot: int = scoring.N_BOOT) -> dict:
    """Per point: `scoring.evaluate` and the claim-kind cells; the mean Brier over the points with snapshots."""
    out: dict = {"points": {}}
    for pt in POINTS:
        s = E[E.point == pt]
        if s.empty:
            out["points"][pt] = {"n": 0}
            continue
        d = per_claim(s, X)
        pairs = [(NAME, "b0", "brier")] + ([(NAME, "b1", "brier")] if "b1.p" in d and d["b1.p"].notna().any() else [])
        r = scoring.evaluate(d.drop(columns="kind"), pairs, n_boot=n_boot)
        r["by_claim_kind"] = {k: scoring.cell(g.drop(columns="kind"), pairs, n_boot=n_boot) for k, g in d.groupby("kind", sort=True)}
        if "b1.p" in d:
            r["b1_claims"] = int(d["b1.p"].notna().sum())
        out["points"][pt] = r
    briers = {m: [out["points"][pt]["pooled"].get(f"{m}.brier", [None])[0] for pt in POINTS if "pooled" in out["points"][pt]]
              for m in (NAME, "b0")}
    out["mean_brier_over_points"] = {m: (round(float(np.mean(v)), 4) if v and None not in v else None) for m, v in briers.items()}
    return out


def score(rows: pd.DataFrame, ctx: heldout.Context, *, n_boot: int = scoring.N_BOOT) -> dict:
    S = ctx.prepared
    B, fz, ref = S["bundle"], S["frozen"], S["reference"]
    H, counts, recs, excluded, _ = candidates.heldout_claims(rows[rows.eval_group == "scored"], B.records)
    if (H.metric_family != dynamic.METRIC_FAMILY).any():
        raise AssertionError("a scored claim outside the revenue family reached group B")
    H = H.copy()
    rw = pd.to_datetime(H["resolved_at_without_withdrawal"]) if "resolved_at_without_withdrawal" in H else pd.Series(pd.NaT, index=H.index)
    H["reported_at"] = H.resolved_at.where(~H.withdrawn, rw)
    mentions = pd.concat([S["dev_mentions"], rows[MENTION_COLUMNS]], ignore_index=True)
    X, D, scounts = snapshot_table(H, recs, mentions, B.processed_dir, S["dev_b"], S["tables"], list(B.meta["qn"]))
    if not (X.t0_date >= pd.Timestamp(data.DEV_END)).all():
        raise AssertionError("a development claim reached the held-out snapshots")
    E = D[D.point.isin(POINTS)].reset_index(drop=True)
    E["p"] = fz.predict(E)
    years = fz.context_year(E.year.to_numpy())
    E["b0"] = [S["b0"][int(y)][bool(k)] for y, k in zip(years, E.target_is_fy.astype(bool))]
    E["context_year"] = years
    if ref is not None:
        b1 = b1_at_t0(H, recs, B.processed_dir, ref, S["dev_a"])
        E["b1"] = np.where(E.point == "t0", E.proposition_id.map(b1).to_numpy(float), np.nan)
    if E.p.isna().any():
        raise AssertionError("a snapshot without a prediction")
    counts.update(scounts)
    counts["mention_rows"] = {"development": int(len(S["dev_mentions"])), "heldout": int(len(rows))}
    counts["claims_by_point"] = {pt: int((E.point == pt).sum()) for pt in POINTS}
    counts["withdrawn_by_point"] = {pt: int(((E.point == pt) & E.i.map(X.withdrawn).astype(bool)).sum()) for pt in POINTS}
    counts["claims_by_context_year"] = {str(int(y)): int(n) for y, n in
                                        pd.Series(fz.context_year(X.year.to_numpy())).value_counts().sort_index().items()}
    metrics = {"counts": counts, "model": B.model, **evaluate(E, X, n_boot)}
    keep = ["proposition_id", "cik", "point", "tau", "days_to_release", "year", "context_year", "target_is_fy", "quantity", "fulfilled",
            "p", "b0"] + (["b1"] if "b1" in E else [])
    table = E[keep].copy()
    table["withdrawn"] = E.i.map(X.withdrawn).astype(bool).to_numpy()
    table["company_group"] = E.i.map(X.company_group).to_numpy()
    return {"metrics": metrics, "tables": {"snapshots": table, "excluded": excluded}}


SCORERS = {
    "dynamic_model": heldout.Scorer(columns=COLUMNS, score=score, preflight=preflight),
}


# ---- rehearsal on development (no held-out read) -----------------------------------------------------------------------------------

def rehearse(labels: str, bundle_dir: str, processed_dir: str, records: list[str], year: int = 2024, n_boot: int = scoring.N_BOOT,
             verify: int = VERIFY) -> dict:
    """Development claims issued in `year` through the held-out builder, compared with `points.development_tables` on the same claims;
    then predicted by the bundle's 2025 context (claims resolved before 2024-01-01: leak free for a year from 2024) against B0 of
    `year`'s fold. Reads the development split only."""
    log_before = predictor.heldout_log_lines()
    recs_paths = sorted(p for g in records for p in glob.glob(g))
    pdir = Path(processed_dir)
    t = time.time()
    tb = points.development_tables(labels, processed_dir, recs_paths, None, None, xg=True, xguide_verify=verify, withdrawn=WITHDRAWN)
    t_dev = time.time() - t
    dev, _, drecs, drows = dataset.development_claims(labels, recs_paths, WITHDRAWN)
    dev = dev[dev.metric_family == dynamic.METRIC_FAMILY].reset_index(drop=True)
    tables = processed_tables(pdir)
    meta = json.loads((Path(bundle_dir) / "bundle.json").read_text())
    H = dev[dev.year == year]
    t = time.time()
    X, Dm, counts = snapshot_table(H, drecs, drows[MENTION_COLUMNS], pdir, dev, tables, list(meta["qn"]), verify)
    t_mine = time.time() - t

    # the same claims and points in the development path's table, matched by (proposition_id, tau)
    fz = freeze.Frozen.load(bundle_dir, factory=FACTORY)
    cols = fz.columns
    ref = tb["D"][tb["D"].proposition_id.isin(set(H.proposition_id))]
    key = ["proposition_id", "tau"]
    A = Dm.set_index(key).sort_index()
    R = ref.set_index(key).sort_index()
    same_rows = A.index.equals(R.index)
    diff = {}
    if same_rows:
        for c in cols + ["point", "days_to_release", "fulfilled", "withdrawn"]:
            a, r = A[c], R[c]
            if a.dtype.kind in "fiub" and r.dtype.kind in "fiub":
                both_nan = a.isna() & r.isna()
                d = (a.astype(float) - r.astype(float)).abs().where(~both_nan, 0.0)
                diff[c] = float(d.fillna(np.inf).max()) if len(d) else 0.0
            else:                                          # None and NaN are both "no point" (weekly snapshots)
                both_null = a.isna().to_numpy() & r.isna().to_numpy()
                diff[c] = int(((a.astype(str).to_numpy() != r.astype(str).to_numpy()) & ~both_null).sum())
    differing = {c: v for c, v in diff.items() if v not in (0, 0.0)}

    E = Dm[Dm.point.isin(POINTS)].reset_index(drop=True)
    E["p"] = fz.predict(E.assign(year=min(fz.years)))
    rates, b0_record = base_rates(dev, tables, (year,))
    E["b0"] = [rates[year][bool(k)] for k in E.target_is_fy.astype(bool)]
    out = {"what": f"development claims issued in {year} through src/eval/dynamic_candidate.snapshot_table, compared with "
                   "points.development_tables; predicted by the bundle's 2025 context; B0 of the year's fold",
           "labels_sha256": predictor.sha256(labels), "bundle": {"model": meta["model"], "context_sha256": meta["context_sha256"]},
           "counts": {**counts, "development_path_snapshots_of_these_claims": int(len(ref))},
           "same_snapshot_rows": bool(same_rows), "columns_compared": len(diff), "columns_differing": differing,
           "b0": b0_record, **evaluate(E, X, n_boot),
           "seconds": {"development_tables": round(t_dev, 1), "held-out builder": round(t_mine, 1)}, **predictor.git_state()}
    out["heldout_access_log_lines"] = {"before": log_before, "after": predictor.heldout_log_lines()}
    if out["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the rehearsal")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="src.eval.dynamic_candidate", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rehearse", help="the held-out builder on development claims of one year (no held-out read)")
    r.add_argument("--labels", required=True)
    r.add_argument("--bundle", required=True, help="a frozen bundle directory (bundle.json, context.parquet)")
    r.add_argument("--processed-dir", required=True)
    r.add_argument("--records", nargs="+", required=True)
    r.add_argument("--year", type=int, default=2024)
    r.add_argument("--bootstrap", type=int, default=scoring.N_BOOT)
    r.add_argument("--threads", type=int, default=4, help="torch threads")
    r.add_argument("--out", required=True, help="a directory for rehearsal.json (aggregates only)")
    a = ap.parse_args(argv)
    import torch
    torch.set_num_threads(a.threads)
    res = rehearse(a.labels, a.bundle, a.processed_dir, a.records, a.year, a.bootstrap)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rehearsal.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ("counts", "same_snapshot_rows", "columns_differing", "mean_brier_over_points")}, indent=1,
                     default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
