"""xguide (T1-1): cross-target guidance-graph features, one row per snapshot sid (research, development only, no analyst data).

Inputs (RUNS/cache, read only): claims.parquet (t0 attributes only: cik, target, quantity, bounds, tolerance, side, t0_date, kind;
never fulfilled / realized / verdict / resolved_at), calendar.parquet (fy, fq: from the label; the release date is NOT used),
mentions.parquet (every development revenue guidance mention with its acceptance date `known`), quarters.parquet (first-reported
quarterly revenue with its XBRL filing date `known`), dim.parquet (fye_month), snapshots.parquet (sid, i, tau only).

Point in time: every value for (claim i, tau) is computed by `features_at` from `Company.upto(tau)`, i.e. only mention days with
known <= tau and quarters with known <= tau. `--verify N` recomputes N random snapshots from data physically truncated at tau and
asserts equality. `xguide_known` = the latest known date of any mention or quarter the row used.

Groups (all columns xg_*):
  implied   xg_impl_rel        single-quarter: latest same-FY guidance minus that year's actuals known by tau, the remainder split
                               over the remaining quarters by prior-year weights -> implied target quarter vs threshold;
                               full-year: actuals known by tau + latest single-quarter guidance of each remaining quarter (else
                               prior-year quarter x trailing growth) -> implied FY vs threshold
            xg_impl_resid_rel  single-quarter: FY guidance - actuals - other remaining quarters (their Q guidance, else naive)
            xg_impl_strict_rel full-year: as xg_impl_rel but only when every remaining quarter has Q guidance
            xg_fy_guided_share full-year: share of the remaining quarters with Q guidance
            xg_qguide_vs_naive full-year: guided remaining quarters vs their naive estimate (percent)
            xg_q_fyg_days_t0   single-quarter: known date of the FY guidance used minus the claim's t0 (days; >0 = updated since)
            xg_q_fyg_age       single-quarter: days since that FY guidance became known
            xg_nact            quarters of the target fiscal year reported by tau (target quarter excluded)
            Staleness / plausibility: FY guidance for a single-quarter claim must be known on or after t0 - 45 days (repeated with the
            claim or later); quarterly guidance of another quarter at most 200 days old at tau; level-equivalent guidance and the
            implied value must be within [1/3, 3] x the prior-year actual of the same period, else NaN (segment / stale targets).
  company   xg_co_{raise,cut,reaff}_{90,180}  revisions of ANY target (same cik, target, quantity; new day's median midpoint vs the
                               previous mention day's) with known in (tau-W, tau]
            xg_co_dmid_180     mean midpoint change of those revisions (percent for level, points for growth; reaffirm = 0)
            xg_oth_net_180     raises - cuts of targets other than the claim's own, (tau-180, tau]
            xg_co_last_rev_dir direction of the latest raise/cut of any target known by tau; xg_co_days_last_rev days since it
            xg_co_days_last_event days since the latest guidance mention of any target
  own       xg_own_after_qe    latest mention of the claim's own target is after the latest nominal fiscal quarter end before tau
            xg_own_days_from_qe that mention's date minus the quarter end (days); xg_days_since_qe tau minus the quarter end
            xg_own_is_latest   the own target was mentioned on the company's latest guidance day
            xg_n_oth_days_after_own guidance days (other targets) after the latest own mention
            xg_own_width_chg   latest own range width (mentions after t0) minus the claim's width, vs threshold
            xg_own_low_rel / xg_own_high_rel  latest own bounds vs threshold; xg_own_narrow_side +1 narrowed upward, -1 downward, 0
            xg_own_anyq_rel    latest same-target mention in either quantity (level / yoy), converted to the claim's units, vs threshold
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

RUNS = Path(__file__).resolve().parents[2]
CACHE = RUNS / "cache"
QTY = ("level", "yoy_pct")
RATIO_OK = (1 / 3, 3.0)        # level-equivalent guidance / prior-year actual outside this: not total revenue -> unused
EPS = {"level": 0.05, "yoy_pct": 0.05}   # a midpoint change below 0.05% (level) or 0.05 points (growth) is a reaffirmation
CLIP = 200.0
FYG_MAX_BEFORE_T0 = 45         # single-quarter claims: FY guidance older than t0 - 45 days (not repeated with the claim) is stale
QG_MAX_AGE = 200               # quarterly guidance used for another quarter: at most this many days old at tau
DAY = np.timedelta64(1, "D")
NAT = np.datetime64("NaT", "D")
WINDOWS = (90, 180)

COLS = (["xg_impl_rel", "xg_impl_resid_rel", "xg_impl_strict_rel", "xg_fy_guided_share", "xg_qguide_vs_naive", "xg_q_fyg_days_t0",
         "xg_q_fyg_age", "xg_nact"]
        + [f"xg_co_{k}_{w}" for w in WINDOWS for k in ("raise", "cut", "reaff")]
        + ["xg_co_dmid_180", "xg_oth_net_180", "xg_co_last_rev_dir", "xg_co_days_last_rev", "xg_co_days_last_event",
           "xg_own_after_qe", "xg_own_days_from_qe", "xg_days_since_qe", "xg_own_is_latest", "xg_n_oth_days_after_own",
           "xg_own_width_chg", "xg_own_low_rel", "xg_own_high_rel", "xg_own_narrow_side", "xg_own_anyq_rel"])
GROUPS = {"implied": COLS[:8], "company": COLS[8:19], "own": COLS[19:]}


def log_setup(path: Path) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    lg = logging.getLogger("xguide.build")
    if not lg.handlers:
        lg.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        for h in (logging.FileHandler(path), logging.StreamHandler()):
            h.setFormatter(fmt)
            lg.addHandler(h)
    return lg


def d64(x) -> np.datetime64:
    return np.datetime64(pd.Timestamp(x).normalize().date(), "D")


def rel(quantity: str, value: float, thr: float) -> float:
    """dynamic.rel_to: percent of the threshold for level claims, points for growth claims; clipped."""
    if value is None or not np.isfinite(value) or not np.isfinite(thr):
        return np.nan
    if quantity == "level":
        if thr <= 0:
            return np.nan
        v = 100.0 * (value / thr - 1.0)
    else:
        v = value - thr
    return float(np.clip(v, -CLIP, CLIP))


def threshold_level(r) -> float:
    return r.guided_low - r.tolerance if r.side == "ge" else r.guided_high + r.tolerance


# ---- inputs ---------------------------------------------------------------------------------------------------------------------
def day_events(M: pd.DataFrame) -> pd.DataFrame:
    """One row per (cik, target, quantity, acceptance day): median bounds and midpoint of that day's mentions; `cls` = 1 raise,
    -1 cut, 0 reaffirm, NaN first mention of the key (initiation), from the day's midpoint vs the previous mention day of the key."""
    M = M[M.quantity.isin(QTY)].copy()
    lab = M.target_label.str.extract(r"^FY(\d{4})(?:Q(\d))?$")
    if lab[0].isna().any():
        raise ValueError("unparsed target labels: " + str(M.target_label[lab[0].isna()].unique()[:5]))
    M["mfy"], M["mfq"] = lab[0].astype(int), lab[1].fillna(0).astype(int)
    M["known"] = pd.to_datetime(M.known).dt.normalize()
    E = (M.groupby(["cik", "target_label", "quantity", "known"], as_index=False)
         .agg(mfy=("mfy", "first"), mfq=("mfq", "first"), low=("guided_low", "median"), high=("guided_high", "median"),
              mid=("mid", "median"), n=("mid", "size")))
    E = E.sort_values(["cik", "target_label", "quantity", "known"], kind="mergesort").reset_index(drop=True)
    prev = E.groupby(["cik", "target_label", "quantity"]).mid.shift(1)
    lvl = E.quantity == "level"
    dmid = np.where(lvl, 100.0 * (E.mid - prev) / prev.abs(), E.mid - prev)
    eps = np.where(lvl, EPS["level"], EPS["yoy_pct"])
    cls = np.where(prev.isna(), np.nan, np.where(dmid > eps, 1.0, np.where(dmid < -eps, -1.0, 0.0)))
    E["dmid"] = np.where(prev.isna(), np.nan, np.where(cls == 0, 0.0, dmid))
    E["cls"] = cls
    E["key"] = E.target_label + "|" + E.quantity
    return E.sort_values(["cik", "known", "key"], kind="mergesort").reset_index(drop=True)


class Company:
    """One company's day events (sorted by known) and quarters, with `upto(tau)` views."""

    def __init__(self, cik: str, E: pd.DataFrame | None, Q: pd.DataFrame | None, fye: float):
        self.cik, self.fye = cik, (int(fye) if fye == fye and fye is not None else None)
        E = E if E is not None else pd.DataFrame(columns=["known", "key", "mfy", "mfq", "quantity", "low", "high", "mid", "cls", "dmid"])
        self.ek = E.known.to_numpy().astype("datetime64[D]")
        self.key = E.key.to_numpy().astype(object)
        self.mfy, self.mfq = E.mfy.to_numpy().astype(int), E.mfq.to_numpy().astype(int)
        self.qty = E.quantity.to_numpy().astype(object)
        self.low, self.high, self.mid = (E[c].to_numpy().astype(float) for c in ("low", "high", "mid"))
        self.cls, self.dmid = E.cls.to_numpy().astype(float), E.dmid.to_numpy().astype(float)
        self.q: dict = {}
        if Q is not None:
            for y, k, v, d in zip(Q.fy, Q.fq, Q.rev, Q.known):
                self.q[(int(y), int(k))] = (float(v), d64(d))

    def truncated(self, tau: np.datetime64) -> "Company":
        """A copy holding only what was public by tau (for the point-in-time test)."""
        c = Company.__new__(Company)
        c.cik, c.fye = self.cik, self.fye
        m = self.ek <= tau
        for a in ("ek", "key", "mfy", "mfq", "qty", "low", "high", "mid", "cls", "dmid"):
            setattr(c, a, getattr(self, a)[m])
        c.q = {k: v for k, v in self.q.items() if v[1] <= tau}
        return c


class View:
    """Company data as of tau. Records the latest known date of every item used (`used`)."""

    def __init__(self, co: Company, tau: np.datetime64):
        self.co, self.tau = co, tau
        self.k = int(np.searchsorted(co.ek, tau, side="right"))     # events known by tau: [:k]
        self.used = NAT

    def _use(self, d):
        if d is not None and not np.isnat(d) and (np.isnat(self.used) or d > self.used):
            self.used = d

    def qv(self, fy: int, fq: int) -> float:
        v = self.co.q.get((fy, fq))
        if v is None or v[1] > self.tau:
            return np.nan
        self._use(v[1])
        return v[0]

    def prior_fy(self, fy: int) -> float:
        vals = [self.qv(fy - 1, k) for k in (1, 2, 3, 4)]
        return float(np.sum(vals)) if not np.isnan(vals).any() else np.nan

    def base(self, fy: int, fq: int) -> float:
        """Prior-year actual of a period (quarter, or the full year when fq == 0), known by tau."""
        return self.prior_fy(fy) if fq == 0 else self.qv(fy - 1, fq)

    def level_of(self, j: int) -> float:
        """Level-equivalent midpoint of event j (growth converted with the prior-year actual); NaN when not convertible or not
        plausibly total revenue."""
        co = self.co
        b = self.base(co.mfy[j], co.mfq[j])
        lev = co.mid[j] if co.qty[j] == "level" else (b * (1.0 + co.mid[j] / 100.0) if b == b else np.nan)
        if lev == lev and b == b and b > 0 and not (RATIO_OK[0] <= lev / b <= RATIO_OK[1]):
            return np.nan
        return lev

    def latest_guide(self, fy: int, fq: int, min_known=None):
        """(level, known) of the latest guidance for period (fy, fq) (fq 0 = full year) known by tau and on or after `min_known`;
        level mentions first on a tie."""
        co, k = self.co, self.k
        sel = (co.mfy[:k] == fy) & (co.mfq[:k] == fq)
        if min_known is not None:
            sel &= co.ek[:k] >= min_known
        idx = np.flatnonzero(sel)
        if not len(idx):
            return None
        order = sorted(idx, key=lambda j: (co.ek[j], co.qty[j] == "level"), reverse=True)
        for j in order:
            lev = self.level_of(j)
            if lev == lev:
                self._use(co.ek[j])
                return lev, co.ek[j]
        return None

    def trailing_growth(self, fy: int, exclude: int | None = None) -> float:
        """YTD growth of fiscal year fy from its quarters known by tau (target quarter excluded), else the latest known YoY."""
        cur = [(k, self.qv(fy, k), self.qv(fy - 1, k)) for k in (1, 2, 3, 4) if k != exclude]
        cur = [(k, a, b) for k, a, b in cur if a == a and b == b and b > 0]
        if cur:
            return 100.0 * (sum(a for _, a, _ in cur) / sum(b for _, _, b in cur) - 1.0)
        best = None
        for (y, q), (v, d) in self.co.q.items():
            if d <= self.tau and (best is None or (y, q) > best[0]):
                p = self.co.q.get((y - 1, q))
                if p is not None and p[1] <= self.tau and p[0] > 0:
                    best = ((y, q), v, p[0], d, p[1])
        if best is None:
            return np.nan
        self._use(best[3]); self._use(best[4])
        return 100.0 * (best[1] / best[2] - 1.0)


def quarter_end_before(tau: np.datetime64, fye) -> np.datetime64:
    """The latest nominal fiscal quarter end (month end of fye, fye-3, fye-6, fye-9) strictly before tau."""
    if fye is None:
        return NAT
    months = {((fye - 1 - 3 * j) % 12) + 1 for j in range(4)}
    t = pd.Timestamp(tau)
    for back in range(0, 5):
        m = (t.to_period("M") - back)
        if m.month in months:
            end = m.to_timestamp(how="end").normalize()
            if end < t:
                return d64(end)
    return NAT


# ---- features -------------------------------------------------------------------------------------------------------------------
def features_at(r, F: int, q: int, co: Company, tau: np.datetime64) -> tuple[np.ndarray, np.datetime64]:
    """The xg_* vector for claim row r (t0 attributes), target fiscal year F, quarter q (4 = full year), as of tau."""
    out = dict.fromkeys(COLS, np.nan)
    v = View(co, tau)
    thr, qty, is_fy = threshold_level(r), r.quantity, bool(r.target_is_fy)
    t0 = d64(r.t0_date)

    # implied target from cross-target guidance
    if is_fy:
        known_q = [k for k in (1, 2, 3, 4) if v.qv(F, k) == v.qv(F, k)]
        rem = [k for k in (1, 2, 3, 4) if k not in known_q]
        out["xg_nact"] = len(known_q)
        act = sum(v.qv(F, k) for k in known_q)
        g = v.trailing_growth(F)
        est, guided, gsum, nsum = [], 0, 0.0, 0.0
        for k in rem:
            lg = v.latest_guide(F, k, tau - np.timedelta64(QG_MAX_AGE, "D"))
            b = v.qv(F - 1, k)
            naive = b * (1.0 + g / 100.0) if (b == b and g == g) else np.nan
            if lg is not None:
                est.append(lg[0]); guided += 1
                if naive == naive:
                    gsum += lg[0]; nsum += naive
            else:
                est.append(naive)
        if rem:
            out["xg_fy_guided_share"] = guided / len(rem)
            if nsum > 0:
                out["xg_qguide_vs_naive"] = float(np.clip(100.0 * (gsum / nsum - 1.0), -CLIP, CLIP))
        impl = act + float(np.sum(est)) if not np.isnan(est).any() else np.nan
        pf = v.prior_fy(F)
        if impl == impl and pf == pf and pf > 0 and not (RATIO_OK[0] <= impl / pf <= RATIO_OK[1]):
            impl = np.nan                                                     # implausible: not total revenue
        val = impl if qty == "level" else (100.0 * (impl / pf - 1.0) if pf > 0 else np.nan)
        out["xg_impl_rel"] = rel(qty, val, thr)
        if rem and guided == len(rem):
            out["xg_impl_strict_rel"] = out["xg_impl_rel"]
    else:
        known_q = [k for k in (1, 2, 3, 4) if k != q and v.qv(F, k) == v.qv(F, k)]
        if v.qv(F, q) == v.qv(F, q):
            raise AssertionError(f"target quarter already reported by tau: {r.proposition_id} {tau}")
        out["xg_nact"] = len(known_q)
        fyg = v.latest_guide(F, 0, t0 - np.timedelta64(FYG_MAX_BEFORE_T0, "D"))
        if fyg is not None:
            out["xg_q_fyg_days_t0"] = float((fyg[1] - t0) / DAY)
            out["xg_q_fyg_age"] = float((tau - fyg[1]) / DAY)
            act = sum(v.qv(F, k) for k in known_q)
            rem = [k for k in (1, 2, 3, 4) if k not in known_q]               # includes q
            prev = [v.qv(F - 1, k) for k in rem]
            bq = v.qv(F - 1, q)
            if not np.isnan(prev).any() and sum(prev) > 0:
                rgrow = (fyg[0] - act) / sum(prev) - 1.0
                if RATIO_OK[0] <= 1.0 + rgrow <= RATIO_OK[1]:
                    val = bq * (1.0 + rgrow) if qty == "level" else 100.0 * rgrow
                    out["xg_impl_rel"] = rel(qty, val, thr)
            g = v.trailing_growth(F, exclude=q)
            others = []
            for k in rem:
                if k == q:
                    continue
                lg = v.latest_guide(F, k, tau - np.timedelta64(QG_MAX_AGE, "D"))
                b = v.qv(F - 1, k)
                others.append(lg[0] if lg is not None else (b * (1.0 + g / 100.0) if (b == b and g == g) else np.nan))
            if not np.isnan(others).any():
                implq = fyg[0] - act - float(np.sum(others))
                if bq == bq and bq > 0 and RATIO_OK[0] <= implq / bq <= RATIO_OK[1]:
                    val = implq if qty == "level" else 100.0 * (implq / bq - 1.0)
                    out["xg_impl_resid_rel"] = rel(qty, val, thr)

    # company-level guidance sentiment, any target
    k = v.k
    if k:
        ek, cls, dm, key = co.ek[:k], co.cls[:k], co.dmid[:k], co.key[:k]
        own = f"{r.target_label}|{qty}"
        rev = ~np.isnan(cls)
        for w in WINDOWS:
            inw = ek > tau - np.timedelta64(w, "D")
            out[f"xg_co_raise_{w}"] = float(np.sum(inw & (cls == 1)))
            out[f"xg_co_cut_{w}"] = float(np.sum(inw & (cls == -1)))
            out[f"xg_co_reaff_{w}"] = float(np.sum(inw & (cls == 0)))
            if w == 180:
                sel = inw & rev
                out["xg_co_dmid_180"] = float(np.clip(dm[sel].mean(), -CLIP, CLIP)) if sel.any() else np.nan
                oth = inw & (key != own)
                out["xg_oth_net_180"] = float(np.sum(oth & (cls == 1)) - np.sum(oth & (cls == -1)))
        rc = np.flatnonzero((cls == 1) | (cls == -1))
        if len(rc):
            out["xg_co_last_rev_dir"] = float(cls[rc[-1]])
            out["xg_co_days_last_rev"] = float((tau - ek[rc[-1]]) / DAY)
        out["xg_co_days_last_event"] = float((tau - ek[-1]) / DAY)
        v._use(ek[-1])

        # own target: timing, narrowing, cross-quantity
        mo = np.flatnonzero(key == own)
        qe = quarter_end_before(tau, co.fye)
        if not np.isnat(qe):
            out["xg_days_since_qe"] = float((tau - qe) / DAY)
        if len(mo):
            L = ek[mo[-1]]
            out["xg_own_is_latest"] = float(L == ek[-1])
            out["xg_n_oth_days_after_own"] = float(len(np.unique(ek[ek > L])))
            if not np.isnat(qe):
                out["xg_own_after_qe"] = float(L > qe)
                out["xg_own_days_from_qe"] = float((L - qe) / DAY)
        later = [j for j in mo if ek[j] > t0]
        lo, hi = (co.low[later[-1]], co.high[later[-1]]) if later else (r.guided_low, r.guided_high)
        w0, w1 = r.guided_high - r.guided_low, hi - lo
        out["xg_own_width_chg"] = float(np.clip(100.0 * (w1 - w0) / thr, -CLIP, CLIP)) if qty == "level" else float(w1 - w0)
        out["xg_own_low_rel"], out["xg_own_high_rel"] = rel(qty, lo, thr), rel(qty, hi, thr)
        out["xg_own_narrow_side"] = float(np.sign(np.round((lo + hi) - (r.guided_low + r.guided_high), 9))) \
            if w1 < w0 - 1e-9 * max(1.0, abs(w0)) else 0.0
        same_t = np.flatnonzero((co.mfy[:k] == F) & (co.mfq[:k] == (0 if is_fy else q)) & (ek >= t0))
        if len(same_t):
            last_day = ek[same_t[-1]]
            cand = sorted([j for j in same_t if ek[j] == last_day], key=lambda j: co.qty[j] == qty, reverse=True)
            for j in cand:
                if co.qty[j] == qty:
                    val = co.mid[j]
                else:
                    lev = v.level_of(j)
                    b = v.base(F, 0 if is_fy else q)
                    val = lev if qty == "level" else (100.0 * (lev / b - 1.0) if (lev == lev and b == b and b > 0) else np.nan)
                if val == val:
                    out["xg_own_anyq_rel"] = rel(qty, val, thr)
                    break
    return np.array([out[c] for c in COLS], dtype=float), v.used


def build(S: pd.DataFrame, X: pd.DataFrame, cal: pd.DataFrame, comps: dict, log=None) -> pd.DataFrame:
    vals = np.full((len(S), len(COLS)), np.nan)
    known = np.full(len(S), NAT, dtype="datetime64[D]")
    t = time.time()
    taus = S.tau.to_numpy().astype("datetime64[D]")
    for n, (i, idx) in enumerate(S.groupby("i").indices.items()):
        r, c = X.loc[i], cal.loc[i]
        co = comps[r.cik]
        for j in idx:
            vals[j], known[j] = features_at(r, int(c.fy), int(c.fq), co, taus[j])
        if log and n % 500 == 0:
            log.info(f"claims {n}/{S.i.nunique()} ({time.time() - t:.0f} s)")
    F = pd.DataFrame(vals, columns=COLS)
    F.insert(0, "sid", S.sid.to_numpy())
    F["xguide_known"] = pd.to_datetime(known)
    return F


def load_inputs(cache: Path):
    X = pd.read_parquet(cache / "claims.parquet",
                        columns=["proposition_id", "cik", "target_label", "quantity", "op", "guided_low", "guided_high", "tolerance",
                                 "side", "midpoint", "t0_date", "target_is_fy", "year"])
    cal = pd.read_parquet(cache / "calendar.parquet", columns=["fy", "fq"])
    S = pd.read_parquet(cache / "snapshots.parquet", columns=["sid", "i", "tau", "point"])
    M = pd.read_parquet(cache / "mentions.parquet")
    Q = pd.read_parquet(cache / "quarters.parquet", columns=["cik", "fy", "fq", "rev", "known"])
    dim = pd.read_parquet(cache / "dim.parquet")
    if not (pd.to_datetime(S.tau) < pd.Timestamp("2025-01-01")).all():
        raise AssertionError("a snapshot from the held-out period")
    E = day_events(M)
    fye = dict(zip(dim.cik, dim.fye_month))
    eby, qby = {c: g for c, g in E.groupby("cik")}, {c: g for c, g in Q.groupby("cik")}
    comps = {c: Company(c, eby.get(c), qby.get(c), fye.get(c)) for c in X.cik.unique()}
    return X, cal, S, comps, E


def verify(S, X, cal, comps, F, n: int, seed: int = 7) -> int:
    """Recompute n random snapshots from company data truncated at tau; they must equal the full build."""
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(S), size=min(n, len(S)), replace=False)
    bad = 0
    for j in pick:
        i, tau = S.i.iat[j], np.datetime64(pd.Timestamp(S.tau.iat[j]).date(), "D")
        r, c = X.loc[i], cal.loc[i]
        a, _ = features_at(r, int(c.fy), int(c.fq), comps[r.cik].truncated(tau), tau)
        b = F.iloc[j][COLS].to_numpy(dtype=float)
        if not np.allclose(a, b, equal_nan=True, rtol=1e-9, atol=1e-9):
            bad += 1
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", default=str(CACHE))
    ap.add_argument("--out", default=str(RUNS / "outputs" / "xguide" / "features.parquet"))
    ap.add_argument("--limit-claims", type=int, default=0, help="smoke test: only the first N claims (others NaN)")
    ap.add_argument("--verify", type=int, default=500)
    a = ap.parse_args()
    log = log_setup(RUNS / "logs" / "xguide" / f"build_{time.strftime('%Y%m%d_%H%M%S')}.log")
    t = time.time()
    X, cal, S, comps, E = load_inputs(Path(a.cache_dir))
    log.info(f"inputs: {len(X)} claims, {len(S)} snapshots, {len(E)} mention days "
             f"(raise {int((E.cls == 1).sum())}, cut {int((E.cls == -1).sum())}, reaffirm {int((E.cls == 0).sum())}, "
             f"initiation {int(E.cls.isna().sum())}) ({time.time() - t:.0f} s)")
    Sb = S[S.i.isin(X.index[: a.limit_claims])] if a.limit_claims else S
    F = build(Sb.reset_index(drop=True), X, cal, comps, log)
    if a.limit_claims:
        F = F.set_index("sid").reindex(S.sid).reset_index()
    log.info(f"built {len(F)} rows ({time.time() - t:.0f} s)")
    tau = pd.to_datetime(S.set_index("sid").tau.reindex(F.sid)).to_numpy()
    bad = F.xguide_known.notna().to_numpy() & (F.xguide_known.to_numpy() > tau)
    if bad.any():
        raise AssertionError(f"xguide_known after tau in {int(bad.sum())} rows")
    nb = verify(Sb.reset_index(drop=True), X, cal, comps, F[F.sid.isin(Sb.sid)].reset_index(drop=True), a.verify)
    log.info(f"point-in-time check: {a.verify} random snapshots recomputed from data truncated at tau, mismatches {nb}")
    if nb:
        raise AssertionError("point-in-time check failed")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    F.to_parquet(out)
    pts = S.set_index("sid").point.reindex(F.sid).to_numpy()
    kind = X.target_is_fy.reindex(S.set_index("sid").i.reindex(F.sid)).to_numpy()
    cov = {}
    for p in ("t0", "90", "30", "7"):
        for kn, km in (("fy", kind == True), ("q", kind == False)):  # noqa: E712
            m = (pts == p) & km
            cov[f"{p}_{kn}"] = {c: round(float(F.loc[m, c].notna().mean()), 3) for c in COLS}
    (out.parent / "coverage.json").write_text(json.dumps(cov, indent=1))
    log.info("non-NaN share at 30/90 (fy | q): " + "; ".join(
        f"{c} {cov['30_fy'][c]:.2f}/{cov['90_fy'][c]:.2f} | {cov['30_q'][c]:.2f}/{cov['90_q'][c]:.2f}" for c in COLS))
    log.info(f"wrote {out} ({len(F)} rows, {len(COLS)} features) in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
