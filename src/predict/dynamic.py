"""M4-11: the dynamic probability. For a claim and a date tau after its t0, P(fulfilled) from information public by the end of tau.

Ported from the research branch `longtimenos/predict-asof-research` (`asof.py`, `asof_build.py`, `asof_versions.py`; results in its
`docs/evidence/ms3/predict_asof_results.md`). Plan: `docs/plans/milestone4/11-dynamic-probability.md`.

Claims are the t0 predictor's (`dataset.development_claims` / `live_claims`, read only through `split.read_split`), restricted to
revenue. A snapshot is a pair (claim, tau). Its features, each known by tau:
  time     days since t0, days to the end of the target period, share of the period elapsed
  guide    later mentions of the same company, target, quantity and metric: reaffirmations (same bounds), updates (other bounds), the
           latest and the lowest midpoint relative to the claim's threshold, the direction of the last change
  own      the company's first-reported quarterly revenue, known from its XBRL filing: the latest year-on-year growth, quarters of the
           target year reported, the growth still needed, and for full-year targets a nowcast against the threshold
  peer     single-quarter targets: other companies' revenue shocks (growth against their own trend) for the same calendar quarter, by
           SIC2, SIC division and market (raw XBRL; peers' guidance outcomes are not used: for an open claim they are held-out
           verdicts, AGENTS.md section 5)
  t0       single-quarter model only: the t0 predictor's features (`features.py`)
Development snapshots run from t0 to the day before the company's earnings release for the target period (its XBRL filing when no
release is found): weekly, plus 180, 90, 60, 30, 14, 7 and 1 days before the release. Live snapshots run weekly from t0 to `as_of`.

Model (the research's deployable configuration, at XBRL timing, without market data): full-year claims, LightGBM on time + guide + own
fitted on full-year claims with monotone constraints, beta calibration; single-quarter claims, LightGBM on t0 + time + guide + own +
peer fitted on all claims, Platt calibration. Each claim's snapshots weigh 1 in total; seeds 1-3 averaged.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.resolve.rule import Target, expected_period_end, parse_label

from . import dataset, features, models, predictor

EARNINGS_SOURCES = ("8-K-2.02", "8-K-earnings")
EVAL_DAYS = (180, 90, 60, 30, 14, 7, 1)          # evaluation points: days before the release
POINTS = ("t0",) + tuple(str(d) for d in EVAL_DAYS)
REPORT_POINTS = ("t0", "90", "30", "7")           # M4-11.3
STEP_DAYS = 7
SHOCK_CLIP = 50.0                                 # percentage points
PEER_DAYS = 31                                    # same calendar quarter: period ends within this many days
SEEDS = (1, 2, 3)
METRIC_FAMILY = "revenue"

TIME = ["days_since_t0", "days_to_period_end", "frac_elapsed"]
GUIDE = ["g_n_reaffirm", "g_n_update", "g_latest_mid_rel", "g_days_since_mention", "g_last_change", "g_min_mid_rel"]
OWN = ["o_latest_yoy", "o_nq_reported", "o_ytd_yoy", "o_req_growth", "o_gap", "o_nowcast_rel", "o_days_since_report"]
PEER = [f"pq_{v}_{t}" for t in ("s2", "s1", "mkt") for v in ("n", "shock")]
CATS = ["quantity", "op", "doc_type", "conditionality"]
FY_NUMS = TIME + GUIDE + OWN
# research LightGBM set B: 7 leaves, at least 200 samples per leaf, 600 trees, learning rate 0.03
LGBM = {"num_leaves": 7, "learning_rate": 0.03, "n_estimators": 600, "min_child_samples": 200, "min_child_weight": 2.0,
        "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 1.0}
MONO = {"g_latest_mid_rel": 1, "g_min_mid_rel": 1, "o_gap": 1, "o_nowcast_rel": 1, "o_req_growth": -1,
        "c_rel": 1}  # c_rel: the consensus models of `consensus.py` (ADR-0041); absent from the dynamic model


def q_nums(variant: str = "base", peer: bool = True) -> list[str]:
    return features.VARIANTS[variant] + TIME + GUIDE + OWN + (PEER if peer else [])


def _day(x) -> pd.Timestamp:
    return pd.Timestamp(x).normalize()


# ---- calendars ------------------------------------------------------------------------------------------------------------------
def release_dates(filings: pd.DataFrame) -> dict:
    """(cik, fiscal_year, fiscal_quarter) -> the earliest acceptance date of an earnings 8-K reporting that period."""
    f = filings[filings.source_type.isin(EARNINGS_SOURCES) & filings.fiscal_year.notna() & filings.fiscal_quarter.notna()]
    f = f[~f.period_basis.astype(str).str.contains("ambiguous")]
    g = f.groupby(["cik", "fiscal_year", "fiscal_quarter"]).t0_date.min()
    return {(c, int(y), int(q)): _day(d) for (c, y, q), d in g.items()}


def quarters(fin: pd.DataFrame) -> pd.DataFrame:
    """One row per (cik, fiscal year, fiscal quarter): first-reported revenue, period end, the date the XBRL filing made it public
    (`known`), its accession, year-on-year growth and the shock against the company's own trend (first-reported values only)."""
    q = fin[(fin.period_type == "Q") & (fin.period_status == "ok") & ~fin.revenue_concept_suspect.fillna(False).astype(bool)
            & (fin.revenue_first_reported > 0)].dropna(subset=["fiscal_year", "fiscal_quarter", "known_date_revenue"])
    q = q.sort_values("known_date_revenue", kind="mergesort").drop_duplicates(["cik", "fiscal_year", "fiscal_quarter"], keep="first")
    out = pd.DataFrame({"cik": q.cik.to_numpy(), "fy": q.fiscal_year.astype(int).to_numpy(), "fq": q.fiscal_quarter.astype(int).to_numpy(),
                        "rev": q.revenue_first_reported.astype(float).to_numpy(), "period_end": pd.to_datetime(q.period_end).to_numpy(),
                        "known": pd.to_datetime(q.known_date_revenue).dt.normalize().to_numpy(),
                        "accession": q.revenue_first_accn.to_numpy()})
    key = {(c, y, k): v for c, y, k, v in zip(out.cik, out.fy, out.fq, out.rev)}
    prev = np.array([key.get((c, y - 1, k), np.nan) for c, y, k in zip(out.cik, out.fy, out.fq)])
    out["yoy"] = 100.0 * (out.rev / prev - 1.0)
    out = out.sort_values(["cik", "fy", "fq"]).reset_index(drop=True)
    trend = out.groupby("cik").yoy.transform(lambda s: s.shift(1).rolling(4, min_periods=2).mean())
    out["shock"] = (out.yoy - trend).clip(-SHOCK_CLIP, SHOCK_CLIP)
    return out


def target_period(label: str, fye_m) -> tuple:
    """(fiscal year, fiscal quarter (4 for a full year), period start, period end) from the label and the fiscal year-end month: the
    nominal month ends of `rule.expected_period_end`, for development and live claims alike (live rows have no period dates)."""
    st, t = parse_label(label)
    if st != "ok" or fye_m is None or pd.isna(fye_m):
        return np.nan, np.nan, pd.NaT, pd.NaT
    fye_m, fy, fq = int(fye_m), t.fiscal_year, t.fiscal_quarter or 4
    prev = Target(fy - 1, "FY", None) if t.period_type == "FY" else (Target(fy, "Q", fq - 1) if fq > 1 else Target(fy - 1, "Q", 4))
    end, start = expected_period_end(t, fye_m), expected_period_end(prev, fye_m) + dt.timedelta(days=1)
    return fy, fq, pd.Timestamp(start), pd.Timestamp(end)


def calendar(X: pd.DataFrame, dim: pd.DataFrame, rel: dict | None, live: bool = False) -> pd.DataFrame:
    """Per claim: target fiscal year and quarter, period start and end, and (`rel` given) the release date that ends its snapshots,
    with its basis.
    - Development: the earnings 8-K when it falls after the period end and before the XBRL report, else the XBRL report
      (`resolved_at`). For a withdrawn claim (`dataset.development_claims(..., withdrawn="not_fulfilled")`) the XBRL report is the
      date its reported value became public (`reported_at`), not its withdrawal: its snapshots are placed as any claim's, and
      `snapshots` ends them before the withdrawal. Without that date and without an earnings 8-K its release is NaT
      (`drop_without_release`).
    - Live (`live=True`): the earnings 8-K after the period end when the processed run already has one (the outcome is public but
      not yet in XBRL), else none."""
    fye = dict(zip(dim.cik, dim.fye_month))
    rows = []
    for i, r in X.iterrows():
        fy, fq, ps, pe = target_period(r.target_label, fye.get(r.cik))
        row = {"i": i, "fy": fy, "fq": fq, "period_start": ps, "period_end": pe}
        if rel is not None:
            R = rel.get((r.cik, int(fy), int(fq))) if fy == fy else None
            valid = R is not None and (pd.isna(pe) or R > pe)
            report = r.reported_at if "reported_at" in X.columns else r.resolved_at
            if live:
                row.update(release=R if valid else pd.NaT, release_basis="release" if valid else None)
            elif pd.isna(report):
                row.update(release=R if valid else pd.NaT, release_basis="release" if valid else None)
            elif not valid or R >= _day(report):
                row.update(release=_day(report), release_basis="xbrl")
            else:
                row.update(release=R, release_basis="release")
        rows.append(row)
    return pd.DataFrame(rows).set_index("i")


def drop_without_release(X: pd.DataFrame, cal: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """(X, cal, n): development claims without a release date left out. Only a withdrawn claim can lack one (no earnings 8-K and no
    reported value to place its snapshots against); stops otherwise."""
    miss = cal.release.isna().reindex(X.index, fill_value=False)
    if miss.any() and not ("withdrawn" in X.columns and X.loc[miss, "withdrawn"].astype(bool).all()):
        raise AssertionError("a development claim that is not withdrawn has no release date")
    return X[~miss], cal[~cal.index.isin(X.index[miss])], int(miss.sum())


# ---- snapshots ------------------------------------------------------------------------------------------------------------------
def snapshot_dates(t0: pd.Timestamp, release: pd.Timestamp, step: int = STEP_DAYS) -> list[tuple[pd.Timestamp, int]]:
    """(tau, days before the release) from t0 to the day before the release: every `step` days and the evaluation points."""
    t0, last = _day(t0), _day(release) - pd.Timedelta(days=1)
    if last < t0:
        return []
    taus = set(pd.date_range(t0, last, freq=f"{step}D"))
    taus |= {_day(release) - pd.Timedelta(days=d) for d in EVAL_DAYS if _day(release) - pd.Timedelta(days=d) >= t0}
    return [(t, (_day(release) - t).days) for t in sorted(taus)]


def live_dates(t0: pd.Timestamp, as_of: pd.Timestamp, step: int = STEP_DAYS) -> list[pd.Timestamp]:
    """Weekly from t0, and `as_of` itself; nothing when the claim was issued after `as_of`."""
    t0, as_of = _day(t0), _day(as_of)
    if as_of < t0:
        return []
    return sorted(set(pd.date_range(t0, as_of, freq=f"{step}D")) | {as_of})


def live_end(as_of: pd.Timestamp, release) -> pd.Timestamp:
    """A live claim's last snapshot: `as_of`, or the day before its earnings release when that is earlier (as for development)."""
    return min(_day(as_of), _day(release) - pd.Timedelta(days=1)) if pd.notna(release) else _day(as_of)


def snapshots(X: pd.DataFrame, cal: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """The snapshot table (i, tau, days_to_release, is_t0, point): development claims when `as_of` is None, else live claims. A withdrawn
    claim (column `withdrawn`) is open only before its withdrawal, its `resolved_at`: its snapshots on or after that day are left out,
    so at each point only the claims still open are scored (protocol section 4)."""
    rows = []
    wd = X.withdrawn.astype(bool) if "withdrawn" in X.columns else pd.Series(False, index=X.index)
    for i, r in X.iterrows():
        if as_of is None:
            dates = snapshot_dates(r.t0_date, cal.at[i, "release"])
            if wd.at[i]:
                dates = [(tau, d) for tau, d in dates if tau < _day(r.resolved_at)]
            rows += [(i, tau, d) for tau, d in dates]
        else:
            end = live_end(as_of, cal.at[i, "release"] if "release" in cal.columns else pd.NaT)
            rows += [(i, tau, np.nan) for tau in live_dates(r.t0_date, end)]
    S = pd.DataFrame(rows, columns=["i", "tau", "days_to_release"])
    S["is_t0"] = S.tau.to_numpy() == X.loc[S.i, "t0_date"].dt.normalize().to_numpy()
    point = pd.Series(None, index=S.index, dtype=object)
    ev = S.days_to_release.isin(EVAL_DAYS)
    point[ev] = S.days_to_release[ev].astype(int).astype(str)
    point[S.is_t0] = "t0"
    S["point"] = point
    return S


# ---- feature blocks -------------------------------------------------------------------------------------------------------------
def threshold_level(r) -> float:
    """The threshold in the claim's own units (dollars for level, percent for growth)."""
    return r.guided_low - r.tolerance if r.side == "ge" else r.guided_high + r.tolerance


def rel_to(quantity: str, value: float, thr: float) -> float:
    """A value relative to the threshold, in surprise units (percent of the threshold for level, points for growth)."""
    return 100.0 * (value / thr - 1.0) if quantity == "level" else value - thr


def time_block(S: pd.DataFrame, X: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    tau, t0 = S.tau.to_numpy(), X.loc[S.i, "t0_date"].dt.normalize().to_numpy()
    ps, pe = cal.loc[S.i, "period_start"].to_numpy(), cal.loc[S.i, "period_end"].to_numpy()
    day = np.timedelta64(1, "D")
    return pd.DataFrame({"days_since_t0": (tau - t0) / day, "days_to_period_end": (pe - tau) / day,
                         "frac_elapsed": np.clip((tau - ps) / (pe - ps), 0, 1.5)}, index=S.index)


def mention_table(rows: pd.DataFrame) -> pd.DataFrame:
    """Mentions that can link to a claim: rows of the claim's metric family with both bounds, by acceptance date."""
    m = rows[(rows.metric_family == METRIC_FAMILY) & rows.guided_low.notna() & rows.guided_high.notna()]
    m = m.assign(mid=(m.guided_low + m.guided_high) / 2.0, known=pd.to_datetime(m.t0_date).dt.normalize())
    return m.sort_values(["known", "proposition_id"], kind="mergesort")[
        ["proposition_id", "cik", "target_label", "quantity", "op", "guided_low", "guided_high", "mid", "known"]]


def _later(groups: dict, r) -> pd.DataFrame:
    g = groups.get((r.cik, r.target_label, r.quantity))
    return g[g.known > _day(r.t0_date)] if g is not None else None


def _same(later: pd.DataFrame, r) -> np.ndarray:
    return ((later.op == r.op) & np.isclose(later.guided_low, r.guided_low) & np.isclose(later.guided_high, r.guided_high)).to_numpy()


def guide_block(S: pd.DataFrame, X: pd.DataFrame, M: pd.DataFrame) -> pd.DataFrame:
    """Later mentions of the same (cik, target, quantity) accepted by tau. `g_known` is the acceptance date of the last one used."""
    groups = {k: g for k, g in M.groupby(["cik", "target_label", "quantity"])}
    out = np.full((len(S), len(GUIDE)), np.nan)
    known = np.full(len(S), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    for i, idx in S.groupby("i").indices.items():
        r = X.loc[i]
        thr, later = threshold_level(r), _later(groups, r)
        lt = later.known.to_numpy() if later is not None else np.array([], dtype="datetime64[ns]")
        same = _same(later, r) if later is not None else np.array([], dtype=bool)
        mids = later.mid.to_numpy() if later is not None else np.array([])
        for j in idx:
            tau = S.tau.iat[j]
            k = int(np.searchsorted(lt, np.datetime64(tau), side="right"))
            if k == 0:
                out[j] = [0, 0, rel_to(r.quantity, r.midpoint, thr), (tau - _day(r.t0_date)).days, 0, 0]
                continue
            last_mid, prev_mid = mids[k - 1], (mids[k - 2] if k >= 2 else r.midpoint)
            out[j] = [int(same[:k].sum()), int((~same[:k]).sum()), rel_to(r.quantity, last_mid, thr), (tau - pd.Timestamp(lt[k - 1])).days,
                      float(np.sign(np.round(last_mid - prev_mid, 9))), rel_to(r.quantity, min(mids[:k].min(), r.midpoint), thr)]
            known[j] = lt[k - 1]
    D = pd.DataFrame(out, columns=GUIDE, index=S.index)
    D["g_known"] = known
    return D


def _known_by(rev: dict, tau):
    """A test for (fiscal year, quarter): reported and public by tau."""
    return lambda y, k: (y, k) in rev and rev[(y, k)][1] <= tau


def own_block(S: pd.DataFrame, X: pd.DataFrame, cal: pd.DataFrame, Q: pd.DataFrame) -> pd.DataFrame:
    """The company's quarters known by tau: latest growth, growth still needed, and for full-year targets the nowcast. `o_known` is
    the latest known date of the quarters used."""
    byc = {c: g for c, g in Q.groupby("cik")}
    out = np.full((len(S), len(OWN)), np.nan)
    known = np.full(len(S), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    for i, idx in S.groupby("i").indices.items():
        r, c = X.loc[i], cal.loc[i]
        g = byc.get(r.cik)
        if g is None or pd.isna(c.fy):
            continue
        fy, fq, thr = int(c.fy), int(c.fq), threshold_level(r)
        rev = {(y, k): (v, d) for y, k, v, d in zip(g.fy, g.fq, g.rev, g.known)}
        gk = g.sort_values("known", kind="mergesort")
        kd, yoy = gk.known.to_numpy(), gk.yoy.to_numpy()
        for j in idx:
            tau = np.datetime64(S.tau.iat[j])
            n = int(np.searchsorted(kd, tau, side="right"))
            latest = yoy[:n][~np.isnan(yoy[:n])]
            row = [latest[-1] if len(latest) else np.nan, 0, np.nan, np.nan, np.nan, np.nan,
                   (S.tau.iat[j] - pd.Timestamp(kd[n - 1])).days if n else np.nan]
            if n:
                known[j] = kd[n - 1]
            ok = _known_by(rev, tau)
            if bool(r.target_is_fy):
                k = 0
                while k < 3 and ok(fy, k + 1):
                    k += 1
                prev = [rev[(fy - 1, q)][0] if ok(fy - 1, q) else np.nan for q in (1, 2, 3, 4)]
                row[1] = k
                if not np.isnan(prev).any():
                    fy_prev = float(np.sum(prev))
                    thr_fy = thr if r.quantity == "level" else fy_prev * (1 + thr / 100.0)
                    ytd = sum(rev[(fy, q)][0] for q in range(1, k + 1))
                    ytd_prev, rest_prev = float(np.sum(prev[:k])), float(np.sum(prev[k:]))
                    row[3] = 100.0 * ((thr_fy - ytd) / rest_prev - 1.0)
                    if k:
                        row[2] = 100.0 * (ytd / ytd_prev - 1.0)
                        row[5] = rel_to("level", ytd + rest_prev * ytd / ytd_prev, thr_fy)
                        row[4] = row[2] - row[3]
                    elif not np.isnan(row[0]):
                        row[4] = row[0] - row[3]
            else:
                base = rev[(fy - 1, fq)][0] if ok(fy - 1, fq) else np.nan
                row[3] = (100.0 * (thr / base - 1.0) if base == base else np.nan) if r.quantity == "level" else thr
                if not np.isnan(row[0]) and not np.isnan(row[3]):
                    row[4] = row[0] - row[3]
            out[j] = row
    D = pd.DataFrame(out, columns=OWN, index=S.index)
    D["o_known"] = known
    return D


def peer_block(S: pd.DataFrame, X: pd.DataFrame, cal: pd.DataFrame, Q: pd.DataFrame, sic2: dict) -> pd.DataFrame:
    """Single-quarter targets: other companies' revenue shocks for the same calendar quarter, known by tau, by SIC2, SIC division and
    market (peers reported, their mean shock). NaN for full-year targets. `pq_known` is the latest known date used."""
    qe = Q.dropna(subset=["shock"])[["cik", "period_end", "known", "shock"]].copy()
    qe["s2"] = qe.cik.map(lambda c: str(sic2.get(c)))
    qe["s1"] = qe.s2.str[0]
    out = np.full((len(S), len(PEER)), np.nan)
    known = np.full(len(S), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    win = pd.Timedelta(days=PEER_DAYS)
    for i, idx in S.groupby("i").indices.items():
        r, E = X.loc[i], cal.at[i, "period_end"]
        if bool(r.target_is_fy) or pd.isna(E):
            continue
        s2 = str(sic2.get(r.cik))
        e = qe[(qe.cik != r.cik) & ((qe.period_end - E).abs() <= win)]
        for j in idx:
            ek = e[e.known <= S.tau.iat[j]]
            vals = []
            for tier, lab in (("s2", s2), ("s1", s2[0]), ("mkt", None)):
                et = ek if lab is None else ek[ek[tier] == lab]
                vals += [et.cik.nunique(), et.groupby("cik").shock.mean().mean() if len(et) else np.nan]
            out[j] = vals
            if len(ek):
                known[j] = ek.known.max()
    D = pd.DataFrame(out, columns=PEER, index=S.index)
    D["pq_known"] = known
    return D


def events(X: pd.DataFrame, M: pd.DataFrame, Q: pd.DataFrame, i, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    """What became public for claim i in (start, end]: later mentions (`guidance_reaffirmed` / `guidance_updated`, source = the
    mention's proposition id) and the company's reported quarters (`quarter_reported`, source = the accession). Newest first."""
    r = X.loc[i]
    out = []
    g = M[(M.cik == r.cik) & (M.target_label == r.target_label) & (M.quantity == r.quantity) & (M.known > _day(r.t0_date))
          & (M.known > start) & (M.known <= end)]
    for k, s in zip(g.itertuples(), _same(g, r)):
        out.append({"date": k.known.date().isoformat(), "kind": "guidance_reaffirmed" if s else "guidance_updated",
                    "source_id": k.proposition_id})
    q = Q[(Q.cik == r.cik) & (Q.known > start) & (Q.known <= end)]
    for k in q.itertuples():
        out.append({"date": pd.Timestamp(k.known).date().isoformat(), "kind": "quarter_reported", "source_id": k.accession})
    return sorted(out, key=lambda e: (e["date"], e["kind"], str(e["source_id"])), reverse=True)


KNOWN = ("g_known", "o_known", "pq_known")


def check_point_in_time(D: pd.DataFrame) -> None:
    """Every block's known date is on or before its snapshot date; raises on the first block that breaks it."""
    for c in KNOWN:
        bad = D[c].notna() & (D[c] > D.tau)
        if bad.any():
            raise AssertionError(f"{c}: {int(bad.sum())} snapshots use information dated after the snapshot")


def build(X: pd.DataFrame, rows: pd.DataFrame, cal: pd.DataFrame, Q: pd.DataFrame, sic2: dict, nums: list[str],
          as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """The snapshot table with every feature. Stops if a feature is dated after its snapshot, or (development) if a snapshot is not
    before its release and its outcome."""
    S = snapshots(X, cal, as_of)
    if as_of is None:
        rel, res = cal.loc[S.i, "release"].to_numpy(), X.loc[S.i, "resolved_at"].dt.normalize().to_numpy()
        if not ((S.tau.to_numpy() < rel) & (S.tau.to_numpy() < res)).all():
            raise AssertionError("a development snapshot is on or after its release or its outcome")
    M = mention_table(rows)
    blocks = [S, time_block(S, X, cal), guide_block(S, X, M), own_block(S, X, cal, Q), peer_block(S, X, cal, Q, sic2)]
    D = pd.concat(blocks, axis=1)
    check_point_in_time(D)
    t0 = [c for c in nums if c not in D.columns]
    cols = list(dict.fromkeys(CATS + t0 + ["proposition_id", "cik", "year", "target_is_fy", "quantity", "t0_date", "resolved_at"]
                              + [c for c in ("fulfilled", "withdrawn") if c in X.columns]))
    D = D.join(X[[c for c in cols if c not in D.columns]], on="i")
    if (D.t0_date.dt.normalize() > D.tau).any():
        raise AssertionError("a snapshot before its claim's t0")
    return D


# ---- model ----------------------------------------------------------------------------------------------------------------------
def weights(d: pd.DataFrame) -> np.ndarray:
    """Each claim's snapshots weigh 1 in total."""
    return (1.0 / d.groupby("i").i.transform("size")).to_numpy()


def _cal_features(p: np.ndarray, how: str) -> np.ndarray:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))[:, None] if how == "platt" else np.column_stack([np.log(p), -np.log(1 - p)])


def fit_calibration(p: np.ndarray, y: np.ndarray, w: np.ndarray, how: str) -> dict:
    """Platt (logistic on logit p) or beta calibration (logistic on log p and -log(1 - p)), weighted; returned as coefficients."""
    from sklearn.linear_model import LogisticRegression
    lr = LogisticRegression(C=1e4, max_iter=2000).fit(_cal_features(p, how), y, sample_weight=w)
    return {"how": how, "coef": [float(v) for v in lr.coef_[0]], "intercept": float(lr.intercept_[0])}


def apply_calibration(p: np.ndarray, c: dict) -> np.ndarray:
    z = _cal_features(p, c["how"]) @ np.array(c["coef"]) + c["intercept"]
    return 1.0 / (1.0 + np.exp(-z))


class KindModel:
    """One claim kind's model: LightGBM per seed on the training snapshots, a calibration on the calibration snapshots of the mean
    raw probability."""

    def __init__(self, kind: str, nums: list[str]):
        if kind not in ("fy", "q"):
            raise ValueError(kind)
        self.kind, self.nums = kind, list(nums)
        self.how, self.mono = ("beta", True) if kind == "fy" else ("platt", False)

    def _train_rows(self, d: pd.DataFrame) -> pd.DataFrame:
        return d[d.target_is_fy.astype(bool)] if self.kind == "fy" else d   # full-year model: full-year claims; single-quarter: all

    def fit(self, train: pd.DataFrame, calib: pd.DataFrame, seeds=SEEDS) -> "KindModel":
        import lightgbm as lgb
        tr, ca = self._train_rows(train), self._train_rows(calib)
        self.prep = models.Prep(CATS, self.nums).fit(tr)
        Z = self.prep.transform(tr)
        extra = ({"monotone_constraints": [MONO.get(c, 0) for c in Z.columns], "monotone_constraints_method": "advanced"}
                 if self.mono else {})
        self.boosters = [lgb.LGBMClassifier(objective="binary", random_state=s, verbose=-1, n_jobs=1, **LGBM, **extra)
                         .fit(Z, tr.fulfilled.astype(int), sample_weight=weights(tr)).booster_ for s in seeds]
        self.seeds = list(seeds)
        self.calibration = fit_calibration(self.raw(ca), ca.fulfilled.astype(int).to_numpy(), weights(ca), self.how)
        self.n_train, self.n_calib = int(tr.i.nunique()), int(ca.i.nunique())
        return self

    def raw(self, d: pd.DataFrame) -> np.ndarray:
        Z = self.prep.transform(d)
        return np.mean([b.predict(Z) for b in self.boosters], axis=0)

    def predict(self, d: pd.DataFrame) -> np.ndarray:
        return apply_calibration(self.raw(d), self.calibration) if len(d) else np.array([])

    def save(self, out: Path) -> dict:
        out.mkdir(parents=True, exist_ok=True)
        files = []
        for s, b in zip(self.seeds, self.boosters):
            f = out / f"{self.kind}_seed{s}.txt"
            b.save_model(str(f))
            files.append(f.name)
        return {"kind": self.kind, "nums": self.nums, "cats": CATS, "prep": self.prep.to_dict(), "seeds": self.seeds,
                "boosters": files, "calibration": self.calibration, "monotone": self.mono, "lgbm": LGBM,
                "n_train_claims": self.n_train, "n_calib_claims": self.n_calib}

    @classmethod
    def load(cls, out: Path, meta: dict) -> "KindModel":
        """The model `save(out)` wrote, from its directory and the dict `save` returned. Stops if the categoricals or the LightGBM
        settings differ from this code's."""
        import lightgbm as lgb
        if list(meta["cats"]) != list(CATS) or meta["lgbm"] != LGBM:
            raise AssertionError("the saved model's categoricals or LightGBM settings differ from this code's")
        m = cls(meta["kind"], meta["nums"])
        m.prep = models.Prep.from_dict(meta["prep"])
        m.boosters = [lgb.Booster(model_file=str(Path(out) / f)) for f in meta["boosters"]]
        m.seeds, m.calibration = list(meta["seeds"]), dict(meta["calibration"])
        m.n_train, m.n_calib = int(meta["n_train_claims"]), int(meta["n_calib_claims"])
        return m


def fit_pair(D: pd.DataFrame, X: pd.DataFrame, train: pd.Series, calib: pd.Series, qn: list[str], seeds=SEEDS) -> dict:
    """The full-year and single-quarter models fitted on the snapshots of the claims in `train`, calibrated on those in `calib`."""
    tr, ca = D[D.i.isin(X.index[train])], D[D.i.isin(X.index[calib])]
    return {"fy": KindModel("fy", FY_NUMS).fit(tr, ca, seeds), "q": KindModel("q", qn).fit(tr, ca, seeds)}


def predict_pair(models_: dict, d: pd.DataFrame) -> np.ndarray:
    p = np.full(len(d), np.nan)
    fy = d.target_is_fy.astype(bool).to_numpy()
    if fy.any():
        p[fy] = models_["fy"].predict(d[fy])
    if (~fy).any():
        p[~fy] = models_["q"].predict(d[~fy])
    return p


# ---- development evaluation ----------------------------------------------------------------------------------------------------
def rolling(D: pd.DataFrame, X: pd.DataFrame, qn: list[str], seeds=SEEDS) -> pd.DataFrame:
    """Out-of-fold P(fulfilled) for the evaluation snapshots of every claim issued in a fold year (`dataset.folds`), with the fold's
    base rates (pooled and per kind, from the claims the fold may use)."""
    parts = []
    for y, f in dataset.folds(X).items():
        te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
        if te.empty:
            continue
        m = fit_pair(D, X, f["train"], f["calib"], qn, seeds)
        known = X[f["train"] | f["calib"]]
        T = te[["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "quantity", "fulfilled", "g_n_update"]
               + (["withdrawn"] if "withdrawn" in te.columns else [])].copy()
        T["p_dynamic"] = predict_pair(m, te)
        T["fold"] = y
        T["b2_p"] = float(known.fulfilled.mean())
        rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
        T["b2_kind_p"] = T.target_is_fy.astype(bool).map(rate).astype(float)
        parts.append(T)
    return pd.concat(parts, ignore_index=True)


def ece(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    q = np.clip((p * bins).astype(int), 0, bins - 1)
    return float(sum(abs(p[q == b].mean() - y[q == b].mean()) * (q == b).mean() for b in range(bins) if (q == b).any()))


def cluster_ci(d: np.ndarray, cik: np.ndarray, n: int, seed: int) -> list[float]:
    """Mean of `d` with a 95% interval from company-clustered bootstrap resamples."""
    g = pd.DataFrame({"d": d, "c": cik}).groupby("c").d.agg(["sum", "count"])
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(g), np.full(len(g), 1 / len(g)), size=n)
    st = (w @ g["sum"].to_numpy()) / (w @ g["count"].to_numpy())
    return [float(g["sum"].sum() / g["count"].sum()), float(np.percentile(st, 2.5)), float(np.percentile(st, 97.5))]


def point_metrics(s: pd.DataFrame, n_boot: int, seed: int) -> dict:
    from sklearn.metrics import roc_auc_score
    y = s.fulfilled.astype(int).to_numpy()
    br = {c: (s[c].to_numpy() - y) ** 2 for c in ("p_dynamic", "p_t0", "b2_p", "b2_kind_p")}
    two = len(np.unique(y)) == 2
    return {"n_snapshots": int(len(s)), "n_claims": int(s.i.nunique()), "n_companies": int(s.cik.nunique()),
            "fulfilled_rate": float(y.mean()),
            "brier": {"dynamic": float(br["p_dynamic"].mean()), "t0_predictor": float(br["p_t0"].mean()),
                      "base_rate": float(br["b2_p"].mean()), "base_rate_by_kind": float(br["b2_kind_p"].mean())},
            "d_brier_dynamic_vs_t0_predictor": cluster_ci(br["p_dynamic"] - br["p_t0"], s.cik.to_numpy(), n_boot, seed),
            "d_brier_dynamic_vs_base_rate_by_kind": cluster_ci(br["p_dynamic"] - br["b2_kind_p"], s.cik.to_numpy(), n_boot, seed),
            "auc": {"dynamic": float(roc_auc_score(y, s.p_dynamic)) if two else None,
                    "t0_predictor": float(roc_auc_score(y, s.p_t0)) if two else None},
            "ece_dynamic": ece(s.p_dynamic.to_numpy(), y)}


def metrics(T: pd.DataFrame, n_boot: int = 1000, seed: int = models.SEED) -> dict:
    """Per evaluation point, for all claims, full-year, single-quarter, and full-year snapshots whose claim was not yet revised
    (`g_n_update` 0; once revised, the revision gives the answer away)."""
    groups = {"all": T, "full_year": T[T.target_is_fy.astype(bool)], "single_quarter": T[~T.target_is_fy.astype(bool)],
              "full_year_not_revised": T[T.target_is_fy.astype(bool) & (T.g_n_update == 0)]}
    out: dict = {}
    for name, g in groups.items():
        out[name] = {}
        for pt in POINTS:
            s = g[g.point == pt]
            if len(s) >= 30:
                out[name][pt] = point_metrics(s, n_boot, seed)
    return out


# ---- live predictions -----------------------------------------------------------------------------------------------------------
def live_table(Dl: pd.DataFrame, Xl: pd.DataFrame, M: pd.DataFrame, Q: pd.DataFrame, models_: dict, model_version: str,
               released: pd.Series | None = None) -> pd.DataFrame:
    """One row per live claim (first issue): P(fulfilled) at its latest snapshot, the previous snapshot, what changed in between,
    and the weekly history since t0. `released_on`: the earnings release of the target period when it is already public (the claim
    stays open until its XBRL report); its snapshots stop the day before."""
    Dl = Dl.assign(p=predict_pair(models_, Dl)) if len(Dl) else Dl.assign(p=[])
    rows = []
    for i, g in Dl.sort_values("tau").groupby("i"):
        r, last = Xl.loc[i], g.iloc[-1]
        prev = g.iloc[-2] if len(g) >= 2 else None
        start = prev.tau if prev is not None else _day(r.t0_date) - pd.Timedelta(days=1)
        rows.append({"first_issue_id": r.proposition_id, "cik": r.cik, "kind": "full_year" if bool(r.target_is_fy) else "single_quarter",
                     "status": "available", "as_of": last.tau.date().isoformat(), "p_fulfilled": float(last.p),
                     "previous_as_of": prev.tau.date().isoformat() if prev is not None else None,
                     "previous_p_fulfilled": float(prev.p) if prev is not None else None,
                     "changes": json.dumps(events(Xl, M, Q, i, start, last.tau)),
                     "history": json.dumps([{"as_of": t.date().isoformat(), "p_fulfilled": round(float(p), 6)} for t, p in zip(g.tau, g.p)]),
                     "released_on": (released[i].date().isoformat() if released is not None and pd.notna(released.get(i)) else None),
                     "model_version": model_version, "label_run_id": r.label_run_id})
    return pd.DataFrame(rows)


# ---- run ------------------------------------------------------------------------------------------------------------------------
def revenue_only(X: pd.DataFrame, counts: dict, name: str) -> pd.DataFrame:
    counts[f"{name}_by_metric_family"] = X.metric_family.value_counts(dropna=False).to_dict()
    return X[X.metric_family == METRIC_FAMILY]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.dynamic")
    ap.add_argument("--labels", required=True, help="label store labels.parquet (ADR-0023)")
    ap.add_argument("--processed-dir", required=True, help="the label store's processed run (adds filings.parquet to the t0 inputs)")
    ap.add_argument("--records", nargs="+", required=True, help="extraction record files (globs)")
    ap.add_argument("--features", choices=list(features.VARIANTS), default="base", help="t0 features of the single-quarter model")
    ap.add_argument("--macro-dir", default="ingest_outputs/macro_rt", help="used only with --features base+macro")
    ap.add_argument("--no-peer", action="store_true", help="variant without the peer block")
    ap.add_argument("--as-of", default=None, help="live snapshots up to this date (default: the processed run's last acceptance date)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--withdrawn", choices=("drop", "not_fulfilled"), default="drop",
                    help="drop (the M4-11 runs before 2026-11-21): withdrawn claims left out; not_fulfilled (protocol section 2, "
                         "ADR-0035): kept as not fulfilled, open until their withdrawal")
    a = ap.parse_args(argv)
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    run_id = a.run_id or out.name
    model_version = f"m4-11-dynamic:{run_id}"
    log_before = predictor.heldout_log_lines()
    recs_paths = sorted(p for g in a.records for p in glob.glob(g))
    P = Path(a.processed_dir)

    dev, dcounts, drecs, drows = dataset.development_claims(a.labels, recs_paths, a.withdrawn)
    live, lcounts, lrecs, lrows = dataset.live_claims(a.labels, recs_paths)
    counts: dict = {"development": dcounts, "live": lcounts}
    dev, live = revenue_only(dev, counts, "development_claims"), revenue_only(live, counts, "live_claims")
    macro_dir = a.macro_dir if a.features == "base+macro" else None
    Xd = features.build(dev.reset_index(drop=True), drecs, str(P), macro_dir)
    Xl = features.build(live.reset_index(drop=True), lrecs, str(P), macro_dir, history=dev)
    dataset.assert_point_in_time(Xd, predictor.known_cols(Xd))
    dataset.assert_point_in_time(Xl, predictor.known_cols(Xl), live=True)

    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    dim = pd.read_parquet(P / "dim_company.parquet")
    Q = quarters(pd.read_parquet(P / "fin_periods.parquet"))
    sic2 = dict(zip(dim.cik, dim.sic2))
    as_of = _day(a.as_of) if a.as_of else _day(pd.to_datetime(filings.t0_date).max())
    qn = q_nums(a.features, peer=not a.no_peer)

    cal_d = calendar(Xd, dim, release_dates(filings))
    Xd, cal_d, counts["withdrawn_without_release"] = drop_without_release(Xd, cal_d)
    Dd = build(Xd, drows, cal_d, Q, sic2, qn)
    counts["development_snapshots"] = {"claims": int(Dd.i.nunique()), "snapshots": int(len(Dd)),
                                       "claims_without_snapshot": int(len(Xd) - Dd.i.nunique()),
                                       "release_basis": cal_d.release_basis.value_counts().to_dict(),
                                       "evaluation_points": Dd.point.value_counts().to_dict()}
    print(f"development: {counts['development_snapshots']} ({time.time() - t_start:.0f} s)", flush=True)

    T = rolling(Dd, Xd, qn)
    R0 = predictor.rolling(Xd, features.VARIANTS[a.features])          # the t0 predictor (M3-04 v0) on the same claims, out of fold
    T["p_t0"] = T.i.map(R0.p_fulfilled).to_numpy()
    T["claim_id"] = T.proposition_id
    T.to_parquet(out / "rolling_dynamic.parquet")                     # development only: for reports, never served
    M = metrics(T, a.bootstrap)
    (out / "metrics.json").write_text(json.dumps(M, indent=2))
    print(json.dumps({g: {p: M[g][p]["brier"] for p in REPORT_POINTS if p in M[g]} for g in M}, indent=1), flush=True)

    final = dataset.folds(Xd, years=(2025,))[2025]                   # train: resolved before 2024; calibrate: resolved in 2024
    fm = fit_pair(Dd, Xd, final["train"], final["calib"], qn)
    cal_l = calendar(Xl, dim, release_dates(filings), live=True)
    Dl = build(Xl, lrows, cal_l, Q, sic2, qn, as_of=as_of)
    L = live_table(Dl, Xl, mention_table(lrows), Q, fm, model_version, released=cal_l.release)
    if len(L):
        L = L.merge(dataset.mentions(lrows, Xl), on="first_issue_id", how="left")
    L.to_parquet(out / "predictions_dynamic.parquet")
    spec = {k: m.save(out / "model") for k, m in fm.items()}
    (out / "model" / "config.json").write_text(json.dumps({"model_version": model_version, "kinds": spec}, indent=2))

    label_runs = sorted(set(Xd.label_run_id.dropna()) | set(Xl.label_run_id.dropna()))
    inputs = {"labels": predictor.sha256(a.labels), **{f: predictor.sha256(P / f) for f in
              ("filings.parquet", "fin_periods.parquet", "dim_company.parquet", "filing_context.parquet", "sentences.parquet")},
              "records": {p: predictor.sha256(p) for p in recs_paths}}
    run = {"run_id": run_id, "model_version": model_version, "stage": "M4-11 dynamic probability", "as_of": as_of.date().isoformat(),
           "config": {"features": a.features, "peer": not a.no_peer, "fy_nums": FY_NUMS, "q_nums": qn, "cats": CATS, "lgbm": LGBM,
                      "monotone": MONO, "seeds": list(SEEDS), "eval_days": list(EVAL_DAYS), "step_days": STEP_DAYS,
                      "metric_family": METRIC_FAMILY, "bootstrap": a.bootstrap, "withdrawn": a.withdrawn},
           "label_run_ids": label_runs, "processed_dir": str(P), "input_sha256": inputs, **predictor.git_state(),
           "counts": {**counts, "live_snapshots": int(len(Dl)), "live_claims_predicted": int(len(L.first_issue_id.unique()) if len(L) else 0),
                      "live_claims_released": int(cal_l.release.notna().sum()),
                      "rolling_rows": int(len(T))},
           "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()},
           "seconds": round(time.time() - t_start, 1)}
    if run["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(run, indent=2, default=str))
    print(f"done in {run['seconds']} s -> {out}: {len(T)} evaluation rows, {len(L)} live prediction rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
