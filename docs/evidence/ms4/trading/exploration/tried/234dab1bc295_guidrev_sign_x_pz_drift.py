"""Guidance revision times the probability of the new claim: is a credible raise followed by more drift than an ambitious one?"""
import numpy as np

NAME = "guidrev_sign_x_pz_drift"
FAMILY = "guidance_revision"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Question: does the probability add to the revision of the guided number? The interaction of the two, both main effects held.
Expected sign, written before the first run: POSITIVE (the drift in the direction of the revision grows with p).
Why: a changed number from a guider whose new claim the model finds likely to hold is firmer news about the period than the
same change from a guider the model doubts; investors who treat all revisions alike underreact more to the credible ones. (On
cuts another reading gives the opposite: a cut the model believes is a bar lowered far enough. The two sides are therefore
also shown apart, as secondaries.)

Revision of a claim: as in guidrev_sign_drift. Numeric claims with a target period, grouped by company, family, quantity,
target period and t0_date; the earlier group is the same company's most recent group of the same family, quantity and target
period with a strictly earlier t0_date, at most 135 days older and with the same number of claims (paired by the rank of the
midpoints). Change of a pair: 100 x (mid - earlier mid) / |earlier mid| for level quantities, the difference in points for
percent quantities, the difference / 100 for basis points; a pair above 100 percent or 50 points, or with an earlier midpoint
of 0, voids its group. The group's revision is the mean change of its pairs, its sign s is +1, 0 or -1. Families revenue,
gross_margin and nongaap only (capex is left out: more capex is not good news by itself).
Rule 8: a revision needs an earlier row and equal counts of rows (essential: no revision without an earlier claim).

Probability: pz, the fold-aware z of p: each claim's p against the earlier claims of its own family and issue year
(lab.pit_standardize by family and fold, at least 30 earlier claims); the group's pz is the mean over its claims.
Unit: the company-day of issue (lab.events()), over its revised groups that have a pz: S = mean s, Z = mean pz,
SP = mean of s x pz. Entry: the close of the company-day's entry day. Outcome `drift`: the abnormal return of sessions 1 to 20
after the entry close, model ff3b; the resolving release falls inside this span for about 2% of the claims.
Primary: the slope of `drift` on SP with the controls S and Z (per standard deviation of SP), errors clustered by company.
Secondary: the same on the earlier and the later half, with log_revenue_q, within the month of the outcome, with the
market-adjusted return, with the past-year market-adjusted return (sessions -250 to -30) as a control; the main effect of Z
with S held; the slope on Z among raises alone (S > 0) and among cuts alone (S < 0); a long-short alpha (long SP > 0, short
SP < 0, held 20 sessions; most sessions will be thin); the slope of the first release's return (car_first) on SP with S and Z.
"""

LEVEL = ("level", "capex_level_usd", "gp_level_usd")
PCT = ("yoy_pct", "level_pct", "gm_level_pct", "capex_to_revenue_pct", "qoq_pct", "capex_yoy_pct", "gp_yoy_pct")
BPS = ("gm_yoy_bps", "gm_qoq_bps")
GOOD = ("revenue", "gross_margin", "nongaap")
TKEY = ["cik", "family", "quantity", "target_fy", "target_fq", "isfy"]
DAY = ["cik", "t0_date"]


def revised_groups(c):
    """One row per group of claims (company, family, quantity, target period, t0_date) that revises an earlier group."""
    num = c[c.guided_low.notna() & c.guided_high.notna() & c.quantity.isin(LEVEL + PCT + BPS)
            & c.target_fy.notna() & c.target_fq.notna() & c.target_is_fy.notna()].copy()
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
    gg = m.groupby(gk, as_index=False).agg(r=("r", "mean"), bad=("bad", "max"), gap=("gap", "first"), pz=("pz", "mean"))
    gg = gg[~gg.bad].copy()
    gg["s"] = np.sign(gg.r)
    return gg


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["pz"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    gg = revised_groups(c)
    gg = gg[gg.family.isin(GOOD) & (gg.gap <= 135) & gg.pz.notna()].copy()
    gg["sxp"] = gg.s * gg.pz
    day = gg.groupby(DAY, as_index=False).agg(S=("s", "mean"), Z=("pz", "mean"), SP=("sxp", "mean"))
    e = lab.events().merge(day, on=DAY, how="left")
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past"] = lab.cars(e, "pa", "pb", model="market")
    e["leg"] = np.where(e.SP > 0, "long", np.where(e.SP < 0, "short", None))
    first, second = e[lab.early(e)], e[~lab.early(e)]
    both = ["S", "Z"]
    return {
        "primary": lab.slope(e, "drift", "SP", realized="b", controls=both),
        "secondary": {
            "early_half": lab.slope(first, "drift", "SP", realized="b", controls=both),
            "late_half": lab.slope(second, "drift", "SP", realized="b", controls=both),
            "with_size": lab.slope(e, "drift", "SP", realized="b", controls=both + ["log_revenue_q"]),
            "within_month": lab.slope(e, "drift", "SP", realized="b", controls=both, fe="M"),
            "market_adjusted": lab.slope(e, "drift_mkt", "SP", realized="b", controls=both),
            "with_past_return": lab.slope(e, "drift", "SP", realized="b", controls=both + ["past"]),
            "pz_main_effect": lab.slope(e, "drift", "Z", realized="b", controls=["S"]),
            "raises_only_pz": lab.slope(e[e.S > 0], "drift", "Z", realized="b"),
            "cuts_only_pz": lab.slope(e[e.S < 0], "drift", "Z", realized="b"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
            "first_release": lab.slope(e, "car_first", "SP", realized="first_day2", controls=both),
        },
    }
