"""Forward-looking XBRL indicators per snapshot (block `fwdxbrl`; research, development only; no analyst data).

Inputs: facts_first.parquet from extract_facts.py (first-filed value per (cik, tag, end), known = its filed date) and the shared
cache (claims, snapshots, quarters). For every snapshot (sid, claim i, date tau) only facts with known <= tau are used:
  - contract liabilities (CL): the series chosen among, in priority order, ContractWithCustomerLiability (total);
    ...Current + ...Noncurrent (summed only where both exist for the same period end); ...Current; DeferredRevenue (total);
    DeferredRevenueCurrent + DeferredRevenueNoncurrent; DeferredRevenueCurrent. At tau the series with the latest period end known
    wins; ties go to the series that also has a year-earlier value known by tau, then to priority. Level and YoY come from the same
    series, so a sum is never compared with a current-only value;
  - remaining performance obligations (RPO): RevenueRemainingPerformanceObligation;
  - receivables: AccountsReceivableNetCurrent; inventory: InventoryNet.
The year-earlier value is the same series' period end within 20 days of end - 365 days, known by tau. Revenue comes from the cache's
first-reported quarters (quarters.parquet, known = XBRL filing date): the quarter whose period end matches the balance-sheet end
(within 10 days), known by tau, and its YoY growth against the same fiscal quarter a year earlier, also known by tau. Growth is log growth in percent
(100 ln(x_t / x_t-1)); a gap of two growths is the log change of their ratio.
Values older than 400 days at tau count as stale (feature NaN; the 'has' flag stays 1).

Writes (to --out-dir): diag.parquet (every column, one row per sid) and one feature block per variant:
  features.parquet     v1 core (the brief's list)
  features_v2.parquet  v1 + CL/RPO growth relative to the growth the claim still needs (o_req_growth of the cache)
  features_v3.parquet  CL/RPO only (no receivables/inventory)
  features_v4.parquet  changes only (YoY growth, gaps vs revenue growth, vs needed growth; no flags, no level ratios)
  features_v5.parquet  post hoc (selected on the selection folds): has RPO, CL growth, CL gap, receivables gap
Each block: sid, fx_* features, fwdxbrl_known = the latest known date of anything the row's features used (NaT if none)."""
from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

DAY = np.timedelta64(1, "D")
YOY_TOL, MATCH_TOL, STALE = 20, 10, 400
CL_SERIES = [("cwcl_tot", ["ContractWithCustomerLiability"]),
             ("cwcl_cn", ["ContractWithCustomerLiabilityCurrent", "ContractWithCustomerLiabilityNoncurrent"]),
             ("cwcl_c", ["ContractWithCustomerLiabilityCurrent"]),
             ("dr_tot", ["DeferredRevenue"]),
             ("dr_cn", ["DeferredRevenueCurrent", "DeferredRevenueNoncurrent"]),
             ("dr_c", ["DeferredRevenueCurrent"])]
OTHER = {"rpo": ["RevenueRemainingPerformanceObligation"], "ar": ["AccountsReceivableNetCurrent"], "inv": ["InventoryNet"]}

V1 = ["fx_has_cl", "fx_has_rpo", "fx_has_ar", "fx_has_inv", "fx_cl_to_rev", "fx_cl_yoy", "fx_cl_gap", "fx_rpo_to_rev",
      "fx_rpo_yoy", "fx_rpo_to_thr", "fx_ar_gap", "fx_inv_gap"]
V2 = V1 + ["fx_cl_req", "fx_rpo_req"]
V3 = ["fx_has_cl", "fx_has_rpo", "fx_cl_to_rev", "fx_cl_yoy", "fx_cl_gap", "fx_rpo_to_rev", "fx_rpo_yoy", "fx_rpo_to_thr"]
# changes only: no flags and no level ratios (company-stable features a tree can use to recognise a company)
V4 = ["fx_cl_yoy", "fx_cl_gap", "fx_rpo_yoy", "fx_ar_gap", "fx_inv_gap", "fx_cl_req", "fx_rpo_req"]
# post hoc, SELECTED ON THE SAME SELECTION FOLDS: the features whose residual coefficient beyond logit(p_dynamic) excluded 0 for
# single-quarter claims at 30 days (diagnostics.py); optimistic by construction
V5 = ["fx_has_rpo", "fx_cl_yoy", "fx_cl_gap", "fx_ar_gap"]
# which known-date columns each feature depends on
DEPS = {"fx_has_cl": ["k_has_cl"], "fx_has_rpo": ["k_has_rpo"], "fx_has_ar": ["k_has_ar"], "fx_has_inv": ["k_has_inv"],
        "fx_cl_to_rev": ["k_cl_lvl", "k_cl_rev"], "fx_cl_yoy": ["k_cl_lvl", "k_cl_prev"],
        "fx_cl_gap": ["k_cl_lvl", "k_cl_prev", "k_cl_revyoy"], "fx_rpo_to_rev": ["k_rpo_lvl", "k_rpo_rev"],
        "fx_rpo_yoy": ["k_rpo_lvl", "k_rpo_prev"], "fx_rpo_to_thr": ["k_rpo_lvl"],
        "fx_ar_gap": ["k_ar_lvl", "k_ar_prev", "k_ar_revyoy"], "fx_inv_gap": ["k_inv_lvl", "k_inv_prev", "k_inv_revyoy"],
        "fx_cl_req": ["k_cl_lvl", "k_cl_prev", "o_known"], "fx_rpo_req": ["k_rpo_lvl", "k_rpo_prev", "o_known"]}
VARIANTS = {"features.parquet": V1, "features_v2.parquet": V2, "features_v3.parquet": V3, "features_v4.parquet": V4, "features_v5.parquet": V5}


class Series:
    """One company's first-filed values of one definition, sorted by period end."""

    def __init__(self, end, val, known):
        o = np.argsort(end, kind="mergesort")
        self.end, self.val, self.known = end[o], val[o], known[o]

    def latest(self, tau):
        """Index of the latest period end among values known by tau, else -1."""
        k = np.flatnonzero(self.known <= tau)
        return int(k[-1]) if len(k) else -1

    def first_known(self):
        return self.known.min() if len(self.known) else None

    def prior(self, tau, j):
        """Index of the value one year before end[j] (within YOY_TOL days), known by tau, else -1."""
        tgt = self.end[j] - 365 * DAY
        diff = np.abs((self.end - tgt) / DAY)
        ok = (self.known <= tau) & (diff <= YOY_TOL)
        if not ok.any():
            return -1
        k = np.flatnonzero(ok)
        return int(k[np.argmin(diff[k])])


def build_series(F: pd.DataFrame, tags: list[str]) -> Series | None:
    parts = [F[F.tag == t].set_index("end")[["val", "known"]] for t in tags]
    if any(p.empty for p in parts):
        return None
    S = parts[0]
    for p in parts[1:]:
        S = S.join(p, how="inner", rsuffix="_b")
        if S.empty:
            return None
        S = pd.DataFrame({"val": S.val + S.val_b, "known": np.maximum(S.known.to_numpy(), S.known_b.to_numpy())}, index=S.index)
    return Series(S.index.to_numpy().astype("datetime64[ns]"), S.val.to_numpy(float), S.known.to_numpy().astype("datetime64[ns]"))


class Revenue:
    """One company's first-reported quarterly revenue (cache/quarters.parquet)."""

    def __init__(self, g: pd.DataFrame):
        self.pe = g.period_end.to_numpy().astype("datetime64[ns]")
        self.rev = g.rev.to_numpy(float)
        self.known = g.known.to_numpy().astype("datetime64[ns]")
        self.key = {(int(y), int(q)): k for k, (y, q) in enumerate(zip(g.fy, g.fq))}
        self.fyq = list(zip(g.fy.astype(int), g.fq.astype(int)))

    def match(self, tau, end):
        """Index of the quarter ending within MATCH_TOL days of `end`, known by tau, else -1."""
        diff = np.abs((self.pe - end) / DAY)
        ok = (self.known <= tau) & (diff <= MATCH_TOL)
        if not ok.any():
            return -1
        k = np.flatnonzero(ok)
        return int(k[np.argmin(diff[k])])

    def latest(self, tau):
        ok = self.known <= tau
        if not ok.any():
            return -1
        k = np.flatnonzero(ok)
        return int(k[np.argmax(self.pe[k])])

    def yoy(self, tau, k):
        """(YoY growth in percent, known date of the prior-year quarter) for quarter k, both known by tau; else (nan, None)."""
        y, q = self.fyq[k]
        p = self.key.get((y - 1, q))
        if p is None or self.known[p] > tau or not self.rev[p] > 0:
            return np.nan, None
        return _g(self.rev[k], self.rev[p]), self.known[p]


def _g(a, b):
    """Log growth in percent, 100 ln(a / b): symmetric, no tiny-base blow-ups; gaps of two log growths = the log change of a
    ratio (e.g. receivables / revenue)."""
    return 100.0 * np.log(a / b) if a > 0 and b > 0 else np.nan


def snapshot_rows(S: pd.DataFrame, X: pd.DataFrame, F: pd.DataFrame, Q: pd.DataFrame, log, swap: dict | None = None) -> pd.DataFrame:
    """`swap` (placebo only): cik -> the other company whose facts and revenue quarters stand in for it (still known by tau)."""
    facts = {c: g for c, g in F.groupby("cik")}
    revs = {c: Revenue(g.sort_values(["fy", "fq"]).reset_index(drop=True)) for c, g in Q.groupby("cik")}
    comp = {}
    for c in X.cik.unique():
        g = facts.get(c, F.iloc[:0])
        comp[c] = {"cl": [(n, build_series(g, t)) for n, t in CL_SERIES],
                   **{f: build_series(g, t) for f, t in OTHER.items()}}
        comp[c]["cl"] = [(n, s) for n, s in comp[c]["cl"] if s is not None]
    num = ["fx_has_cl", "fx_has_rpo", "fx_has_ar", "fx_has_inv", "fx_cl_to_rev", "fx_cl_yoy", "fx_cl_gap", "fx_rpo_to_rev",
           "fx_rpo_yoy", "fx_rpo_to_thr", "fx_ar_gap", "fx_inv_gap", "fx_ar_yoy", "fx_inv_yoy", "fx_rev_yoy_bs",
           "fx_cl_age", "fx_rpo_age"]
    kcols = ["k_has_cl", "k_has_rpo", "k_has_ar", "k_has_inv", "k_cl_lvl", "k_cl_prev", "k_cl_rev", "k_cl_revyoy", "k_rpo_lvl",
             "k_rpo_prev", "k_rpo_rev", "k_ar_lvl", "k_ar_prev", "k_ar_revyoy", "k_inv_lvl", "k_inv_prev", "k_inv_revyoy"]
    out = np.full((len(S), len(num)), np.nan)
    kn = np.full((len(S), len(kcols)), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    series_name = np.full(len(S), "", dtype=object)
    N, K = {c: k for k, c in enumerate(num)}, {c: k for k, c in enumerate(kcols)}
    taus = S.tau.to_numpy().astype("datetime64[ns]")
    t = time.time()
    for n_done, (i, idx) in enumerate(S.groupby("i").indices.items()):
        r = X.loc[i]
        src = (swap or {}).get(r.cik, r.cik)
        c = comp[src]
        R = revs.get(src)
        thr = r.guided_low - r.tolerance if r.side == "ge" else r.guided_high + r.tolerance
        thr_q = (thr / 4.0 if bool(r.target_is_fy) else thr) if r.quantity == "level" else np.nan
        for j in idx:
            tau = taus[j]
            row, kr = out[j], kn[j]

            def rev_at(end):
                """Matched revenue quarter for a balance-sheet end: (rev, its known, yoy, yoy known) or Nones."""
                if R is None:
                    return None
                k = R.match(tau, end)
                if k < 0:
                    return None
                yy, kp = R.yoy(tau, k)
                return R.rev[k], R.known[k], yy, (max(R.known[k], kp) if kp is not None else None)

            # --- contract liabilities: choose the series
            best, firsts = None, []
            for p, (name, s) in enumerate(c["cl"]):
                fk = s.first_known()
                if fk is not None and fk <= tau:
                    firsts.append(fk)
                jj = s.latest(tau)
                if jj < 0:
                    continue
                pj = s.prior(tau, jj)
                key = (s.end[jj], pj >= 0, -p)
                if best is None or key > best[0]:
                    best = (key, name, s, jj, pj)
            if firsts:
                row[N["fx_has_cl"]] = 1.0
                kr[K["k_has_cl"]] = min(firsts)
            else:
                row[N["fx_has_cl"]] = 0.0
            if best is not None and (tau - best[2].end[best[3]]) / DAY <= STALE:
                _, name, s, jj, pj = best
                series_name[j] = name
                v, e = s.val[jj], s.end[jj]
                kr[K["k_cl_lvl"]] = s.known[jj]
                row[N["fx_cl_age"]] = (tau - e) / DAY
                m = rev_at(e)
                base = m if m is not None else None
                if base is None and R is not None:
                    kl = R.latest(tau)
                    if kl >= 0:
                        base = (R.rev[kl], R.known[kl], np.nan, None)
                if base is not None and base[0] > 0:
                    row[N["fx_cl_to_rev"]] = v / base[0]
                    kr[K["k_cl_rev"]] = base[1]
                if pj >= 0:
                    row[N["fx_cl_yoy"]] = _g(v, s.val[pj])
                    kr[K["k_cl_prev"]] = s.known[pj]
                    if m is not None and m[3] is not None and not np.isnan(row[N["fx_cl_yoy"]]):
                        row[N["fx_cl_gap"]] = row[N["fx_cl_yoy"]] - m[2]
                        kr[K["k_cl_revyoy"]] = m[3]
            # --- RPO, receivables, inventory
            for fam in ("rpo", "ar", "inv"):
                s = c[fam]
                fk = s.first_known() if s is not None else None
                if fk is not None and fk <= tau:
                    row[N[f"fx_has_{fam}"]] = 1.0
                    kr[K[f"k_has_{fam}"]] = fk
                else:
                    row[N[f"fx_has_{fam}"]] = 0.0
                    continue
                jj = s.latest(tau)
                if jj < 0 or (tau - s.end[jj]) / DAY > STALE:
                    continue
                v, e = s.val[jj], s.end[jj]
                kr[K[f"k_{fam}_lvl"]] = s.known[jj]
                pj = s.prior(tau, jj)
                g = _g(v, s.val[pj]) if pj >= 0 else np.nan
                if pj >= 0:
                    kr[K[f"k_{fam}_prev"]] = s.known[pj]
                m = rev_at(e)
                if fam == "rpo":
                    row[N["fx_rpo_age"]] = (tau - e) / DAY
                    row[N["fx_rpo_yoy"]] = g
                    if thr_q == thr_q and thr_q > 0:
                        row[N["fx_rpo_to_thr"]] = v / thr_q
                    base = m
                    if base is None and R is not None:
                        kl = R.latest(tau)
                        base = (R.rev[kl], R.known[kl], np.nan, None) if kl >= 0 else None
                    if base is not None and base[0] > 0:
                        row[N["fx_rpo_to_rev"]] = v / base[0]
                        kr[K["k_rpo_rev"]] = base[1]
                else:
                    row[N[f"fx_{fam}_yoy"]] = g
                    if m is not None and m[3] is not None and not np.isnan(g):
                        row[N[f"fx_{fam}_gap"]] = g - m[2]
                        kr[K[f"k_{fam}_revyoy"]] = m[3]
                        if fam == "ar":
                            row[N["fx_rev_yoy_bs"]] = m[2]
        if (n_done + 1) % 1000 == 0:
            log.info(f"claims {n_done + 1}/{S.i.nunique()} ({time.time() - t:.0f} s)")
    D = pd.DataFrame(out, columns=num, index=S.index)
    for k, cc in enumerate(kcols):
        D[cc] = kn[:, k]
    D["cl_series"] = series_name
    return D


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", required=True)
    ap.add_argument("--facts", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--limit-claims", type=int, default=0, help="smoke test: only the first N claims (all sids still written)")
    ap.add_argument("--placebo-seed", type=int, default=0,
                    help="placebo control: every company gets another company's facts and revenue (a derangement of the claim CIKs)")
    a = ap.parse_args()
    Path(a.log).parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(a.log), logging.StreamHandler()])
    log = logging.getLogger("fwdxbrl")
    t = time.time()
    cache = Path(a.cache_dir)
    X = pd.read_parquet(cache / "claims.parquet")
    S = pd.read_parquet(cache / "snapshots.parquet", columns=["sid", "i", "tau", "point", "o_req_growth", "o_known"])
    Q = pd.read_parquet(cache / "quarters.parquet")
    F = pd.read_parquet(a.facts)
    F = F[F.cik.isin(set(X.cik))]
    S["tau"] = pd.to_datetime(S.tau)
    work = S if not a.limit_claims else S[S.i.isin(sorted(S.i.unique())[: a.limit_claims])]
    log.info(f"{len(S)} snapshots ({len(work)} computed), {len(X)} claims, {len(F)} first-filed facts, {len(Q)} revenue quarters")
    swap = None
    if a.placebo_seed:
        cs = np.random.default_rng(a.placebo_seed).permutation(sorted(X.cik.unique()))
        swap = dict(zip(cs, np.roll(cs, 1)))          # shuffled then shifted by one: nobody keeps its own facts
        log.info(f"PLACEBO seed {a.placebo_seed}: {len(swap)} companies swapped, fixed points {sum(k == v for k, v in swap.items())}")
    D = snapshot_rows(work, X, F, Q, log, swap).reindex(S.index)
    D.insert(0, "sid", S.sid.to_numpy())
    D["tau"] = S.tau.to_numpy()
    D["point"] = S.point.to_numpy()
    D["i"] = S.i.to_numpy()
    # growth relative to the growth the claim still needs (cache o_req_growth, known by o_known <= tau)
    D["o_known"] = pd.to_datetime(S.o_known).to_numpy()
    req = S.o_req_growth.to_numpy(float)
    req = np.where(req > -100.0, 100.0 * np.log1p(np.clip(req, -99.999, None) / 100.0), np.nan)  # same log units
    D["fx_cl_req"] = D.fx_cl_yoy - req
    D["fx_rpo_req"] = D.fx_rpo_yoy - req
    # point-in-time checks
    kcols = [c for c in D.columns if c.startswith("k_")] + ["o_known"]
    for c in kcols:
        bad = D[c].notna() & (D[c] > D.tau)
        if bad.any():
            raise AssertionError(f"{c}: {int(bad.sum())} rows use information dated after tau")
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    D.to_parquet(out / "diag.parquet")
    for fname, cols in VARIANTS.items():
        B = D[["sid"] + cols].copy()
        used = []
        for f in cols:
            deps = DEPS[f]
            # a known date counts only when the feature itself is present (flags count when 1)
            present = D[f].notna() & ((D[f] != 0) if f.startswith("fx_has_") else True)
            k = D[deps].max(axis=1).where(present)
            used.append(k)
        B["fwdxbrl_known"] = pd.concat(used, axis=1).max(axis=1)
        assert not (B.fwdxbrl_known.notna() & (B.fwdxbrl_known > D.tau)).any()
        B.to_parquet(out / fname)
        log.info(f"wrote {out / fname}: {len(B)} rows, columns {cols}")
    # coverage at the evaluation points
    for pt in ("t0", "90", "30", "7"):
        s = D[D.point == pt]
        cov = {c: round(float(s[c].notna().mean() if not c.startswith("fx_has_") else s[c].mean()), 3) for c in V2}
        log.info(f"coverage at {pt} (share non-missing; flags: share = 1), n={len(s)}: {cov}")
    log.info(f"CL series chosen at 30 days: {D[D.point == '30'].cl_series.value_counts().to_dict()}")
    log.info(f"done in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
