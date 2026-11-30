"""After the verdict, the model's part: the verdict minus p, given the verdict minus the base rate, and the next 20 sessions."""
import numpy as np
import pandas as pd

NAME = "verdict2_model_contribution"
FAMILY = "after_verdict"
KIND = "slope"
SEEN = ""
PARENT = "verdict2_all_base_rate"
DESCRIPTION = """
Unit: one claim (all six families), dated on the day its verdict was public (y_known). Signal: sp = y - p, the verdict minus the
model's probability, with s = y - m_b0 (the verdict minus the base rate of the family and issue year) as a control: the slope is
then the part of the surprise that only the model's p gives (given the verdict, a lower p is a larger sp). A claim without a
verdict in the lab has no signal; every row is passed. Nothing is fitted. Outcome: the abnormal return of sessions 1 to 20 after
y_known, three-factor betas without the intercept (ff3b), realised on the 20th session; the window starts after the verdict day
and never holds the release that resolved the claim. Primary: the slope of that return on sp with the control s (per standard
deviation of sp; sp and s are close to collinear, so the standard error is wide), errors clustered by company, t0 = y_known.

EXPECTED SIGN, written before this file's first run and after the all-claims run (verdict2_all_base_rate: s alone -0.81 pp,
t -3.3): NEGATIVE, the sign of s itself. If what follows a verdict is about how surprising it was, a verdict the model found
less likely is a larger surprise and should be followed by more of the same. Round 1 found that p added nothing to the verdict
(t -3.5 with p against -3.4 with the base rate, old return model), so I expect a slope near zero: the sign is the hypothesis.

Secondaries, the same calls whatever the data. For sp with the control s: the market-adjusted return; within the calendar month
of the outcome (fe="M"), both models; added controls one at a time: log_revenue_q, the stock's market-adjusted return of sessions
-250 to -30 before y_known, the three-factor return of day 0 to day +2 of the resolving release (recomputed with lab.cars); all
three within the month; the two halves by verdict day (lab.early on y_known), plain and within the month; sessions 2 to 20; two
checks of a momentum rebound, both within the month: (a) controls past-year return, the momentum factor's return summed over the
outcome window, and their product; (b) the past-year return with its own slope in every outcome month that has at least 30 usable
rows; one row per company and verdict day (the means of sp and s over the claims with that verdict day), plain and within the
month; a long-short alpha with one position per company and verdict day, long when the mean of m_b0 - p over its claims is above
the 2/3 quantile of the company-verdict-days of the 365 days before (at least 100 of them), short at or below the 1/3 quantile,
entered at the close of y_known and held 20 sessions (many sessions between earnings seasons are left out as thin). Without the
control: sp alone, plain and within the month (round 1's statistic with the new return model), and m_b0 - p alone on the
verdict day (the model without the verdict). And three checks of s alone on all claims that verdict2_all_base_rate did not
have: the two momentum checks, and a long-short alpha with one position per claim (long fulfilled, short not).
"""

# Who is slow to see what? If the model's p measures how expected a verdict was, the market would have to price the verdict
# without that expectation and correct over the month. Round 1 says it does not; this file measures it with the corrected return.

def frame(lab):
    c = lab.claims
    c["s"] = c["y"] - c["m_b0"]
    c["v"], c["a"], c["a2"] = lab.shift(c["y_known"], 0), lab.shift(c["y_known"], 1), lab.shift(c["y_known"], 2)
    c["b"] = lab.shift(c["y_known"], 20)
    c["pa"], c["pb"] = lab.shift(c["y_known"], -250), lab.shift(c["y_known"], -30)
    c["post"] = lab.cars(c, "a", "b", model="ff3b", name="post")
    c["post_mkt"] = lab.cars(c, "a", "b", model="market", name="post_mkt")
    c["post_2_20"] = lab.cars(c, "a2", "b", model="ff3b", name="post_2_20")
    c["past_year"] = lab.cars(c, "pa", "pb", model="market")
    c["release"] = lab.cars(c, "day0", "day2", model="ff3")
    mom = lab.F["mom"].fillna(0.0).cumsum()
    mom = pd.Series(np.asarray(mom), index=pd.DatetimeIndex(mom.index).astype("datetime64[ns]"))
    c["mom_win"] = (c["b"].map(mom) - c["v"].map(mom)).fillna(0.0)
    c["py_x_mom"] = c["past_year"].fillna(0.0) * c["mom_win"]
    c["leg_claim"] = np.where(c["s"] > 0, "long", np.where(c["s"] < 0, "short", None))
    c["sp"] = c["y"] - c["p"]
    c["less"] = (c["m_b0"] - c["p"]).where(c["y_known"].notna())
    return c


def month_columns(d, x):
    month = d["b"].dt.year * 100 + d["b"].dt.month
    size = month[d["post"].notna() & d[x].notna()].value_counts()
    cols = {}
    for i, m in enumerate(sorted(size[size >= 30].index)):
        cols["py_m" + str(i)] = np.where(month == m, d["past_year"].fillna(0.0), 0.0)
    return d.assign(**cols), list(cols)


def verdict_days(lab, c):
    g = c.groupby(["cik", "y_known"], as_index=False).agg(
        s_mean=("s", "mean"), sp_mean=("sp", "mean"), less_mean=("less", "mean"))
    g["vid"] = g["cik"] + "_" + g["y_known"].dt.strftime("%Y%m%d")
    g["a"], g["b"] = lab.shift(g["y_known"], 1), lab.shift(g["y_known"], 20)
    g["post_day"] = lab.cars(g, "a", "b", model="ff3b", name="post_day")
    g["leg_model"] = lab.pit_legs(g, "less_mean", min_history=100, lookback_days=365, t0="y_known")
    return g


def run(lab):
    c = frame(lab)
    g = verdict_days(lab, c)
    early = lab.early(c, t0="y_known")
    c1, c2 = c[early], c[~early]
    cm, by_month = month_columns(c, "sp")
    every = ["s", "log_revenue_q", "past_year", "release"]
    rebound = ["past_year", "mom_win", "py_x_mom"]
    primary = lab.slope(c, "post", "sp", realized="b", t0="y_known", controls=["s"])
    secondary = {
        "market_adjusted": lab.slope(c, "post_mkt", "sp", realized="b", t0="y_known", controls=["s"]),
        "within_month": lab.slope(c, "post", "sp", realized="b", t0="y_known", controls=["s"], fe="M"),
        "market_adjusted_within_month": lab.slope(c, "post_mkt", "sp", realized="b", t0="y_known", controls=["s"], fe="M"),
        "control_size": lab.slope(c, "post", "sp", realized="b", t0="y_known", controls=["s", "log_revenue_q"]),
        "control_past_year": lab.slope(c, "post", "sp", realized="b", t0="y_known", controls=["s", "past_year"]),
        "control_release": lab.slope(c, "post", "sp", realized="b", t0="y_known", controls=["s", "release"]),
        "all_controls_within_month": lab.slope(c, "post", "sp", realized="b", t0="y_known", controls=every, fe="M"),
        "early_half": lab.slope(c1, "post", "sp", realized="b", t0="y_known", controls=["s"]),
        "late_half": lab.slope(c2, "post", "sp", realized="b", t0="y_known", controls=["s"]),
        "early_half_within_month": lab.slope(c1, "post", "sp", realized="b", t0="y_known", controls=["s"], fe="M"),
        "late_half_within_month": lab.slope(c2, "post", "sp", realized="b", t0="y_known", controls=["s"], fe="M"),
        "sessions_2_to_20": lab.slope(c, "post_2_20", "sp", realized="b", t0="y_known", controls=["s"]),
        "momentum_factor_within_month": lab.slope(
            c, "post", "sp", realized="b", t0="y_known", controls=["s"] + rebound, fe="M"),
        "past_year_by_month_within_month": lab.slope(
            cm, "post", "sp", realized="b", t0="y_known", controls=["s"] + by_month, fe="M"),
        "verdict_day_level": lab.slope(
            g, "post_day", "sp_mean", realized="b", t0="y_known", id="vid", controls=["s_mean"]),
        "verdict_day_level_within_month": lab.slope(
            g, "post_day", "sp_mean", realized="b", t0="y_known", id="vid", controls=["s_mean"], fe="M"),
        "long_short_model_verdict_day": lab.long_short(g, "leg_model", entry="y_known", last="b", id="vid", t0="y_known"),
        "y_minus_p_alone": lab.slope(c, "post", "sp", realized="b", t0="y_known"),
        "y_minus_p_alone_within_month": lab.slope(c, "post", "sp", realized="b", t0="y_known", fe="M"),
        "p_below_base_rate_alone": lab.slope(c, "post", "less", realized="b", t0="y_known"),
        "base_rate_momentum_factor_within_month": lab.slope(
            c, "post", "s", realized="b", t0="y_known", controls=rebound, fe="M"),
        "base_rate_past_year_by_month_within_month": lab.slope(
            cm, "post", "s", realized="b", t0="y_known", controls=by_month, fe="M"),
        "base_rate_long_short_claims": lab.long_short(c, "leg_claim", entry="y_known", last="b", t0="y_known"),
    }
    return {"primary": primary, "secondary": secondary}
