"""Revision of the guided capital expenditure: the sign of the change of its midpoint, against the next 20 sessions."""
import numpy as np

NAME = "guidrev_capex_sign_drift"
FAMILY = "guidance_revision"
KIND = "slope"
SEEN = ""
PARENT = "guidrev_sign_drift"
DESCRIPTION = """
Where it comes from: the secondary `capex_only` of guidrev_sign_drift (+1.57 pp per standard deviation, t +2.32, 211
company-days), the only one of that file's 13 statistics with |t| above 2. THE SIGN WAS NOT PREDICTED: that file left capex
out of its main signal because more capex is not good news by itself, and named no direction for it. This file repeats that
statistic unchanged as its primary, to show whether it is stable (halves, within the month, the other return model, the
past-year return, the revision of revenue and earnings of the same day). Read it as found, not as predicted.
Sign, written after that secondary and before this file's first run: POSITIVE (a raised capex plan is followed by a higher
abnormal return than a cut one).
A reason it could hold: the capex plan follows what management sees in orders and capacity, not the quarter just reported, so
a raised plan says demand ahead is stronger than the reported numbers show and a cut says the opposite or a cash squeeze;
readers of the release look at the revenue and earnings guidance and treat the capex line as a cost or skip it. A reason it
could be an accident of these years: the companies that raised capex in the later half may share a sector that did well (the
lab has no sector), and long-run evidence on investment growth goes the other way.

Revision of a claim: as in guidrev_sign_drift. Numeric claims with a target period, grouped by company, family, quantity,
target period and t0_date; the earlier group is the same company's most recent group of the same family, quantity and target
period with a strictly earlier t0_date, at most 135 days older in the main line and with the same number of claims (paired
by the rank of the midpoints). Change of a pair: 100 x (mid - earlier mid) / |earlier mid| for level quantities
(capex_level_usd), the difference in points for percent quantities (capex_to_revenue_pct, capex_yoy_pct); a pair above 100
percent or 50 points, or with an earlier midpoint of 0, voids its group. The group's revision is the mean change of its
pairs, its sign is +1, 0 or -1.
Rule 8: a revision needs an earlier row and equal counts of rows (essential: no revision without an earlier claim).

Unit: the company-day of issue (lab.events()). Signal `rev_capex`: the mean sign over the day's revised capex groups; NaN
for a company-day without one (about 215 company-days have one: 75 raises, 130 cuts). Entry: the close of the company-day's
entry day. Outcome `drift`: the abnormal return of sessions 1 to 20 after the entry close, model ff3b; the resolving release
falls inside this span for about 2% of the claims.
Primary: the slope of `drift` on `rev_capex` (per standard deviation), errors clustered by company.
Secondary: the same on the earlier and the later half, with log_revenue_q, within the month of the outcome, with the
market-adjusted return, with the past-year market-adjusted return (sessions -250 to -30) as a control, with the day's
revision sign of revenue, gross margin and non-GAAP claims (`rev`) as a control, the market-adjusted return within the month
with the past-year return; the slope on the size of the capex revision (each group clipped to +/-10); the sign with any gap
to the earlier group; a long-short alpha (long rev_capex > 0, short < 0, held 20 sessions; most sessions will be thin); the
slope of the first release's return (car_first).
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
    gg = m.groupby(gk, as_index=False).agg(r=("r", "mean"), bad=("bad", "max"), gap=("gap", "first"))
    gg = gg[~gg.bad].copy()
    gg["s"] = np.sign(gg.r)
    gg["mag"] = gg.r.clip(-10, 10)
    return gg


def day_mean(gg, mask, col, name):
    return gg[mask].groupby(DAY, as_index=False)[col].mean().rename(columns={col: name})


def run(lab):
    gg = revised_groups(lab.claims)
    capex, near = gg.family == "capex", gg.gap <= 135
    e = lab.events()
    e = e.merge(day_mean(gg, capex & near, "s", "rev_capex"), on=DAY, how="left")
    e = e.merge(day_mean(gg, capex & near, "mag", "capex_size"), on=DAY, how="left")
    e = e.merge(day_mean(gg, capex, "s", "capex_any_gap"), on=DAY, how="left")
    e = e.merge(day_mean(gg, gg.family.isin(GOOD) & near, "s", "rev"), on=DAY, how="left")
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past"] = lab.cars(e, "pa", "pb", model="market")
    e["leg"] = np.where(e.rev_capex > 0, "long", np.where(e.rev_capex < 0, "short", None))
    first, second = e[lab.early(e)], e[~lab.early(e)]
    return {
        "primary": lab.slope(e, "drift", "rev_capex", realized="b"),
        "secondary": {
            "early_half": lab.slope(first, "drift", "rev_capex", realized="b"),
            "late_half": lab.slope(second, "drift", "rev_capex", realized="b"),
            "with_size": lab.slope(e, "drift", "rev_capex", realized="b", controls=["log_revenue_q"]),
            "within_month": lab.slope(e, "drift", "rev_capex", realized="b", fe="M"),
            "market_adjusted": lab.slope(e, "drift_mkt", "rev_capex", realized="b"),
            "with_past_return": lab.slope(e, "drift", "rev_capex", realized="b", controls=["past"]),
            "with_other_revision": lab.slope(e, "drift", "rev_capex", realized="b", controls=["rev"]),
            "market_within_month_past": lab.slope(e, "drift_mkt", "rev_capex", realized="b", controls=["past"], fe="M"),
            "size_of_revision": lab.slope(e, "drift", "capex_size", realized="b"),
            "any_gap": lab.slope(e, "drift", "capex_any_gap", realized="b"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
            "first_release": lab.slope(e, "car_first", "rev_capex", realized="first_day2"),
        },
    }
