"""Guidance revision against the release that resolves the revised claim: the sign of the change of the guided midpoint."""
import numpy as np

NAME = "guidrev_sign_release"
FAMILY = "guidance_revision"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Question: the second outcome of the family. Does the direction of a revision of a guided number say anything about the
abnormal return at the release that resolves the revised claim, and does the probability add to it there?
Expected sign, written before the first run: POSITIVE (the release that resolves a raised number has a higher abnormal
return than the release that resolves a cut one).
Why: news about a period comes in runs (a company that raises its number for a period tends to report above it), and a
market that prices a raise only partly at the revision is surprised again at the release.

Revision of a claim: as in guidrev_sign_drift. Numeric claims with a target period, grouped by company, family, quantity,
target period and t0_date; the earlier group is the same company's most recent group of the same family, quantity and target
period with a strictly earlier t0_date, at most 135 days older and with the same number of claims (paired by the rank of the
midpoints). Change of a pair: 100 x (mid - earlier mid) / |earlier mid| for level quantities, the difference in points for
percent quantities, the difference / 100 for basis points; a pair above 100 percent or 50 points, or with an earlier midpoint
of 0, voids its group. The group's revision is the mean change of its pairs, its sign s is +1, 0 or -1; every claim of the
group carries the group's sign.
Rule 8: a revision needs an earlier row and equal counts of rows (essential: no revision without an earlier claim).

Unit: the claim. Signal `rev`: the sign s of the claim's group, for the families revenue, gross_margin and nongaap (capex
apart, as a secondary: more capex is not good news by itself); NaN for a claim without a revision.
Outcome: `car`, the three-day abnormal return at the claim's resolving release (realised on day2); mostly the release of
the fiscal year's results, one to three quarters after the revision.
Primary: the slope of `car` on `rev` (per standard deviation of `rev`), errors clustered by company.
Secondary: the same on the earlier and the later half, with log_revenue_q, within the month of the release, with the
market-adjusted return (car_mkt); the slope on the size of the revision (the group's mean change clipped to +/-10); the
interaction of s with pz (the fold-aware z of the claim's p: against the earlier claims of its family and issue year, at least
30) with s and pz held; the main effect of pz among revised claims with s held; the sign of capex groups alone; a long-short
alpha held from the close of the company-day's entry day to day +2 of the release (one position per company-day and target
period: long when the mean sign of its revised claims is above 0, short when below).
"""

LEVEL = ("level", "capex_level_usd", "gp_level_usd")
PCT = ("yoy_pct", "level_pct", "gm_level_pct", "capex_to_revenue_pct", "qoq_pct", "capex_yoy_pct", "gp_yoy_pct")
BPS = ("gm_yoy_bps", "gm_qoq_bps")
GOOD = ("revenue", "gross_margin", "nongaap")
TKEY = ["cik", "family", "quantity", "target_fy", "target_fq", "isfy"]
TARGET = ["cik", "t0_date", "target_fy", "target_fq", "target_is_fy"]


def revised_claims(c):
    """One row per claim of a group (company, family, quantity, target period, t0_date) that revises an earlier group."""
    num = c[c.guided_low.notna() & c.guided_high.notna() & c.quantity.isin(LEVEL + PCT + BPS)
            & c.target_fy.notna() & c.target_fq.notna() & c.target_is_fy.notna()][
                ["claim_id", "cik", "family", "quantity", "target_fy", "target_fq", "target_is_fy", "t0_date", "guided_low",
                 "guided_high"]].copy()
    num["isfy"] = num.target_is_fy.astype(bool)
    num["mid"] = (num.guided_low + num.guided_high) / 2
    gk = TKEY + ["t0_date"]
    num["rk"] = num.groupby(gk).mid.rank(method="first")
    g = num.groupby(gk, as_index=False).agg(n=("mid", "size")).sort_values(gk)
    g["prev_date"] = g.groupby(TKEY).t0_date.shift(1)
    g["prev_n"] = g.groupby(TKEY).n.shift(1)
    old = num[gk + ["rk", "mid"]].rename(columns={"t0_date": "prev_date", "mid": "mid_prev"})
    m = num.merge(g, on=gk, how="left").merge(old, on=TKEY + ["prev_date", "rk"], how="left")
    m = m[m.prev_date.notna() & (m.n == m.prev_n)].copy()
    d = m.mid - m.mid_prev
    lev = m.quantity.isin(LEVEL)
    m["r"] = np.where(lev, 100 * d / m.mid_prev.abs().where(m.mid_prev != 0), np.where(m.quantity.isin(BPS), d / 100, d))
    m["bad"] = ~(m.r.abs() <= np.where(lev, 100.0, 50.0))
    m["gap"] = (m.t0_date - m.prev_date).dt.days
    gg = m.groupby(gk, as_index=False).agg(r=("r", "mean"), bad=("bad", "max"), gap=("gap", "first"))
    gg = gg[~gg.bad & (gg.gap <= 135)].copy()
    gg["s"] = np.sign(gg.r)
    gg["mag"] = gg.r.clip(-10, 10)
    return m[["claim_id"] + gk].merge(gg[gk + ["s", "mag"]], on=gk, how="inner")[["claim_id", "s", "mag"]]


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["pz"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c = c.merge(revised_claims(c), on="claim_id", how="left")
    good = c.family.isin(GOOD)
    c["rev"] = c.s.where(good)
    c["rev_size"] = c.mag.where(good)
    c["rev_capex"] = c.s.where(c.family == "capex")
    c["pz_rev"] = c.pz.where(c.rev.notna())
    c["sxp"] = c.rev * c.pz
    one = c[c.rev.notna()].copy()
    one["tsign"] = one.groupby(TARGET).rev.transform("mean")
    one = one.drop_duplicates(TARGET)
    one["leg"] = np.where(one.tsign > 0, "long", np.where(one.tsign < 0, "short", None))
    first, second = c[lab.early(c)], c[~lab.early(c)]
    return {
        "primary": lab.slope(c, "car", "rev", realized="day2"),
        "secondary": {
            "early_half": lab.slope(first, "car", "rev", realized="day2"),
            "late_half": lab.slope(second, "car", "rev", realized="day2"),
            "with_size": lab.slope(c, "car", "rev", realized="day2", controls=["log_revenue_q"]),
            "within_month": lab.slope(c, "car", "rev", realized="day2", fe="M"),
            "market_adjusted": lab.slope(c, "car_mkt", "rev", realized="day2"),
            "size_of_revision": lab.slope(c, "car", "rev_size", realized="day2"),
            "sign_x_pz": lab.slope(c, "car", "sxp", realized="day2", controls=["rev", "pz_rev"]),
            "pz_among_revised": lab.slope(c, "car", "pz_rev", realized="day2", controls=["rev"]),
            "capex_only": lab.slope(c, "car", "rev_capex", realized="day2"),
            "long_short_to_release": lab.long_short(one, "leg", entry="event_entry_day"),
        },
    }
