"""Change of the probability alongside the change of the guided midpoint, for the same target: a raise with a falling p."""
import numpy as np

NAME = "guidrev_dp_with_dmid_drift"
FAMILY = "guidance_revision"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Question: when a company changes its number for a period, the model's probability for that period changes too. Does the
change of p, with the direction of the revision held, say anything about the following weeks?
Expected sign, written before the first run: POSITIVE (a p that rises with the update is followed by a higher abnormal return
than a p that falls; a raise with a falling p is a stretched bar, a cut with a rising p a bar lowered far enough).
Why: the market reads the direction of the revision at once; whether the new bar is easier or harder to clear than the old
one takes knowledge of how such bars were cleared before, which is what the model has and a reader of the headline lacks.

Revision of a claim: as in guidrev_sign_drift. Numeric claims with a target period, grouped by company, family, quantity,
target period and t0_date; the earlier group is the same company's most recent group of the same family, quantity and target
period with a strictly earlier t0_date, at most 135 days older and with the same number of claims (paired by the rank of the
midpoints). Change of a pair: 100 x (mid - earlier mid) / |earlier mid| for level quantities, the difference in points for
percent quantities, the difference / 100 for basis points; a pair above 100 percent or 50 points, or with an earlier midpoint
of 0, voids its group. The group's revision is the mean change of its pairs, its sign s is +1, 0 or -1. Families revenue,
gross_margin and nongaap only.
Rule 8: a revision needs an earlier row and equal counts of rows (essential: no revision without an earlier claim).

Probability: pz, the fold-aware z of p: each claim's p against the earlier claims of its own family and issue year
(lab.pit_standardize by family and fold, at least 30 earlier claims); a group's pz is the mean over its claims. The change
of a group: dpz = its pz minus the pz of the earlier group (each standardised in its own issue year, so a change of the
model's level between two years is not in it). p rises as the period advances (the mean dpz is positive), so the signal is
about more or less of a rise, and a slope does not depend on that mean.
Unit: the company-day of issue (lab.events()), over its revised groups that have both pz: S = mean s, D = mean dpz,
SD = mean of s x dpz. Entry: the close of the company-day's entry day. Outcome `drift`: the abnormal return of sessions 1 to
20 after the entry close, model ff3b; the resolving release falls inside this span for about 2% of the claims.
Primary: the slope of `drift` on D with the control S (per standard deviation of D), errors clustered by company.
Secondary: the same on the earlier and the later half, with log_revenue_q, within the month of the outcome, with the
market-adjusted return, with the past-year market-adjusted return (sessions -250 to -30) as a control; the interaction SD
with S and D held; the slope on D among raises alone (S > 0) and among cuts alone (S < 0); a long-short alpha (long D above
the 2/3 quantile of the D of earlier company-days, short at or below the 1/3 quantile, at least 100 earlier ones, held 20
sessions; most sessions will be thin); the slope of the first release's return (car_first) on D with S.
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
    g = num.groupby(gk, as_index=False).agg(n=("mid", "size"), pz=("pz", "mean")).sort_values(gk)
    g["prev_date"] = g.groupby(TKEY).t0_date.shift(1)
    g["prev_n"] = g.groupby(TKEY).n.shift(1)
    g["prev_pz"] = g.groupby(TKEY).pz.shift(1)
    old = num[gk + ["rk", "mid"]].rename(columns={"t0_date": "prev_date", "mid": "mid_prev"})
    m = num.drop(columns=["pz"]).merge(g, on=gk, how="left").merge(old, on=TKEY + ["prev_date", "rk"], how="left")
    m = m[m.prev_date.notna() & (m.n == m.prev_n)].copy()
    d = m.mid - m.mid_prev
    lev = m.quantity.isin(LEVEL)
    m["r"] = np.where(lev, 100 * d / m.mid_prev.abs().where(m.mid_prev != 0), np.where(m.quantity.isin(BPS), d / 100, d))
    m["bad"] = ~(m.r.abs() <= np.where(lev, 100.0, 50.0))
    m["gap"] = (m.t0_date - m.prev_date).dt.days
    gg = m.groupby(gk, as_index=False).agg(r=("r", "mean"), bad=("bad", "max"), gap=("gap", "first"), pz=("pz", "first"),
                                           prev_pz=("prev_pz", "first"))
    gg = gg[~gg.bad].copy()
    gg["s"] = np.sign(gg.r)
    return gg


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["pz"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    gg = revised_groups(c)
    gg = gg[gg.family.isin(GOOD) & (gg.gap <= 135) & gg.pz.notna() & gg.prev_pz.notna()].copy()
    gg["dpz"] = gg.pz - gg.prev_pz
    gg["sxd"] = gg.s * gg.dpz
    day = gg.groupby(DAY, as_index=False).agg(S=("s", "mean"), D=("dpz", "mean"), SD=("sxd", "mean"))
    e = lab.events().merge(day, on=DAY, how="left")
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past"] = lab.cars(e, "pa", "pb", model="market")
    has = e[e.D.notna()]
    e["leg"] = None
    e.loc[has.index, "leg"] = lab.pit_legs(has, "D", min_history=100)
    first, second = e[lab.early(e)], e[~lab.early(e)]
    return {
        "primary": lab.slope(e, "drift", "D", realized="b", controls=["S"]),
        "secondary": {
            "early_half": lab.slope(first, "drift", "D", realized="b", controls=["S"]),
            "late_half": lab.slope(second, "drift", "D", realized="b", controls=["S"]),
            "with_size": lab.slope(e, "drift", "D", realized="b", controls=["S", "log_revenue_q"]),
            "within_month": lab.slope(e, "drift", "D", realized="b", controls=["S"], fe="M"),
            "market_adjusted": lab.slope(e, "drift_mkt", "D", realized="b", controls=["S"]),
            "with_past_return": lab.slope(e, "drift", "D", realized="b", controls=["S", "past"]),
            "sign_x_dpz": lab.slope(e, "drift", "SD", realized="b", controls=["S", "D"]),
            "raises_only": lab.slope(e[e.S > 0], "drift", "D", realized="b"),
            "cuts_only": lab.slope(e[e.S < 0], "drift", "D", realized="b"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
            "first_release": lab.slope(e, "car_first", "D", realized="first_day2", controls=["S"]),
        },
    }
