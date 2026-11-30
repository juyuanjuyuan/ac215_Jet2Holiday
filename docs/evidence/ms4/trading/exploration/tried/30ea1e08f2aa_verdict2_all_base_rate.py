"""After the verdict, all claims: the verdict minus the family's base rate against the 20 sessions after the verdict day."""
import numpy as np

NAME = "verdict2_all_base_rate"
FAMILY = "after_verdict"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim, dated on the day its verdict was public (y_known, the later of day +2 of the resolving release and the day the
resolver could set the verdict). Signal: s = y - m_b0, the verdict (1 fulfilled, 0 not) minus the base rate of the claim's family
and issue year; a claim without a verdict in the lab has no signal (every row is passed, nothing is filtered). Nothing is fitted.
Outcome: the abnormal return of sessions 1 to 20 after y_known, three-factor betas without the intercept (ff3b), realised on the
20th session. The window starts after the verdict day, so it never holds the release that resolved the claim; it can hold a
later release of the company when a verdict was set late. Primary: the slope of that return on s (per standard deviation of s),
errors clustered by company, t0 = y_known.

EXPECTED SIGN, written before the first run: NEGATIVE (a reversal). Round 1 saw a reversal with the three-factor return (t -3.5)
and a weak one market-adjusted (t -1.2). Why it could be real: the release that makes a verdict public moves the price on the
label "delivered / missed its guidance", and if that move overshoots, the following month gives part of it back. Why I doubt it:
a verdict goes with the stock's past-year return, the old return model charged that on every session, and verdict days bunch in
the spring of 2020. The secondaries are there to tell the two apart; the negative sign is the hypothesis under test, not a belief.

Secondaries, the same calls whatever the data: the market-adjusted return of the same window; the slope within the calendar
month of the outcome (fe="M"), for both return models; controls one at a time: log_revenue_q, the stock's market-adjusted return of
sessions -250 to -30 before y_known (known at y_known), the three-factor return of day 0 to day +2 of the resolving release
(recomputed with lab.cars, public at y_known; a 20-session reversal of the release reaction would load on it and not on s); all
three controls within the month; the two halves by verdict day (lab.early on y_known), plain and within the month; sessions 2 to
20; one row per company and verdict day (the mean of s over the claims with that verdict day), plain and within the month; and a
long-short alpha with one position per company and verdict day: long when that mean is above 0 (more fulfilled than the base
rate says), short when below, entered at the close of y_known and held 20 sessions. Between earnings seasons a leg often holds
fewer than 10 positions and those sessions are left out: the alpha is the alpha of the sessions counted.
"""

# Who would be slow to see what? Nobody, under the hypothesis: a reversal needs investors who react too much to the headline of
# the release (met or missed its own guidance) and a month in which the excess is traded away. The classical finding is the
# opposite (drift after an earnings surprise), so a reversal that survives the controls would be a finding about these verdicts.


def frame(lab):
    c = lab.claims
    c["s"] = c["y"] - c["m_b0"]
    c["a"], c["a2"], c["b"] = lab.shift(c["y_known"], 1), lab.shift(c["y_known"], 2), lab.shift(c["y_known"], 20)
    c["pa"], c["pb"] = lab.shift(c["y_known"], -250), lab.shift(c["y_known"], -30)
    c["post"] = lab.cars(c, "a", "b", model="ff3b", name="post")
    c["post_mkt"] = lab.cars(c, "a", "b", model="market", name="post_mkt")
    c["post_2_20"] = lab.cars(c, "a2", "b", model="ff3b", name="post_2_20")
    c["past_year"] = lab.cars(c, "pa", "pb", model="market")
    c["release"] = lab.cars(c, "day0", "day2", model="ff3")
    return c


def verdict_days(lab, c):
    g = c.groupby(["cik", "y_known"], as_index=False).agg(s_mean=("s", "mean"))
    g["vid"] = g["cik"] + "_" + g["y_known"].dt.strftime("%Y%m%d")
    g["a"], g["b"] = lab.shift(g["y_known"], 1), lab.shift(g["y_known"], 20)
    g["post_day"] = lab.cars(g, "a", "b", model="ff3b", name="post_day")
    g["leg"] = np.where(g["s_mean"] > 0, "long", np.where(g["s_mean"] < 0, "short", None))
    return g


def run(lab):
    c = frame(lab)
    g = verdict_days(lab, c)
    early = lab.early(c, t0="y_known")
    c1, c2 = c[early], c[~early]
    every = ["log_revenue_q", "past_year", "release"]
    primary = lab.slope(c, "post", "s", realized="b", t0="y_known")
    secondary = {
        "market_adjusted": lab.slope(c, "post_mkt", "s", realized="b", t0="y_known"),
        "within_month": lab.slope(c, "post", "s", realized="b", t0="y_known", fe="M"),
        "market_adjusted_within_month": lab.slope(c, "post_mkt", "s", realized="b", t0="y_known", fe="M"),
        "control_size": lab.slope(c, "post", "s", realized="b", t0="y_known", controls=["log_revenue_q"]),
        "control_past_year": lab.slope(c, "post", "s", realized="b", t0="y_known", controls=["past_year"]),
        "control_release": lab.slope(c, "post", "s", realized="b", t0="y_known", controls=["release"]),
        "all_controls_within_month": lab.slope(c, "post", "s", realized="b", t0="y_known", controls=every, fe="M"),
        "early_half": lab.slope(c1, "post", "s", realized="b", t0="y_known"),
        "late_half": lab.slope(c2, "post", "s", realized="b", t0="y_known"),
        "early_half_within_month": lab.slope(c1, "post", "s", realized="b", t0="y_known", fe="M"),
        "late_half_within_month": lab.slope(c2, "post", "s", realized="b", t0="y_known", fe="M"),
        "sessions_2_to_20": lab.slope(c, "post_2_20", "s", realized="b", t0="y_known"),
        "verdict_day_level": lab.slope(g, "post_day", "s_mean", realized="b", t0="y_known", id="vid"),
        "verdict_day_level_within_month": lab.slope(g, "post_day", "s_mean", realized="b", t0="y_known", id="vid", fe="M"),
        "long_short_verdict_day": lab.long_short(g, "leg", entry="y_known", last="b", id="vid", t0="y_known"),
    }
    return {"primary": primary, "secondary": secondary}
