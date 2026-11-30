"""Guidance revision baseline (no probability): the sign of the change of the guided midpoint, against the next 20 sessions."""
import numpy as np

NAME = "guidrev_sign_drift"
FAMILY = "guidance_revision"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Question: is there drift after a revision of guided numbers in these rows at all? A baseline that does not use p.
Expected sign, written before the first run: POSITIVE (a raise is followed by a higher abnormal return than a cut).
Why: the market sees a raise at once, but analysts and slower investors move their forecasts to the new number over the
following weeks (the literature on management forecast revisions finds drift in the direction of the revision).

Revision of a claim. Numeric claims only (guided_low and guided_high present, target period present). Claims are grouped by
company, family, quantity, target period (target_fy, target_fq, target_is_fy) and t0_date; a group usually holds one claim, in
non-GAAP it can hold several metrics (the lab has no metric name). The earlier group is the same company's most recent group of
the same family, quantity and target period with a strictly earlier t0_date. A revision exists only when the earlier group holds
the same number of claims (the claims are then paired by the rank of their midpoints; with equal counts the group mean below
does not depend on the pairing for percent kinds) and, in the main line, when the earlier group is at most 135 days older (one
quarter plus slack: with a longer gap an update in between was most likely not extracted, and the change is not today's news;
the gaps bunch at 60 to 120 days and again from 150 days). The change of a pair: for level quantities (level, capex_level_usd,
gp_level_usd) 100 x (mid - earlier mid) / |earlier mid|, in percent; for quantities in percent (yoy_pct, level_pct,
gm_level_pct, capex_to_revenue_pct, qoq_pct, capex_yoy_pct, gp_yoy_pct) the difference in percentage points; for basis points
(gm_yoy_bps, gm_qoq_bps) the difference / 100. A pair whose change is above 100 percent (levels) or 50 points (percent kinds),
or whose earlier midpoint is 0, is taken as a mismatch of metric or unit and its group has no revision (bounds set beforehand,
not fitted). The revision of a group is the mean change of its pairs; its sign is +1 raise, 0 unchanged, -1 cut.
Rule 8: a revision needs an earlier row and equal counts of rows, and a claim is a row only if it was later resolved; this is
essential to the signal (there is no revision without an earlier claim) and applies to every strategy of this family.

Unit: the company-day of issue (lab.events()). Signal `rev`: the mean sign over the day's revised groups of the families
revenue, gross_margin and nongaap (where more is mostly better; capex is left out of the main signal because a higher capex is
not good news by itself). NaN for a company-day without such a revision (about 580 of the 4,268 company-days have one).
Entry: the close of the company-day's entry day (the latest among its claims). Outcome `drift`: the abnormal return of
sessions 1 to 20 after the entry close, model ff3b (betas, no intercept); the release that resolves a claim falls inside this
span for a small share of the claims (about 2%).
Primary: the slope of `drift` on `rev` (per standard deviation of `rev`), errors clustered by company.
Secondary: the same slope on the earlier and the later half (lab.early), with log_revenue_q, within the month of the outcome
(fe="M"), with the market-adjusted return of the same window, with the market-adjusted return of sessions -250 to -30 as a
control; the slope on the size of the revision (the mean change, each group clipped to +/-10); the sign with any gap to the
earlier group; the sign of revenue groups alone; the sign of capex groups alone; a long-short alpha (long company-days with
rev > 0, short rev < 0, held 20 sessions; most sessions will be thin); the slope of the first release's return (car_first).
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
    good, near = gg.family.isin(GOOD), gg.gap <= 135
    e = lab.events()
    e = e.merge(day_mean(gg, good & near, "s", "rev"), on=DAY, how="left")
    e = e.merge(day_mean(gg, good & near, "mag", "rev_size"), on=DAY, how="left")
    e = e.merge(day_mean(gg, good, "s", "rev_any_gap"), on=DAY, how="left")
    e = e.merge(day_mean(gg, (gg.family == "revenue") & near, "s", "rev_revenue"), on=DAY, how="left")
    e = e.merge(day_mean(gg, (gg.family == "capex") & near, "s", "rev_capex"), on=DAY, how="left")
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past"] = lab.cars(e, "pa", "pb", model="market")
    e["leg"] = np.where(e.rev > 0, "long", np.where(e.rev < 0, "short", None))
    first, second = e[lab.early(e)], e[~lab.early(e)]
    return {
        "primary": lab.slope(e, "drift", "rev", realized="b"),
        "secondary": {
            "early_half": lab.slope(first, "drift", "rev", realized="b"),
            "late_half": lab.slope(second, "drift", "rev", realized="b"),
            "with_size": lab.slope(e, "drift", "rev", realized="b", controls=["log_revenue_q"]),
            "within_month": lab.slope(e, "drift", "rev", realized="b", fe="M"),
            "market_adjusted": lab.slope(e, "drift_mkt", "rev", realized="b"),
            "with_past_return": lab.slope(e, "drift", "rev", realized="b", controls=["past"]),
            "size_of_revision": lab.slope(e, "drift", "rev_size", realized="b"),
            "any_gap": lab.slope(e, "drift", "rev_any_gap", realized="b"),
            "revenue_only": lab.slope(e, "drift", "rev_revenue", realized="b"),
            "capex_only": lab.slope(e, "drift", "rev_capex", realized="b"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
            "first_release": lab.slope(e, "car_first", "rev", realized="first_day2"),
        },
    }
