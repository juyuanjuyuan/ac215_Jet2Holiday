"""After the verdict, headline families: the signed extremes (unlikely hit, near-certain miss) against the next 5 sessions."""
import numpy as np

NAME = "aftermiss_head_ext5"
FAMILY = "after_the_verdict_extremes"
KIND = "slope"
SEEN = ""
PARENT = "aftermiss_head_ls20"
DESCRIPTION = """
The fast version of aftermiss_head_ls20. Unit: one claim of the headline families (revenue, nongaap), dated on its verdict day
`y_known` (t0="y_known"). Extremes from T0 facts: `rk`, the rank of the claim's p (share of the history at or below it) against
the strictly earlier claims of its own family and issue year (`fold` = the year of t0_date; lab.pit_standardize kind="rank",
by=["family", "fold"], min_history=30; computed on all claims, then the headline families selected). Signal `ext`, from the
verdict y public on y_known: +1 for an unlikely claim (rk <= 1/3) that was fulfilled, -1 for a near-certain claim (rk > 2/3)
that missed, 0 for every other headline claim with a rank and a verdict, NaN without a rank or a verdict.
Outcome: the abnormal return of sessions 1 to 5 after y_known (lab.shift(y_known, 1) to lab.shift(y_known, 5)), model "ff3b"
(the betas without intercept): five sessions would allow "ff3", but its fitted intercept is the stock's mean abnormal return of
the year before, which goes with the verdict (a stock that has done well hits more often), and over five sessions it is a
quarter of the 20-session bias round 1 measured; the market-adjusted return is a secondary. Realised on the window's last day.
Primary: lab.slope(c, "d5", "ext", realized="b5", t0="y_known"), clustered by company, per standard deviation of ext.
Why a short window: if the headline drift exists, it should be fast in these stocks. They are large and liquid; the sell side
revises its estimates and price targets in the first days after the release and the call, and the quarterly report with its
detail is filed within days; whatever the market did not take in at the release (day 0 to 2, y_known is day2 for most claims)
should come in in sessions 3 to 7 after it, and five sessions carry a quarter of the noise variance of twenty. This window was
part of the assignment before any run; it is run after aftermiss_head_ls20 and aftermiss_head_nearmiss20, whose 20-session
slopes were null (-0.17 pp, t -0.57 on this ext; -0.11 pp, t -0.48 on the near-certain-miss indicator), so its prior is weak.
Expected sign (written before the first run): POSITIVE (drift: unlikely hits keep rising, near-certain misses keep falling).
Secondaries: the same slope on the two halves (lab.early on y_known), within the month (fe="M"), with model "market", with the
control log_revenue_q, with a control for the stock's market-adjusted return of sessions -250 to -30 before y_known; and the
long-short alpha: long the unlikely hits, short the near-certain misses, one position per claim (as in aftermiss_head_ls20),
entered at the close of y_known and held through b5, lab.long_short(c, "leg", entry="y_known", last="b5", t0="y_known"); with
five-session holds the short leg is thinner still than over twenty, so it is expected not to run. The window starts after
y_known (on or after day2), so the release is outside it. The row set is conditional on later resolution.
"""

HEADLINE = ["revenue", "nongaap"]


def prepare(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["rk"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    c = c[c.family.isin(HEADLINE)].copy()
    hit, miss = c.y == 1, c.y == 0
    near, unl = c.rk > 2 / 3, c.rk <= 1 / 3
    c["ext"] = np.where(c.rk.notna() & c.y.notna(), 0.0, np.nan)
    c.loc[unl & hit, "ext"] = 1.0
    c.loc[near & miss, "ext"] = -1.0
    c["leg"] = None
    c.loc[unl & hit, "leg"] = "long"
    c.loc[near & miss, "leg"] = "short"
    c["a"], c["b5"] = lab.shift(c.y_known, 1), lab.shift(c.y_known, 5)
    c["d5"] = lab.cars(c, "a", "b5", model="ff3b", name="d5")
    c["d5m"] = lab.cars(c, "a", "b5", model="market", name="d5m")
    c["pa"], c["pb"] = lab.shift(c.y_known, -250), lab.shift(c.y_known, -30)
    c["pyr"] = lab.cars(c, "pa", "pb", model="market")
    return c


def run(lab):
    c = prepare(lab)
    on = {"realized": "b5", "t0": "y_known"}
    e = lab.early(c, t0="y_known")
    return {
        "primary": lab.slope(c, "d5", "ext", **on),
        "secondary": {
            "slope_early": lab.slope(c[e], "d5", "ext", **on),
            "slope_late": lab.slope(c[~e], "d5", "ext", **on),
            "slope_month": lab.slope(c, "d5", "ext", fe="M", **on),
            "slope_market": lab.slope(c, "d5m", "ext", **on),
            "slope_size": lab.slope(c, "d5", "ext", controls=["log_revenue_q"], **on),
            "slope_past_year": lab.slope(c, "d5", "ext", controls=["pyr"], **on),
            "alpha_ls5": lab.long_short(c, "leg", entry="y_known", last="b5", t0="y_known"),
        },
    }
