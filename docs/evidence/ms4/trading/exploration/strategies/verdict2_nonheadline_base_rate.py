"""After the verdict, non-headline families: the verdict minus the base rate against the 20 sessions after the verdict day."""
import numpy as np
import pandas as pd

NAME = "verdict2_nonheadline_base_rate"
FAMILY = "after_verdict"
KIND = "slope"
SEEN = ""
PARENT = "verdict2_all_base_rate"
DESCRIPTION = """
Unit: one claim of the families capex, gross_margin, directional and non_numeric (a selection on the family, known at t0), dated
on the day its verdict was public (y_known). Signal: s = y - m_b0, the verdict minus the base rate of the claim's family and
issue year; a claim without a verdict in the lab has no signal (every row of these families is passed). Nothing is fitted.
Outcome: the abnormal return of sessions 1 to 20 after y_known, three-factor betas without the intercept (ff3b), realised on the
20th session; the window starts after the verdict day and never holds the release that resolved the claim. Primary: the slope of
that return on s (per standard deviation of s), errors clustered by company, t0 = y_known.

EXPECTED SIGN, written before this file's first run and after the all-claims run (verdict2_all_base_rate: -0.81 pp, t -3.3, and
-0.28 pp, t -1.1, market-adjusted): NEGATIVE. Why the sign should differ from the headline families, where I expect drift
(verdict2_headline_base_rate): a revenue or non-GAAP verdict is the earnings surprise against the company's own range, the one
case where prices are known to go on in the direction of the news. A capex, margin, directional or worded verdict is not good or
bad news for the value of the firm by itself (capex below the range is a "miss" and saves cash), so slow reading has nothing to
drift on; what remains is what goes with a missed plan (a stock that fell and comes back), which shows as a negative slope. Round
1 saw this sign with the market-adjusted return (-0.70 pp, t -2.4), so the sign is not an independent prediction; the checks are
what is new.

Secondaries, the same calls whatever the data: the market-adjusted return; the slope within the calendar month of the outcome
(fe="M"), both models; controls one at a time: log_revenue_q, the stock's market-adjusted return of sessions -250 to -30 before
y_known, the three-factor return of day 0 to day +2 of the resolving release (recomputed with lab.cars, public at y_known); all
three within the month; the two halves by verdict day (lab.early on y_known), plain and within the month; sessions 2 to 20; two
checks of a momentum rebound, both within the month: (a) controls past-year return, the momentum factor's return summed over the
outcome window, and their product; (b) the past-year return with its own slope in every outcome month that has at least 30 usable
rows (one control column per month). One row per company and verdict day (the mean of s over these families' claims with that
verdict day), plain and within the month; a long-short alpha with one position per company and verdict day (long when that mean
is above 0, short when below; entered at the close of y_known, held 20 sessions) and one with one position per claim (long
fulfilled, short not), which weights as the slope does. Between earnings seasons a leg often holds fewer than 10 positions and
those sessions are left out. Last, on ALL claims, the difference from the headline families: the slope on s times a non-headline
indicator with s and the indicator as controls, plain and within the month (expected negative).

ADDED AFTER THE FIRST RUN (the primary and every secondary above are unchanged; first run: -0.99 pp, t -3.2). The past-year
control stops 30 sessions before the verdict day, so a one-month reversal (a stock that fell in the month up to the verdict day,
release included, and comes back in the next) was not covered: the control `recent`, the market-adjusted return of sessions -29
to 0 around y_known (known at the close of y_known), alone and with the three other controls within the month. And the
investment factor (a firm that carries out its capex and expansion plans is an "aggressive" firm): the alpha of the per-claim
long-short on the five factors plus momentum. Each of the three also on ALL claims.
"""

# Who is slow to see what? If anyone, the buyers of a stock that missed a plan nobody trades on: the miss comes with a year of
# poor returns, and the month after the verdict is public the stock comes back. That is a statement about losers rebounding as
# much as about verdicts, which is why the momentum checks are in the file.

HEADLINE = ("revenue", "nongaap")


def frame(lab):
    c = lab.claims
    c["s"] = c["y"] - c["m_b0"]
    c["v"], c["a"], c["a2"] = lab.shift(c["y_known"], 0), lab.shift(c["y_known"], 1), lab.shift(c["y_known"], 2)
    c["b"] = lab.shift(c["y_known"], 20)
    c["pa"], c["pb"], c["ra"] = lab.shift(c["y_known"], -250), lab.shift(c["y_known"], -30), lab.shift(c["y_known"], -29)
    c["post"] = lab.cars(c, "a", "b", model="ff3b", name="post")
    c["post_mkt"] = lab.cars(c, "a", "b", model="market", name="post_mkt")
    c["post_2_20"] = lab.cars(c, "a2", "b", model="ff3b", name="post_2_20")
    c["past_year"] = lab.cars(c, "pa", "pb", model="market")
    c["release"] = lab.cars(c, "day0", "day2", model="ff3")
    c["recent"] = lab.cars(c, "ra", "v", model="market")
    mom = lab.F["mom"].fillna(0.0).cumsum()
    mom = pd.Series(np.asarray(mom), index=pd.DatetimeIndex(mom.index).astype("datetime64[ns]"))
    c["mom_win"] = (c["b"].map(mom) - c["v"].map(mom)).fillna(0.0)
    c["py_x_mom"] = c["past_year"].fillna(0.0) * c["mom_win"]
    c["leg_claim"] = np.where(c["s"] > 0, "long", np.where(c["s"] < 0, "short", None))
    return c


def month_columns(d, x):
    month = d["b"].dt.year * 100 + d["b"].dt.month
    size = month[d["post"].notna() & d[x].notna()].value_counts()
    cols = {}
    for i, m in enumerate(sorted(size[size >= 30].index)):
        cols["py_m" + str(i)] = np.where(month == m, d["past_year"].fillna(0.0), 0.0)
    return d.assign(**cols), list(cols)


def verdict_days(lab, d):
    g = d.groupby(["cik", "y_known"], as_index=False).agg(s_mean=("s", "mean"))
    g["vid"] = g["cik"] + "_" + g["y_known"].dt.strftime("%Y%m%d")
    g["a"], g["b"] = lab.shift(g["y_known"], 1), lab.shift(g["y_known"], 20)
    g["post_day"] = lab.cars(g, "a", "b", model="ff3b", name="post_day")
    g["leg"] = np.where(g["s_mean"] > 0, "long", np.where(g["s_mean"] < 0, "short", None))
    return g


def checks(lab, d, g):
    early = lab.early(d, t0="y_known")
    d1, d2 = d[early], d[~early]
    dm, by_month = month_columns(d, "s")
    every = ["log_revenue_q", "past_year", "release"]
    rebound = ["past_year", "mom_win", "py_x_mom"]
    return {
        "market_adjusted": lab.slope(d, "post_mkt", "s", realized="b", t0="y_known"),
        "within_month": lab.slope(d, "post", "s", realized="b", t0="y_known", fe="M"),
        "market_adjusted_within_month": lab.slope(d, "post_mkt", "s", realized="b", t0="y_known", fe="M"),
        "control_size": lab.slope(d, "post", "s", realized="b", t0="y_known", controls=["log_revenue_q"]),
        "control_past_year": lab.slope(d, "post", "s", realized="b", t0="y_known", controls=["past_year"]),
        "control_release": lab.slope(d, "post", "s", realized="b", t0="y_known", controls=["release"]),
        "all_controls_within_month": lab.slope(d, "post", "s", realized="b", t0="y_known", controls=every, fe="M"),
        "early_half": lab.slope(d1, "post", "s", realized="b", t0="y_known"),
        "late_half": lab.slope(d2, "post", "s", realized="b", t0="y_known"),
        "early_half_within_month": lab.slope(d1, "post", "s", realized="b", t0="y_known", fe="M"),
        "late_half_within_month": lab.slope(d2, "post", "s", realized="b", t0="y_known", fe="M"),
        "sessions_2_to_20": lab.slope(d, "post_2_20", "s", realized="b", t0="y_known"),
        "momentum_factor_within_month": lab.slope(d, "post", "s", realized="b", t0="y_known", controls=rebound, fe="M"),
        "past_year_by_month_within_month": lab.slope(dm, "post", "s", realized="b", t0="y_known", controls=by_month, fe="M"),
        "verdict_day_level": lab.slope(g, "post_day", "s_mean", realized="b", t0="y_known", id="vid"),
        "verdict_day_level_within_month": lab.slope(g, "post_day", "s_mean", realized="b", t0="y_known", id="vid", fe="M"),
        "long_short_verdict_day": lab.long_short(g, "leg", entry="y_known", last="b", id="vid", t0="y_known"),
        "long_short_claims": lab.long_short(d, "leg_claim", entry="y_known", last="b", t0="y_known"),
    }


def added(lab, d):
    wide = ["log_revenue_q", "past_year", "release", "recent"]
    held = lab.positions(d, "leg_claim", entry="y_known", last="b")[0]
    return {
        "control_recent_month": lab.slope(d, "post", "s", realized="b", t0="y_known", controls=["recent"]),
        "all_controls_recent_month_within_month": lab.slope(
            d, "post", "s", realized="b", t0="y_known", controls=wide, fe="M"),
        "long_short_claims_five_factors": lab.alpha_of(lab.daily(held), cost_bps=0.0, factors="ff5_mom"),
    }


def run(lab):
    c = frame(lab)
    c["nh"] = (~c["family"].isin(HEADLINE)).astype(float)
    c["s_nh"] = c["s"] * c["nh"]
    d = c[c["nh"] > 0]
    primary = lab.slope(d, "post", "s", realized="b", t0="y_known")
    secondary = checks(lab, d, verdict_days(lab, d))
    secondary["difference_from_headline"] = lab.slope(c, "post", "s_nh", realized="b", t0="y_known", controls=["s", "nh"])
    secondary["difference_from_headline_within_month"] = lab.slope(
        c, "post", "s_nh", realized="b", t0="y_known", controls=["s", "nh"], fe="M")
    secondary.update(added(lab, d))
    for key, res in added(lab, c).items():
        secondary["all_claims_" + key] = res
    return {"primary": primary, "secondary": secondary}
