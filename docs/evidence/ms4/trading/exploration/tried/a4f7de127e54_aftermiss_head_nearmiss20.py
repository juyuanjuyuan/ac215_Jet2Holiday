"""After the verdict, headline families: does a near-certain revenue or non-GAAP claim that missed keep falling for 20 sessions?"""
import numpy as np

NAME = "aftermiss_head_nearmiss20"
FAMILY = "after_the_verdict_extremes"
KIND = "slope"
SEEN = ""
PARENT = "aftermiss_head_ls20"
DESCRIPTION = """
The owner's short leg alone: short a near-certain headline claim that missed. Unit: one claim of the headline families (revenue,
nongaap), dated on its verdict day `y_known` (t0="y_known"). Near-certain from T0 facts: `rk`, the rank of the claim's p (share of
the history at or below it) against the strictly earlier claims of its own family and issue year (`fold` = the year of t0_date;
lab.pit_standardize kind="rank", by=["family", "fold"], min_history=30; computed on all claims, then the headline families
selected), above 2/3. Signal `nm`, from the verdict y public on y_known: 1 for a near-certain claim that missed (y = 0), 0 for
every other headline claim with a rank and a verdict, NaN without a rank or a verdict.
Outcome: the abnormal return of sessions 1 to 20 after y_known (lab.shift(y_known, 1) to lab.shift(y_known, 20), model "ff3b",
the betas without intercept, as in aftermiss_head_ls20), realised on the window's last day b.
Primary: lab.slope(c, "d20", "nm", realized="b", t0="y_known"), clustered by company, per standard deviation of nm. A slope, not
the one-legged alpha, because the short leg is too thin for the alpha: aftermiss_head_ls20 (the same legs held 20 sessions) found
fewer than 30 sessions with 10 positions in each leg, so a one-legged alpha of the short leg cannot run at search size. The
one-legged alpha is still a secondary (it is the owner's trade; it is conditional on the row set, rule 8, and is expected not
to run). The slope compares the near-certain misses with all other headline claims after their verdicts, so it is a relative
return, not the absolute return of a short.
Expected sign (written before the first run): NEGATIVE (drift: the price of a near-certain miss keeps falling against the other
headline claims). Why: the guidance was confident and the market had priced its fulfilment; investors and analysts anchored on
it treat the miss as transitory and revise slowly, so the price adjusts over weeks rather than at the release. Note before the
run: aftermiss_head_ls20's slope of the same window on the signed extreme indicator (+1 unlikely hit, -1 near-certain miss) was
-0.17 pp (t -0.57), the sign against drift, so this file has a weak prior.
Secondaries: the same slope on the two halves (lab.early on y_known), within the month (fe="M"), with model "market", with the
control log_revenue_q, with a control for the stock's market-adjusted return of sessions -250 to -30 before y_known; the same
slope among near-certain claims only (rk > 2/3, a T0 selection: a miss against a hit of an equally confident claim); and the
one-legged alpha: short the near-certain misses from the close of y_known through b, one position per claim (a release that
misses two near-certain headline targets counts twice), lab.long_short with entry="y_known", last="b", t0="y_known". The window
starts after y_known (on or after day2), so the release is outside it; it holds the company's next release for very few claims.
The row set is conditional on later resolution (rule 8): the 0 group holds only claims that were later resolved.
"""

HEADLINE = ["revenue", "nongaap"]


def prepare(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["rk"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    c = c[c.family.isin(HEADLINE)].copy()
    near_miss = (c.rk > 2 / 3) & (c.y == 0)
    c["nm"] = np.where(c.rk.notna() & c.y.notna(), 0.0, np.nan)
    c.loc[near_miss, "nm"] = 1.0
    c["leg_short"] = np.where(near_miss, "short", None)
    c["a"], c["b"] = lab.shift(c.y_known, 1), lab.shift(c.y_known, 20)
    c["d20"] = lab.cars(c, "a", "b", model="ff3b", name="d20")
    c["d20m"] = lab.cars(c, "a", "b", model="market", name="d20m")
    c["pa"], c["pb"] = lab.shift(c.y_known, -250), lab.shift(c.y_known, -30)
    c["pyr"] = lab.cars(c, "pa", "pb", model="market")
    return c


def run(lab):
    c = prepare(lab)
    on = {"realized": "b", "t0": "y_known"}
    e = lab.early(c, t0="y_known")
    near = c.rk > 2 / 3
    return {
        "primary": lab.slope(c, "d20", "nm", **on),
        "secondary": {
            "slope_early": lab.slope(c[e], "d20", "nm", **on),
            "slope_late": lab.slope(c[~e], "d20", "nm", **on),
            "slope_month": lab.slope(c, "d20", "nm", fe="M", **on),
            "slope_market": lab.slope(c, "d20m", "nm", **on),
            "slope_size": lab.slope(c, "d20", "nm", controls=["log_revenue_q"], **on),
            "slope_past_year": lab.slope(c, "d20", "nm", controls=["pyr"], **on),
            "slope_near_certain_only": lab.slope(c[near], "d20", "nm", **on),
            "alpha_short_leg_only": lab.long_short(c, "leg_short", entry="y_known", last="b", t0="y_known"),
        },
    }
