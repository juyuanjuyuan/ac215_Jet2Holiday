"""M4-02.6/.7/.8: the held-out scorer of a frozen t0 value model (group A of the M4-01 protocol: the frozen candidate, and A0 when it is
not the frozen candidate; ADR-0028), with the baselines B1-B4 and the early gpt-oss-120b score (ADR-0015) on the same claims.
`src/eval/heldout.py` calls it; nothing here reads held-out rows by itself.

Candidate directory (`--candidate-dir`; every file it uses is listed with its sha256 under the candidate's `artifacts` in the protocol,
which `python -m src.eval.heldout preflight` prints):
  run.json                       the training run's record written by `src/predict/predictor.py` (label run and sha256, input sha256,
                                 feature variant)
  model/                         the final model: q0.05.txt ... q0.95.txt, prep.json, config.json, calibration.json
  reference/run.json, reference/model/...    optional: A0, when the candidate is not A0 (paired pinball, protocol section 5)
  llm/*.json                     optional: the ADR-0015 responses as `src/predict/llm.py` wrote them (M4-02.8)

The inputs run.json names (the processed run's four tables, the extraction records, the macro workbooks of `base+macro`) are read at
their recorded paths relative to the repository root, or at the candidate's `inputs` in the protocol (`processed_dir`, `records` globs,
`macro_dir`), and must match run.json's sha256. All of this is checked in the preflight, before the attempt is reserved.

Scoring, in the order of protocol sections 3-6:
  claims     the scored held-out rows (`eval_group == "scored"`), one claim per guidance (its first issue, as `data.build_claims`), numeric
             revenue `level` / `yoy_pct` claims with numeric bounds; target and threshold as `dataset.development_claims`. Unlike the
             development path, which raises, a claim that cannot be built (no extraction record, stored bounds that differ from the
             record's, a threshold that does not reproduce the verdict, an implausible level) is excluded with its reason and listed, so
             a data problem cannot end the one attempt without a result.
  features   `features.build` of the frozen code with the development claims as the track-record history, so no held-out outcome enters
             a feature; every `known_*` date must be on or before t0 (a violation stops the run: no number from a leaking feature).
             The development claims are built with the training run's withdrawn handling (run.json `withdrawn.handling`; A0 of
             M4-01: `reported_value`, decision D-2 as changed), so the track record counts withdrawn claims as it did in training;
             B2 and B4 use the same claims (B4: the claims with a value target).
  model      the frozen model and calibration from the candidate directory (no refit); p read off at the threshold.
  baselines  B1 always fulfilled; B2 the development base rate the final fold may use (`dataset.folds(..., years=(2025,))`, as the
             base rate the product shows); B3 the guidance midpoint; B4 the prior surprise from development claims of the company and
             kind resolved before t0, the midpoint with fewer than `baselines.MIN_HISTORY` of them.
  LLM        the responses of `llm/`, matched to the claim of the mention they answered; reported on the common set with the candidate
             and on its full set (every scored claim it answered), separately (protocol section 8).
  withdrawn  counts as not fulfilled in every probability metric (ADR-0035 item 2); in the value metrics only if the protocol's
             `claims.withdrawn_in_value_metrics` is true (M4-01 decision D-2: true since it changed on 2026-11-21).
"""
from __future__ import annotations

import glob
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.predict import baselines, data, dataset, features, models
from src.resolve import split
from src.resolve.rule import point_tolerance, signed_bounds

from . import heldout, scoring

PROCESSED_FILES = ("dim_company.parquet", "fin_periods.parquet", "filing_context.parquet", "sentences.parquet")
MODEL_FILES = tuple(f"q{t:.2f}.txt" for t in models.QUANTILES) + ("prep.json", "config.json", "calibration.json")
DEFAULT_MACRO_DIR = "ingest_outputs/macro_rt"
COLUMNS = sorted(set(dataset.LABEL_COLUMNS) - set(heldout.KEY_COLUMNS))
VERDICTS = ("fulfilled", "not_fulfilled", "withdrawn")
QCOLS = [f"q{t:.2f}" for t in models.QUANTILES]


# ---- preflight: artifacts, inputs, model -------------------------------------------------------------------------------------------

@dataclass
class Frozen:
    """One frozen model with its verified inputs."""
    prefix: str
    run: dict
    model: models.QuantileModel
    calibration: dict
    processed_dir: Path
    records: list[Path]
    variant: str
    macro_dir: Path | None
    record: dict = field(default_factory=dict)


def _pinned(ctx: heldout.Context, rel: str) -> Path:
    """The candidate file `rel`, refused unless the protocol pins it (lists it with a sha256; `run` has checked the hash)."""
    if not (ctx.candidate.get("artifacts") or {}).get(rel):
        raise heldout.Refused(f"{rel} is used but not listed with a sha256 under candidates.{ctx.candidate_id}.artifacts")
    p = ctx.candidate_dir / rel
    if not p.is_file():
        raise heldout.Refused(f"{rel} not found in {ctx.candidate_dir}")
    return p


def _path(repo: Path, p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else repo / p


def _verify(files: dict[Path, str], what: str) -> None:
    for f, want in files.items():
        if not f.is_file():
            raise heldout.Refused(f"{what}: {f} not found")
        got = heldout.sha256(f)
        if got != want:
            raise heldout.Refused(f"{what}: {f} has sha256 {got}, the training run recorded {want}")


def verified_records(repo: Path, over: dict, rec_want: dict[str, str], what: str) -> list[Path]:
    """The extraction record files a training run recorded (`rec_want`: path -> sha256), at their recorded paths or, when the protocol's
    candidate `inputs.records` lists globs, at the files those match; refused unless the sha256 set is the training run's."""
    if not rec_want:
        raise heldout.Refused(f"{what} lists no extraction records")
    if over.get("records"):
        found = sorted({Path(p) for g in over["records"] for p in glob.glob(str(_path(repo, g)))})
        got = sorted(heldout.sha256(p) for p in found)
        if got != sorted(rec_want.values()):
            raise heldout.Refused(f"the records under inputs.records ({len(found)} files) do not have the sha256 set of {what} "
                                  f"({len(rec_want)} files)")
        return found
    records = [_path(repo, p) for p in rec_want]
    _verify(dict(zip(records, rec_want.values())), "extraction records")
    return records


def withdrawn_handling(run: dict) -> str:
    """How the training run treated withdrawn claims (`predictor --withdrawn`; runs before M4-01.2 record none: `drop`). The held-out
    features' track-record history, B2 and B4 use the development claims built the same way, so a feature means what it meant in
    training (`features.track` counts a withdrawn claim only when the claims hold it)."""
    h = (run.get("withdrawn") or {}).get("handling", "drop")
    if h not in data.WITHDRAWN_HANDLING:
        raise heldout.Refused(f"run.json: unknown withdrawn handling {h!r}")
    return h


def frozen_model(ctx: heldout.Context, prefix: str = "") -> Frozen:
    """Load and verify the model under `prefix` of the candidate directory, its run record and its inputs."""
    if ctx.candidate_dir is None:
        raise heldout.Refused("a quantile_model candidate needs --candidate-dir")
    run = json.loads(_pinned(ctx, f"{prefix}run.json").read_text())
    for f in MODEL_FILES:
        _pinned(ctx, f"{prefix}model/{f}")
    extra = sorted(str(p.relative_to(ctx.candidate_dir)) for p in (ctx.candidate_dir / f"{prefix}model").iterdir()
                   if p.name not in MODEL_FILES)
    if extra:
        raise heldout.Refused(f"unexpected files in {prefix}model/: {extra}")
    P, repo = ctx.protocol, ctx.repo or Path.cwd()
    inp = run.get("inputs") or {}
    if inp.get("labels_sha256") != heldout.training_sha256(P):
        raise heldout.Refused(f"{prefix}run.json: the model was trained on labels with sha256 {inp.get('labels_sha256')}, the protocol "
                              f"freezes {heldout.training_sha256(P)} ({(P.get('training_labels') or P['labels']).get('label_run_id')})")
    over = ctx.candidate.get("inputs") or {}
    pdir = _path(repo, over.get("processed_dir") or inp.get("processed_dir") or "")
    want = inp.get("processed_sha256") or {}
    if set(want) != set(PROCESSED_FILES):
        raise heldout.Refused(f"{prefix}run.json lists processed tables {sorted(want)}, expected {list(PROCESSED_FILES)}")
    _verify({pdir / n: h for n, h in want.items()}, "processed run")
    records = verified_records(repo, over, inp.get("records_sha256") or {}, f"{prefix}run.json")
    variant = (run.get("features") or {}).get("variant", "base")
    if variant not in features.VARIANTS:
        raise heldout.Refused(f"{prefix}run.json: unknown feature variant {variant!r}")
    macro_dir = None
    if variant == "base+macro":
        macro_dir = _path(repo, over.get("macro_dir") or DEFAULT_MACRO_DIR)
        _verify({macro_dir / n: h for n, h in (inp.get("macro_sha256") or {}).items()}, "macro workbooks")
    m = models.QuantileModel.load(ctx.candidate_dir / prefix / "model")
    cal = models.calibration_from_json(json.loads((ctx.candidate_dir / prefix / "model" / "calibration.json").read_text()))
    if not set(m.prep.nums) <= set(features.VARIANTS[variant]) or not set(m.prep.cats) <= set(features.CATEGORICAL):
        raise heldout.Refused(f"{prefix}model/prep.json uses features outside the {variant!r} variant")
    record = {"model_version": run.get("model_version"), "code_commit": run.get("code_commit"), "variant": variant,
              "withdrawn_handling": withdrawn_handling(run),
              "label_run_id": inp.get("label_run_id"), "processed_dir": str(pdir), "records": [str(r) for r in records],
              "macro_dir": str(macro_dir) if macro_dir else None, "calibration_groups": {g: s is not None for g, s in cal.items()}}
    return Frozen(prefix, run, m, cal, pdir, records, variant, macro_dir, record)


def load_llm(ctx: heldout.Context) -> dict[str, dict]:
    """claim_id -> {"p", "value", "valid"} of every pinned `llm/*.json` response (none when the directory is absent)."""
    if ctx.candidate_dir is None or not (ctx.candidate_dir / "llm").is_dir():
        return {}
    out = {}
    for f in sorted((ctx.candidate_dir / "llm").glob("*.json")):
        r = json.loads(_pinned(ctx, str(f.relative_to(ctx.candidate_dir))).read_text())
        a = r.get("answer") if isinstance(r.get("answer"), dict) else {}
        p, v = a.get("p_fulfilled"), a.get("predicted_value")
        ok = (r.get("error") in (None, "") and isinstance(p, (int, float)) and 0 <= p <= 1 and isinstance(v, (int, float))
              and math.isfinite(v))
        cid = r.get("claim_id")
        if not cid:
            raise heldout.Refused(f"{f.name}: no claim_id")
        if cid in out:
            raise heldout.Refused(f"{f.name}: a second response for claim {cid}")
        out[cid] = {"p": float(p) if ok else math.nan, "value": float(v) if ok else math.nan, "valid": bool(ok),
                    "model": r.get("model"), "prompt_hash": r.get("prompt_hash")}
    return out


def preflight(ctx: heldout.Context) -> dict:
    """Everything that does not need a held-out row: the frozen model(s) and their inputs, the LLM responses, and the development claims
    (track-record history, B2 and B4)."""
    cand = frozen_model(ctx)
    ref = frozen_model(ctx, "reference/") if ctx.candidate_dir and (ctx.candidate_dir / "reference").exists() else None
    if ref is not None and (ref.processed_dir, sorted(ref.records)) != (cand.processed_dir, sorted(cand.records)):
        raise heldout.Refused("reference/ was trained on other inputs than the candidate: they are not compared on the same claims")
    llm = load_llm(ctx)
    log = split.ACCESS_LOG
    before = sum(1 for _ in open(log)) if log.exists() else 0
    handling = cand.record["withdrawn_handling"]
    dev, dcounts, _, _ = dataset.development_claims(str(heldout.development_labels(ctx)), [str(r) for r in cand.records], handling)
    ref_dev = dev
    if ref is not None and ref.record["withdrawn_handling"] != handling:
        ref_dev = dataset.development_claims(str(heldout.development_labels(ctx)), [str(r) for r in ref.records],
                                             ref.record["withdrawn_handling"])[0]
    if (sum(1 for _ in open(log)) if log.exists() else 0) != before:
        raise AssertionError("the development read wrote to the held-out access log")
    f = dataset.folds(dev, years=(2025,))[2025]
    b2 = float(dev.loc[f["train"] | f["calib"], "fulfilled"].mean())
    record = {"candidate": cand.record, "reference": ref.record if ref else None,
              "llm_responses": {"files": len(llm), "valid": int(sum(r["valid"] for r in llm.values())),
                                "models": sorted({str(r["model"]) for r in llm.values()}),
                                "prompt_hashes": sorted({str(r["prompt_hash"]) for r in llm.values()})},
              "development": {"withdrawn_handling": handling, "modelled_claims": int(len(dev)), "b2_base_rate": round(b2, 6),
                              "b2_n": int((f["train"] | f["calib"]).sum()), "counts": dcounts},
              "withdrawn_in_value_metrics": bool((ctx.protocol.get("claims") or {}).get("withdrawn_in_value_metrics", False))}
    return {"record": record, "state": {"candidate": cand, "reference": ref, "llm": llm, "dev": dev, "ref_dev": ref_dev, "b2": b2}}


# ---- held-out claims ---------------------------------------------------------------------------------------------------------------

def _records(paths: list[Path], ids: set[str]) -> dict[str, dict]:
    out = {}
    for p in paths:
        with open(p) as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    if r["proposition_id"] in ids:
                        out[r["proposition_id"]] = r
    return out


def heldout_claims(rows: pd.DataFrame, records: list[Path]) -> tuple[pd.DataFrame, dict, dict, pd.DataFrame, pd.DataFrame]:
    """(claims, counts, their records, excluded claims with reason, the kept mentions) from the scored held-out rows. One claim per
    guidance (first issue), numeric revenue level and growth claims, with `target` (NaN without a realized value), `threshold`, `side`,
    `fulfilled` and `withdrawn`."""
    rows = rows.copy()
    for c in ("t0_date", "resolved_at"):
        rows[c] = pd.to_datetime(rows[c])
    if len(rows) and (rows.t0_date < pd.Timestamp(data.DEV_END)).any():
        raise AssertionError("a development row reached the held-out claims")
    counts: dict = {"rows": int(len(rows)), "rows_by_verdict": rows.verdict.value_counts().sort_index().to_dict()}
    rows = rows[rows.verdict.isin(VERDICTS)]
    g = rows.groupby(data.CLAIM_KEY, dropna=False)
    conflict = (g["verdict"].transform("nunique") > 1) | (g["realized"].transform("nunique") > 1) \
        | (g["resolved_at"].transform("nunique") > 1)
    counts["conflicting_rows"] = int(conflict.sum())
    counts["conflicting_claims"] = int(rows[conflict].drop_duplicates(data.CLAIM_KEY).shape[0])
    kept = rows[~conflict].sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort").copy()
    kept["n_mentions"] = kept.groupby(data.CLAIM_KEY, dropna=False)["proposition_id"].transform("size")
    claims = kept.drop_duplicates(data.CLAIM_KEY, keep="first").copy()
    counts["claims"] = int(len(claims))
    counts["claims_by_quantity"] = claims.quantity.value_counts().sort_index().to_dict()
    numeric = claims.quantity.isin(data.NUMERIC_QUANTITIES)
    counts["not_modelled_by_quantity"] = claims[~numeric].quantity.value_counts().sort_index().to_dict()
    claims = claims[numeric].copy()
    excluded = []

    def drop(mask, reason):
        nonlocal claims
        excluded.extend({"proposition_id": p, "reason": reason} for p in claims.loc[mask, "proposition_id"])
        claims = claims[~mask].copy()

    drop(claims.op.isna() | claims.guided_low.isna() | claims.guided_high.isna(), "no_numeric_bounds")
    recs = _records(records, set(claims.proposition_id))
    drop(~claims.proposition_id.isin(set(recs)), "no_extraction_record")
    eff = [signed_bounds(recs[p], q) for p, q in zip(claims.proposition_id, claims.quantity)]
    same = np.array([lo is not None and hi is not None and abs(lo - a) < 1e-9 and abs(hi - b) < 1e-9
                     for (_, lo, hi), a, b in zip(eff, claims.guided_low, claims.guided_high)], dtype=bool)
    claims["op_effective"] = [o for o, _, _ in eff]
    drop(pd.Series(~same, index=claims.index), "stored_bounds_differ_from_record")
    counts["op_swapped_by_sign"] = int((claims.op_effective != claims.op).sum())
    no_tol = claims.tolerance.isna()
    counts["tolerance_from_rule"] = int(no_tol.sum())
    claims.loc[no_tol, "tolerance"] = [point_tolerance(o, q, lo) for o, q, lo in
                                       zip(claims.op_effective[no_tol], claims.quantity[no_tol], claims.guided_low[no_tol])]
    claims["year"] = claims.t0_date.dt.year
    claims["midpoint"] = (claims.guided_low + claims.guided_high) / 2.0
    thr = [dataset.threshold(r) for r in claims.itertuples()]
    claims["threshold"], claims["side"] = [t for t, _ in thr], [s for _, s in thr]
    claims["fulfilled"] = (claims.verdict == "fulfilled").astype(int)
    claims["withdrawn"] = claims.verdict == "withdrawn"
    claims["target"] = [dataset.surprise_units(q, r, m) if pd.notna(r) else np.nan
                        for q, r, m in zip(claims.quantity, claims.realized, claims.midpoint)]
    decided = ~claims.withdrawn
    drop(decided & claims.target.isna(), "no_realized_value")
    decided = ~claims.withdrawn
    by_thr = np.where(claims.side == "ge", claims.target >= claims.threshold - 1e-9, claims.target <= claims.threshold + 1e-9)
    drop(decided & (by_thr.astype(int) != claims.fulfilled.to_numpy()), "threshold_does_not_reproduce_verdict")
    ratio = claims.realized / claims.midpoint
    drop((claims.quantity == "level") & claims.realized.notna() & ((claims.realized <= 0) | (ratio < dataset.PLAUSIBLE_LEVEL_RATIO[0])
                                                                 | (ratio > dataset.PLAUSIBLE_LEVEL_RATIO[1])), "implausible_level")
    excl = pd.DataFrame(excluded, columns=["proposition_id", "reason"])
    counts["excluded_by_reason"] = excl.reason.value_counts().sort_index().to_dict()
    claims = claims.sort_values(["t0_date", "cik", "accession", "proposition_id"], kind="mergesort").reset_index(drop=True)
    counts["modelled_claims"] = int(len(claims))
    counts["modelled_by_verdict"] = claims.verdict.value_counts().sort_index().to_dict()
    return claims, counts, recs, excl, kept


def check_point_in_time(X: pd.DataFrame) -> None:
    """Every `known_*` date on or before the claim's t0; every claim issued from 2025-01-01. Raises on a violation."""
    if len(X) and (X.t0_date < pd.Timestamp(data.DEV_END)).any():
        raise AssertionError("a development claim reached the held-out features")
    for c in (c for c in X.columns if c.startswith("known_")):
        k = pd.to_datetime(X[c])
        bad = k.notna() & (k > X.t0_date)
        if bad.any():
            raise AssertionError(f"{c}: {int(bad.sum())} held-out claims use information dated after t0, "
                                 f"e.g. {X.loc[bad, 'proposition_id'].iloc[0]}")


def b4_prediction(claims: pd.DataFrame, dev: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """B4 in target units from development claims only: the mean target of the company's development claims of the same kind resolved
    strictly before t0, or 0 (the midpoint) with fewer than `baselines.MIN_HISTORY` of them. Returns (prediction, fallback)."""
    if len(dev) and not (dev.resolved_at < pd.Timestamp(data.DEV_END)).all():
        raise AssertionError("B4 history holds an outcome public on or after 2025-01-01")
    hist = {k: g.sort_values("resolved_at", kind="mergesort") for k, g in dev.groupby(["cik", "quantity"])}
    pred, fb = np.zeros(len(claims)), np.ones(len(claims), dtype=bool)
    for i, (c, q, t) in enumerate(zip(claims.cik, claims.quantity, claims.t0_date)):
        h = hist.get((c, q))
        if h is None:
            continue
        prev = h.target[h.resolved_at < t].dropna()       # a withdrawn claim without a value target is no surprise
        if len(prev) >= baselines.MIN_HISTORY:
            pred[i], fb[i] = float(prev.mean()), False
    return pred, fb


def _predict(F: Frozen, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    q, src = models.apply_calibration(F.model.predict(X), X.quantity.to_numpy(), F.calibration)
    return q, src, models.prob_fulfilled(q, X.threshold.to_numpy(), X.side.to_numpy())


def _llm_columns(claims: pd.DataFrame, kept: pd.DataFrame, llm: dict) -> tuple[pd.DataFrame, dict]:
    """The LLM's p and value (in target units) per claim, from the response to any mention of it (the first issue's when several)."""
    out = pd.DataFrame({"llm.p": np.nan, "llm_target": np.nan, "llm_claim_id": None}, index=claims.index)
    info = {"responses": len(llm), "valid": int(sum(r["valid"] for r in llm.values()))}
    if not llm or not len(claims):
        info.update(matched_claims=0, unmatched_responses=len(llm))
        return out, info
    ment = dataset.mentions(kept, claims)                 # claim_id (mention) -> first_issue_id
    first = dict(zip(ment.claim_id, ment.first_issue_id))
    pos = {p: i for i, p in zip(claims.index, claims.proposition_id)}
    hits: dict[int, str] = {}
    for cid in sorted(llm):
        fi = first.get(cid)
        if fi is None:
            continue
        i = pos[fi]
        if i not in hits or cid == fi:
            hits[i] = cid
    for i, cid in hits.items():
        r = llm[cid]
        out.loc[i, "llm_claim_id"] = cid
        if r["valid"]:
            q, m = claims.at[i, "quantity"], claims.at[i, "midpoint"]
            out.loc[i, "llm.p"] = r["p"]
            out.loc[i, "llm_target"] = dataset.surprise_units(q, r["value"], m)
    info.update(matched_claims=len(hits), matched_valid=int(out["llm.p"].notna().sum()),
                unmatched_responses=len(llm) - len({c for c in llm if c in first}))
    return out, info


def frame(claims: pd.DataFrame, withdrawn_value: bool) -> pd.DataFrame:
    """The identity columns of the per-claim frame of `scoring`."""
    ip = claims.inclusion_prob.astype(float)
    return pd.DataFrame({
        "cik": claims.cik.to_numpy(), "quantity": claims.quantity.to_numpy(), "year": claims.year.to_numpy(),
        "company_group": claims.company_group.astype(str).to_numpy(),
        "w": np.where((claims.company_group == "added_300") & (ip > 0), 1.0 / ip.where(ip > 0, 1.0), 1.0),
        "f": claims.fulfilled.to_numpy(float), "withdrawn": claims.withdrawn.to_numpy(bool),
        "value_ok": (claims.target.notna() & (withdrawn_value | ~claims.withdrawn)).to_numpy(bool)}, index=claims.index)


def _add_point(d: pd.DataFrame, name: str, pred, y) -> None:
    for k, v in scoring.point_losses(pred, y).items():
        d[f"{name}.{k}"] = v


def _add_quantile(d: pd.DataFrame, name: str, q, p, y) -> None:
    for k, v in scoring.quantile_losses(q, y).items():
        d[f"{name}.{k}"] = v
    d[f"{name}.p"] = p


def score(rows: pd.DataFrame, ctx: heldout.Context, *, n_boot: int = scoring.N_BOOT) -> dict:
    S = ctx.prepared
    cand, ref, dev = S["candidate"], S["reference"], S["dev"]
    withdrawn_value = bool((ctx.protocol.get("claims") or {}).get("withdrawn_in_value_metrics", False))
    H, counts, recs, excluded, kept = heldout_claims(rows[rows.eval_group == "scored"], cand.records)
    macro_dir = next((F.macro_dir for F in (cand, ref) if F is not None and F.macro_dir is not None), None)
    X = features.build(H, recs, str(cand.processed_dir), str(macro_dir) if macro_dir else None, history=dev)
    check_point_in_time(X)
    q, src, p = _predict(cand, X)
    y = H.target.to_numpy(float)
    base = frame(H, withdrawn_value)
    d = base.copy()
    _add_quantile(d, "candidate", q, p, y)
    if ref is not None:
        Xr = X
        if S["ref_dev"] is not dev:                       # the reference was trained with another withdrawn handling
            Xr = features.build(H, recs, str(cand.processed_dir), str(macro_dir) if macro_dir else None, history=S["ref_dev"])
            check_point_in_time(Xr)
        rq, rsrc, rp = _predict(ref, Xr)
        _add_quantile(d, "reference", rq, rp, y)
    d["b1.p"] = 1.0
    d["b2.p"] = S["b2"]
    _add_point(d, "b3", np.zeros(len(H)), y)
    b4, b4_fb = b4_prediction(H, dev)
    _add_point(d, "b4", b4, y)
    llm, llm_info = _llm_columns(H, kept, S["llm"])

    ok = src != "insufficient_support"
    counts["insufficient_support"] = int((~ok).sum())
    counts["insufficient_support_share"] = round(float((~ok).mean()), 4) if len(ok) else None
    counts["evaluated_claims"] = int(ok.sum())
    pairs = [("candidate", "b3", "mae"), ("candidate", "b4", "mae"), ("candidate", "b2", "brier")]
    if ref is not None:
        pairs += [("candidate", "reference", "pinball"), ("candidate", "reference", "brier")]
    main = d[ok]
    metrics = {"counts": counts, "main": scoring.evaluate(main, pairs, n_boot=n_boot)}
    bri = metrics["main"]["pooled"].get("candidate-b2.brier")
    metrics["product_rule_check"] = {
        "rule": "Brier minus B2 has a 95% interval entirely below zero (reported, not applied; ADR-0028, M4-01 section 6)",
        "candidate-b2.brier": bri, "passes": bool(bri and bri[2] is not None and bri[2] < 0)}

    # LLM (M4-02.8): the common set with the candidate, and the LLM's full set of answered scored claims, shown separately
    common = main.join(llm[["llm.p"]])
    common = common[common["llm.p"].notna()].copy()
    _add_point(common, "llm", llm.loc[common.index, "llm_target"].to_numpy(float), y[common.index.to_numpy()])
    metrics["llm"] = llm_info
    if len(common):
        metrics["llm_common"] = scoring.evaluate(common, pairs + [("candidate", "llm", "mae"), ("candidate", "llm", "brier")],
                                                 n_boot=n_boot)
    full_idx = llm.index[llm["llm.p"].notna()]
    if len(full_idx):
        full = base.loc[full_idx].copy()
        yf = y[full_idx.to_numpy()]
        full["llm.p"] = llm.loc[full_idx, "llm.p"].to_numpy()
        _add_point(full, "llm", llm.loc[full_idx, "llm_target"].to_numpy(float), yf)
        full["b1.p"], full["b2.p"] = 1.0, S["b2"]
        _add_point(full, "b3", np.zeros(len(full)), yf)
        _add_point(full, "b4", b4[full_idx.to_numpy()], yf)
        metrics["llm_full"] = scoring.evaluate(full, [("llm", "b3", "mae"), ("llm", "b2", "brier")], n_boot=n_boot)

    table = H[["proposition_id", "cik", "accession", "quantity", "target_label", "company_group", "inclusion_prob", "t0_date",
               "resolved_at", "verdict", "realized", "guided_low", "guided_high", "op_effective", "threshold", "side", "target",
               "n_mentions"]].copy()
    table["value_ok"] = base.value_ok.to_numpy()
    table["calibration"] = src
    for k, t in (("q10", 0.1), ("q50", 0.5), ("q90", 0.9)):
        table[f"candidate_{k}"] = q[:, models.QUANTILES.index(t)]
    table["candidate_p"] = p
    if ref is not None:
        table["reference_q50"], table["reference_p"] = rq[:, models.I50], rp
    table["b2_p"], table["b4_pred"], table["b4_fallback"] = S["b2"], b4, b4_fb
    table = table.join(llm[["llm_claim_id", "llm.p", "llm_target"]].rename(columns={"llm.p": "llm_p"}))
    return {"metrics": metrics, "tables": {"claims": table.reset_index(drop=True), "excluded": excluded}}


SCORERS = {
    "quantile_model": heldout.Scorer(columns=COLUMNS, score=score, preflight=preflight),
}
