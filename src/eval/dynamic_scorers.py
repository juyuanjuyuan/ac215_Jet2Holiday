"""M4-02, protocol row B2 and ADR-0041 item 4: the held-out scorers of the frozen dynamic probability (`dynamic_model`) and of the
analyst benchmark (`analyst_benchmark`). `src/eval/heldout.py` calls them; nothing here reads held-out rows by itself. Both read
I/B/E/S and CRSP, which stay on the member's machine (ADR-0003), so they run there (agreed on 2026-11-23, `docs/STATUS.md`).

Candidate directory (`--candidate-dir`; every file is pinned with its sha256 under the candidate's `artifacts` in the protocol):
  b2/bundle.json, b2/context.parquet, b2/run.json      B2 (`tpfnt_dyn_xg_px_cons`), `src/predict/freeze.py fit --model B2`
  b2p/bundle.json, b2p/context.parquet, b2p/run.json   B2p (`tpfnt_dyn_xg`), `freeze.py fit --model B2p`
  consensus/bundle.json, consensus/fy/*, consensus/q/*  `analyst_benchmark` only: ADR-0041's consensus-only model (`freeze.py fit
                                                       --model consensus`)
The candidate's `inputs` in the protocol: `processed_dir`, `records` (globs), `ibes_dir`, `crsp_dir` (local paths, each defaulting to
B2's run.json), and the sha256 of what no training run recorded: `processed_sha256` (`filing_context.parquet`, `sentences.parquet`),
`ibes_heldout_sha256` (the held-out pull), `ibes_links_sha256` and `crsp_digest` (`crsp_digest()`: every CRSP daily file). The rest must
equal B2's run.json: the label file, the processed tables it lists, the record files, the I/B/E/S development pull, the CRSP links.
`preflight` prints these values under `inputs_to_pin`.

Held-out snapshots, with the development definitions (`src/predict/points.development_tables` applied to held-out claims):
  claims     `candidates.heldout_claims` on the scored rows (first issue; numeric revenue `level` and `yoy_pct` claims; a claim that cannot
             be built is excluded and listed); withdrawn claims count as not fulfilled and are open only before the withdrawal (protocol
             section 4, M4-01 group B's `not_fulfilled`), their snapshots placed against `reported_at` (the reported value's date,
             `resolved_at_without_withdrawal`) as in development;
  features   `features.build` with the development claims as history, `dynamic.calendar` and `dynamic.build`, `xguide.block`
             (guidance mentions: the development and live rows, read in the preflight, and the held-out rows),
             `price.price_block` (NaN after CRSP's last trading day) and `consensus.consensus_block` over both I/B/E/S pulls (the latest
             statistics dated on or before each snapshot); a claim without a release date is excluded and listed; a value dated after
             its snapshot stops the run;
  points     the snapshots at t0 and 90, 30 and 7 days before the release;
  models     B2 and B2p (the context of the claim's issue year; 2026 for later years) and the consensus-only model, from the bundles.
Metrics:
  dynamic_model      `groupb.evaluate`, `groupb.breakdowns`, `groupb.counts`. B0 is the development base rate of the 2025 fold, pooled (M4-01
                     group B's B0, `candidates.py`'s B2). Per point: Brier, Murphy decomposition, ECE, reliability; B2 - B0 and B2p - B0
                     with company-clustered 95% intervals; breakdowns by quantity, issue year, company group and claim kind.
  analyst_benchmark  `points.metrics` on the snapshots with a consensus (groups all, full-year, single-quarter, not revised): Brier of B2, B2p,
                     the consensus-only model and the base rate by kind (`p_base`, as `points.run`), each minus the consensus-only model;
                     the headline of ADR-0041 item 4 (30 days before the release, claims with a consensus: B2 and B2p minus the
                     consensus-only model; "beats" when the interval's upper end is below 0); claims without a consensus at 90 and 30 days
                     against the base rate; the share with a consensus at each point.
Tables written to `--out` hold identifiers, dates, outcomes and the probabilities of B2, B2p and B0 only: no I/B/E/S or CRSP value,
and no probability of the consensus-only model.

Environment and processes: B2 and B2p need TabPFN (`src/predict`'s dependency group `research`), so these candidates run under
`uv run --project src/predict --group research --frozen python -m src.eval.heldout ...`. LightGBM and torch each bring an OpenMP runtime,
and on macOS a process that uses both crashes or hangs (tested 2026-11-24 with these versions, in both orders, even for prediction only).
So the main process never imports LightGBM: the consensus-only model is loaded and applied in a child process (`consensus_worker`,
same interpreter, no torch) that reads the snapshots from a private temporary directory, deleted afterwards.
"""
from __future__ import annotations

import glob
import hashlib
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.predict import consensus, data, dataset, dynamic, features, freeze, groupb, points, predictor, price, xguide
from src.resolve import split

from . import candidates, heldout

ROOT = Path(__file__).resolve().parents[2]
B2, B2P = freeze.SERVED["B2"], freeze.SERVED["B2p"]
BUNDLE_FILES = ("bundle.json", "context.parquet", "run.json")
HELDOUT_IBES = "ibes_sal_summary_heldout.parquet"
PROCESSED_RUN = ("filings.parquet", "fin_periods.parquet", "dim_company.parquet")     # in B2's run.json
PROCESSED_PIN = ("filing_context.parquet", "sentences.parquet")                       # pinned in the protocol's inputs
COLUMNS = sorted(set(dataset.LABEL_COLUMNS + data.WITHDRAWAL_COLUMNS) - set(heldout.KEY_COLUMNS))
XG_VERIFY = 20                         # snapshots whose guidance block is recomputed from data truncated at the snapshot
LICENSED = set(consensus.CONS) | set(price.PX) | {"c_rel", "c_known", "px_known", "p_consensus"}
TABLE = ["proposition_id", "cik", "year", "quantity", "claim_kind", "company_group", "withdrawn", "point", "tau", "fulfilled",
         f"p_{B2}", f"p_{B2P}", "b0", "p_base"]
DISCLOSURE = ("This model family's held-out claims were read before, on the research branch longtimenos/predict-asof-research "
              "(2026-11-04 and 2026-11-06; ADR-0041, protocol section 2). B2 and B2p were chosen on development data (M4-11.4).")


# ---- inputs ------------------------------------------------------------------------------------------------------------------------

def crsp_digest(crsp_dir: str | Path) -> str:
    """sha256 over the sorted (path, sha256) lines of every CRSP daily file under `crsp_dir` (the links under `_links/` excluded)."""
    root = Path(crsp_dir)
    h = hashlib.sha256()
    for p in sorted(q for q in root.rglob("*") if q.is_file() and "_links" not in q.relative_to(root).parts):
        h.update(f"{p.relative_to(root).as_posix()}\t{heldout.sha256(p)}\n".encode())
    return h.hexdigest()


def load_ibes_heldout(ibes_dir: str | Path) -> pd.DataFrame:
    """The I/B/E/S held-out pull (statistics from 2025-01-01), read only here, inside the final evaluation."""
    summ = pd.read_parquet(Path(ibes_dir) / HELDOUT_IBES)
    for c in ("statpers", "fpedats", "anndats_act"):
        summ[c] = pd.to_datetime(summ[c])
    if (summ.statpers < consensus.DEV_END).any():
        raise AssertionError("the I/B/E/S held-out pull holds statistics from before the held-out start")
    return summ


def _rel(repo: Path, p: Path) -> str:
    """`p` relative to the repository when it is inside it (run records carry no machine-specific path), else as given."""
    for a, b in ((Path(p), Path(repo)), (Path(p).resolve(), Path(repo).resolve())):
        try:
            return a.relative_to(b).as_posix()
        except ValueError:
            pass
    return str(p)


@dataclass
class Inputs:
    processed_dir: Path
    records: list[Path]
    ibes_dir: Path
    crsp_dir: Path
    record: dict = field(default_factory=dict)


def _bundle(ctx: heldout.Context, name: str) -> tuple[Path, dict]:
    for f in BUNDLE_FILES:
        candidates._pinned(ctx, f"{name}/{f}")
    return ctx.candidate_dir / name, json.loads((ctx.candidate_dir / name / "run.json").read_text())


def verify_inputs(ctx: heldout.Context, run: dict) -> Inputs:
    """The inputs of B2's run.json (and those the protocol pins), checked by sha256; refuses before the attempt is reserved."""
    P, repo = ctx.protocol, ctx.repo or Path.cwd()
    over, sha, inp = ctx.candidate.get("inputs") or {}, run.get("inputs_sha256") or {}, run.get("inputs") or {}
    if sha.get("labels") != heldout.training_sha256(P):
        raise heldout.Refused(f"b2/run.json: trained on labels with sha256 {sha.get('labels')}, the protocol freezes "
                              f"{heldout.training_sha256(P)}")
    pdir = candidates._path(repo, over.get("processed_dir") or inp.get("processed_dir") or "")
    candidates._verify({pdir / f: sha.get(f) or "" for f in PROCESSED_RUN}, "processed run")
    pin = over.get("processed_sha256") or {}
    if set(pin) != set(PROCESSED_PIN):
        raise heldout.Refused(f"inputs.processed_sha256 must pin exactly {list(PROCESSED_PIN)}")
    candidates._verify({pdir / f: h for f, h in pin.items()}, "processed run")
    want = sorted((sha.get("records") or {}).values())
    found = sorted({Path(p) for g in (over.get("records") or inp.get("records") or []) for p in glob.glob(str(candidates._path(repo, g)))})
    if not want or sorted(heldout.sha256(p) for p in found) != want:
        raise heldout.Refused(f"the record files found ({len(found)}) do not have the sha256 set of b2/run.json ({len(want)})")
    ibes = candidates._path(repo, over.get("ibes_dir") or inp.get("ibes_dir") or "")
    candidates._verify({ibes / consensus.DEV_FILE: sha.get("ibes_summary") or ""}, "I/B/E/S development pull")
    for key, f in (("ibes_heldout_sha256", HELDOUT_IBES), ("ibes_links_sha256", consensus.LINKS_FILE)):
        if not over.get(key):
            raise heldout.Refused(f"inputs.{key} is not pinned in the protocol")
        candidates._verify({ibes / f: over[key]}, f"I/B/E/S {f}")
    crsp = candidates._path(repo, over.get("crsp_dir") or inp.get("crsp_dir") or price.CRSP_DIR)
    links = sorted(crsp.glob("_links/*/crsp_links*.csv"))
    if sorted(heldout.sha256(p) for p in links) != sorted((sha.get("crsp_links") or {}).values()):
        raise heldout.Refused("the CRSP links differ from b2/run.json's")
    if not over.get("crsp_digest"):
        raise heldout.Refused("inputs.crsp_digest is not pinned in the protocol")
    got = crsp_digest(crsp)
    if got != over["crsp_digest"]:
        raise heldout.Refused(f"the CRSP daily files have digest {got}, the protocol pins {over['crsp_digest']}")
    record = {"processed_dir": _rel(repo, pdir), "records": [_rel(repo, p) for p in found], "ibes_dir": _rel(repo, ibes),
              "crsp_dir": _rel(repo, crsp), "crsp_digest": got}
    return Inputs(pdir, found, ibes, crsp, record)


def inputs_to_pin(ctx: heldout.Context, run: dict) -> dict:
    """The `inputs` values the protocol pins, computed from the local files (printed by the preflight rehearsal)."""
    repo, over, inp = ctx.repo or Path.cwd(), ctx.candidate.get("inputs") or {}, run.get("inputs") or {}
    pdir = candidates._path(repo, over.get("processed_dir") or inp.get("processed_dir") or "")
    ibes = candidates._path(repo, over.get("ibes_dir") or inp.get("ibes_dir") or "")
    crsp = candidates._path(repo, over.get("crsp_dir") or inp.get("crsp_dir") or price.CRSP_DIR)
    out = {"processed_sha256": {f: heldout.sha256(pdir / f) for f in PROCESSED_PIN if (pdir / f).is_file()}}
    for key, f in (("ibes_heldout_sha256", HELDOUT_IBES), ("ibes_links_sha256", consensus.LINKS_FILE)):
        if (ibes / f).is_file():
            out[key] = heldout.sha256(ibes / f)
    if crsp.is_dir():
        out["crsp_digest"] = crsp_digest(crsp)
    return out


# ---- the consensus-only model, in a child process -----------------------------------------------------------------------------

def _worker(args: list[str]) -> dict:
    """Run in the child process: `check BUNDLE` loads the bundle (its files' sha256 are checked) and returns its counts; `predict BUNDLE
    IN OUT` writes the probabilities of the snapshots in IN (parquet) to OUT (.npy)."""
    m = freeze.FrozenConsensus.load(args[1])
    if args[0] == "predict":
        np.save(args[3], m.predict(pd.read_parquet(args[2])))
    return {"year": m.year, "seeds": list(m.seeds), "counts": m.counts()}


def _child(args: list[str]) -> dict:
    r = subprocess.run([sys.executable, "-m", "src.eval.dynamic_scorers", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"consensus worker failed ({r.returncode}): {r.stderr.strip()[-600:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def consensus_probabilities(bundle_dir: str | Path, D: pd.DataFrame) -> np.ndarray:
    """The consensus-only model's P(fulfilled) of the snapshots D, computed in a child process that never imports torch."""
    nums = freeze.FrozenConsensus(["_"]).nums
    cols = list(dict.fromkeys(["target_is_fy", *dynamic.CATS, *nums[0], *nums[1]]))
    with tempfile.TemporaryDirectory(prefix="claimledger-consensus-") as tmp:
        fin, fout = Path(tmp) / "snapshots.parquet", Path(tmp) / "p.npy"
        D[cols].reset_index(drop=True).to_parquet(fin, index=False)
        _child(["predict", str(bundle_dir), str(fin), str(fout)])
        p = np.load(fout)
    if len(p) != len(D):
        raise AssertionError("the consensus worker returned another number of probabilities")
    return p


# ---- preflight ---------------------------------------------------------------------------------------------------------------------

def _preflight(ctx: heldout.Context, analyst: bool) -> dict:
    """Everything that reads no held-out row: the bundles and their inputs, the development claims (history, B0, base rate by kind)."""
    if ctx.candidate_dir is None:
        raise heldout.Refused("this candidate needs --candidate-dir")
    b2_dir, b2_run = _bundle(ctx, "b2")
    b2p_dir, b2p_run = _bundle(ctx, "b2p")
    for k in ("labels", "records", *PROCESSED_RUN):
        if (b2p_run.get("inputs_sha256") or {}).get(k) != (b2_run.get("inputs_sha256") or {}).get(k):
            raise heldout.Refused(f"b2 and b2p were fitted on different inputs ({k})")
    for name, run in (("b2", b2_run), ("b2p", b2p_run)):
        if run.get("withdrawn") != "not_fulfilled":
            raise heldout.Refused(f"{name}/run.json: withdrawn handling {run.get('withdrawn')!r}, group B's is 'not_fulfilled'")
    pin = inputs_to_pin(ctx, b2_run)
    inp = verify_inputs(ctx, b2_run)
    m_b2, m_b2p = freeze.Frozen.load(b2_dir), freeze.Frozen.load(b2p_dir)
    if (m_b2.model, m_b2p.model) != (B2, B2P):
        raise heldout.Refused(f"b2/ holds {m_b2.model} and b2p/ holds {m_b2p.model}, expected {B2} and {B2P}")
    cons, cons_record = None, None
    if analyst:
        meta = json.loads(candidates._pinned(ctx, "consensus/bundle.json").read_text())
        for f in meta.get("files_sha256") or {}:
            candidates._pinned(ctx, f"consensus/{f}")
        if (meta.get("inputs_sha256") or {}).get("labels") != heldout.training_sha256(ctx.protocol):
            raise heldout.Refused("consensus/bundle.json: fitted on another label file than the protocol freezes")
        if meta.get("withdrawn") != "not_fulfilled":
            raise heldout.Refused("consensus/bundle.json: withdrawn handling is not group B's 'not_fulfilled'")
        cons = ctx.candidate_dir / "consensus"
        cons_record = {**_child(["check", str(cons)]), "code_commit": meta.get("code_commit")}
    log = split.ACCESS_LOG
    before = sum(1 for _ in open(log)) if log.exists() else 0
    # development rows from the training label file; guidance mentions of the live rows from the evaluation label file (identity,
    # bounds and acceptance date only; xguide keeps those public by each snapshot)
    dev, dcounts, drecs, drows = dataset.development_claims(str(heldout.development_labels(ctx)), [str(r) for r in inp.records],
                                                            "not_fulfilled")
    mentions = pd.concat([drows, dataset._read(str(ctx.labels), "live")], ignore_index=True)
    if (sum(1 for _ in open(log)) if log.exists() else 0) != before:
        raise AssertionError("the development read wrote to the held-out access log")
    dev = dev[dev.metric_family == dynamic.METRIC_FAMILY].reset_index(drop=True)
    Xd = features.build(dev, drecs, str(inp.processed_dir), None)
    # B0 and the base rate by kind over group B's development claims: `points.development_tables` leaves out the withdrawn claims
    # without a release date before the folds
    P = inp.processed_dir
    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    cal_d = dynamic.calendar(Xd, pd.read_parquet(P / "dim_company.parquet"), dynamic.release_dates(filings))
    Xd, _, n_no_release = dynamic.drop_without_release(Xd, cal_d)
    f = dataset.folds(Xd, years=(2025,))[2025]
    known = Xd[f["train"] | f["calib"]]
    b0 = float(known.fulfilled.mean())
    base_kind = {bool(k): float(v) for k, v in known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean().items()}
    record = {"b2": {"model": B2, "code_commit": b2_run.get("code_commit"), "context_rows": m_b2.counts()},
              "b2p": {"model": B2P, "code_commit": b2p_run.get("code_commit"), "context_rows": m_b2p.counts()},
              "consensus": cons_record, "inputs": inp.record, "inputs_to_pin": pin,
              "development": {"revenue_claims": int(len(dev)), "withdrawn_without_release": int(n_no_release), "b0": round(b0, 6),
                              "b0_n": int(len(known)),
                              "base_rate_by_kind": {("full_year" if k else "single_quarter"): round(v, 6) for k, v in base_kind.items()},
                              "withdrawn": dcounts.get("withdrawn")}}
    return {"record": record, "state": {"inputs": inp, "b2": m_b2, "b2p": m_b2p, "consensus": cons, "dev": dev, "b0": b0,
                                        "base_kind": base_kind, "qn": list(m_b2.qn), "mentions": mentions}}


def preflight_dynamic(ctx: heldout.Context) -> dict:
    return _preflight(ctx, analyst=False)


def preflight_analyst(ctx: heldout.Context) -> dict:
    return _preflight(ctx, analyst=True)


# ---- held-out snapshots ------------------------------------------------------------------------------------------------------------

def group_b_claims(H: pd.DataFrame) -> pd.DataFrame:
    """`candidates.heldout_claims`'s claims with group B's columns: `reported_at`, the day the reported value became public (a withdrawn
    claim's `resolved_at_without_withdrawal`, which `dynamic.calendar` places its snapshots against; `resolved_at` stays the withdrawal)."""
    H = H.copy()
    none = pd.Series(pd.NaT, index=H.index)
    rw = pd.to_datetime(H["resolved_at_without_withdrawal"]) if "resolved_at_without_withdrawal" in H else none
    H["reported_at"] = H.resolved_at.where(~H.withdrawn.astype(bool), rw)
    return H


def snapshot_features(rows: pd.DataFrame, S: dict, heldout_ibes: bool = True) -> tuple[pd.DataFrame, pd.DataFrame, dict, pd.DataFrame]:
    """(D, X, counts, excluded): the evaluation snapshots of the scored claims in `rows` with every feature block, their claims, the
    counts and the excluded claims. `S`: `inputs` (Inputs), `dev` (development revenue claims, the track-record history), `qn`, and
    `mentions` (other label rows whose guidance statements the guidance blocks may count when dated before a snapshot: the development
    and live rows; `rows` are added to them).
    `heldout_ibes=False` (the rehearsal on development rows) leaves the I/B/E/S held-out pull unread."""
    inp: Inputs = S["inputs"]
    rows = rows.copy()
    for c in ("t0_date", "resolved_at") + (("resolved_at_without_withdrawal",) if "resolved_at_without_withdrawal" in rows else ()):
        rows[c] = pd.to_datetime(rows[c])
    H, counts, recs, excluded, _ = candidates.heldout_claims(rows[rows.eval_group == "scored"], inp.records)
    H = group_b_claims(H[H.metric_family == dynamic.METRIC_FAMILY].reset_index(drop=True))
    X = features.build(H, recs, str(inp.processed_dir), None, history=S["dev"])
    candidates.check_point_in_time(X)
    P = inp.processed_dir
    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    dim = pd.read_parquet(P / "dim_company.parquet")
    Q = dynamic.quarters(pd.read_parquet(P / "fin_periods.parquet"))
    cal = dynamic.calendar(X, dim, dynamic.release_dates(filings))
    miss = cal.release.isna().reindex(X.index, fill_value=False)
    gone = pd.DataFrame({"proposition_id": X.loc[miss, "proposition_id"], "reason": "no_release_date"})
    excluded = pd.concat([excluded, gone], ignore_index=True)
    X, cal = X[~miss], cal[~cal.index.isin(X.index[miss])]
    known = S.get("mentions")
    mrows = rows if known is None or not len(known) else pd.concat([known, rows], ignore_index=True)
    mrows = mrows.drop_duplicates("proposition_id", keep="last")
    D = dynamic.build(X, mrows, cal, Q, dict(zip(dim.cik, dim.sic2)), S["qn"])
    D = D[D.point.isin(points.POINTS)].copy()          # each block below is computed snapshot by snapshot
    dev_summ, links = consensus.load_ibes(str(inp.ibes_dir))
    summ = pd.concat([dev_summ, load_ibes_heldout(inp.ibes_dir)], ignore_index=True) if heldout_ibes else dev_summ
    C = consensus.consensus_block(D, X, cal, summ, links)
    if (C.c_known.notna() & (C.c_known > D.tau)).any():
        raise AssertionError("a consensus dated after its snapshot")
    PX = price.price_block(D, X, price.load_returns(inp.crsp_dir))
    G = xguide.block(D, X, cal, mrows, Q, dim, n_verify=XG_VERIFY)
    D = pd.concat([D, C.drop(columns="c_known"), PX.drop(columns="px_known"), G.drop(columns="xguide_known")], axis=1)
    return D, X, counts, excluded


def snapshot_table(rows: pd.DataFrame, S: dict) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """(T, counts, excluded): the evaluation snapshots of the scored held-out claims with every model's probability, B0 and the base
    rate by kind. T keeps `c_rel` (to split claims with and without a consensus); it is never written."""
    D, X, counts, excluded = snapshot_features(rows, S)
    T = D[["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "fulfilled", "g_n_update", "c_rel"]].copy()
    T[f"p_{B2}"], T[f"p_{B2P}"] = S["b2"].predict(D), S["b2p"].predict(D)
    if S.get("consensus") is not None:
        T["p_consensus"] = consensus_probabilities(S["consensus"], D)
    T["p_base"] = T.target_is_fy.astype(bool).map(S["base_kind"]).astype(float)
    T["b0"], T["fold"] = S["b0"], T.year.astype(int)
    for c in ("quantity", "withdrawn", "company_group"):
        T[c] = X.loc[T.i, c].to_numpy()
    T["claim_kind"] = np.where(T.target_is_fy.astype(bool), "full_year", "single_quarter")
    T["point"], T["fulfilled"] = T.point.astype(str), T.fulfilled.astype(int)
    if T.filter(like="p_").isna().any().any():
        raise AssertionError("a snapshot has no probability")
    counts.update({"evaluated_claims": int(T.i.nunique()), "evaluation_snapshots": int(len(T)),
                   "snapshots_by_point": {pt: int((T.point == pt).sum()) for pt in points.POINTS},
                   "excluded_by_reason": excluded.reason.value_counts().sort_index().to_dict(),
                   "price_coverage": {pt: float(D.loc[(D.point == pt).to_numpy(), price.PX[0]].notna().mean()) for pt in points.POINTS},
                   "consensus_coverage": {pt: float(T.loc[T.point == pt, "c_rel"].notna().mean()) for pt in points.POINTS}})
    return T.reset_index(drop=True), counts, excluded


# ---- metrics -----------------------------------------------------------------------------------------------------------------------

def dynamic_metrics(T: pd.DataFrame, n_boot: int = 1000) -> dict:
    M = groupb.evaluate(T, n_boot=n_boot)
    M["breakdowns"] = groupb.breakdowns(T, n_boot=n_boot)
    M["counts"] = groupb.counts(T)
    return M


def analyst_metrics(T: pd.DataFrame, n_boot: int = 1000) -> dict:
    cols = ["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "fulfilled", "g_n_update", "c_rel", "p_consensus",
            f"p_{B2}", f"p_{B2P}", "p_base", "fold"]
    A = T[cols]
    M = points.metrics(A, n_boot=n_boot)
    M.pop("headline", None)                             # points' headline names the hill-climb's P1/P2, not B2 and B2p
    h = M["all"].get("30")
    head: dict = {"point": "30", "claims": "with a consensus at the snapshot (ADR-0041 item 4)", "n_claims": h["n_claims"] if h else 0}
    if h:
        for name, m in (("B2", B2), ("B2p", B2P)):
            head[f"{name} - consensus-only"] = h["d_vs_consensus"][m]
        head["beats"] = {k: bool(v[2] < 0) for k, v in head.items() if isinstance(v, list)}
    M["headline_adr_0041"] = head
    M["without_consensus"] = {}
    for pt in ("90", "30"):
        s = A[(A.point == pt) & A.c_rel.isna()]
        if s.i.nunique() < groupb.MIN_CELL:
            continue
        y, cik = s.fulfilled.astype(int).to_numpy(), s.cik.to_numpy()
        br = {m: (s[f"p_{m}"].to_numpy() - y) ** 2 for m in (B2, B2P, "base")}
        M["without_consensus"][pt] = {"n_claims": int(s.i.nunique()), "fulfilled_rate": float(y.mean()),
                                      "brier": {groupb.NAMES.get(m, m): float(v.mean()) for m, v in br.items()},
                                      **{f"{groupb.NAMES[m]} - base": dynamic.cluster_ci(br[m] - br["base"], cik, n_boot, predictor.models.SEED)
                                         for m in (B2, B2P)}}
    M["consensus_share"] = {pt: float(A[A.point == pt].c_rel.notna().mean()) for pt in points.POINTS}
    return M


def written_table(T: pd.DataFrame) -> pd.DataFrame:
    """The snapshot table as written: identifiers, dates, outcomes, the probabilities of B2, B2p and B0. Stops on a licensed column."""
    out = T[TABLE].copy()
    bad = sorted(set(out.columns) & LICENSED)
    if bad:
        raise AssertionError(f"licensed columns would be written: {bad}")
    out["tau"] = pd.to_datetime(out.tau).dt.strftime("%Y-%m-%d")
    return out


def _score(rows: pd.DataFrame, ctx: heldout.Context, analyst: bool, n_boot: int) -> dict:
    S = ctx.prepared
    T, counts, excluded = snapshot_table(rows, S)
    M = analyst_metrics(T, n_boot) if analyst else dynamic_metrics(T, n_boot)
    M["claims"] = counts
    M["disclosure"] = DISCLOSURE
    return {"metrics": M, "tables": {"snapshots": written_table(T), "excluded": excluded}}


def score_dynamic(rows: pd.DataFrame, ctx: heldout.Context, *, n_boot: int = 1000) -> dict:
    return _score(rows, ctx, analyst=False, n_boot=n_boot)


def score_analyst(rows: pd.DataFrame, ctx: heldout.Context, *, n_boot: int = 1000) -> dict:
    return _score(rows, ctx, analyst=True, n_boot=n_boot)


SCORERS = {
    "dynamic_model": heldout.Scorer(columns=COLUMNS, score=score_dynamic, preflight=preflight_dynamic),
    "analyst_benchmark": heldout.Scorer(columns=COLUMNS, score=score_analyst, preflight=preflight_analyst),
}


if __name__ == "__main__":                                   # the consensus worker (`_child`); never called by people
    print(json.dumps(_worker(sys.argv[1:])))
