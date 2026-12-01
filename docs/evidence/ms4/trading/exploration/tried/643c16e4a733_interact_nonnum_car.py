"""Interaction: does the probability say more about the release return for non-numeric claims than for claims about a number?"""
import numpy as np
import pandas as pd

NAME = "interact_nonnum_car"
FAMILY = "interactions"
KIND = "slope"
SEEN = ("V5 of the trading test: Test 1's slope was seen per family on all development rows; this interaction is close to the "
        "non-numeric family's slope minus the slope of the other five families, and its outcome is the release return")
PARENT = ""
DESCRIPTION = """
Unit: one claim. z: the claim's probability p as a z-score against the claims of its own family with a strictly earlier t0 (at least
50). nonnum: 1 for a claim of the family non_numeric (a statement without a guided number, resolved from later filings), 0 for a
claim of the five families resolved against reported numbers (revenue, gross_margin, capex, nongaap, directional). Signal: zx = z *
nonnum, that is z for a non-numeric claim and 0 for the others. Primary: the slope of `car` (the three-day three-factor abnormal
return at the claim's resolving release, realised on day2) on zx, with the main effects z and nonnum as controls, errors clustered
by company, per standard deviation of zx: the difference between the slope of the non-numeric claims and that of the others. The
feature is the family itself and the outcome holds the release, so the result follows roughly from the per-family slopes already
seen (V5): SEEN is set. Secondaries: the same slope on the rows dated on or before lab.early's day and on the later rows; with
log_revenue_q as a further control; with the market-adjusted `car_mkt`; the two main effects on the rows that have zx (car on z
with nonnum as control; car on nonnum with z as control); and the alpha of the interaction portfolio held from the close of the
entry day to the close of day +2 of the release: p legs from lab.pit_legs within family (above the 2/3 quantile of the earlier p =
high, at or below the 1/3 quantile = low, 100 earlier claims); long the high-p non-numeric claims and the low-p claims of the
other families, short the low-p non-numeric claims and the high-p claims of the other families; the middle third of p is not held.
The family of a row is a feature of the claim; no count of rows and no presence indicator is used.
"""

# Why it should work: guidance about a number is turned into a consensus figure within days, and whether it will be met is what
# analysts are paid to judge. A statement without a number has no consensus figure and takes reading to assess (soft information
# is costly to process), so a probability that it will be fulfilled is less likely to be in the price: expected sign positive.


def cross_leg(p_leg, f_leg):
    agree = ((p_leg == "long") & (f_leg == "long")) | ((p_leg == "short") & (f_leg == "short"))
    cross = ((p_leg == "long") & (f_leg == "short")) | ((p_leg == "short") & (f_leg == "long"))
    leg = pd.Series([None] * len(p_leg), index=p_leg.index, dtype=object)
    leg[agree] = "long"
    leg[cross] = "short"
    return leg


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    soft = c["family"] == "non_numeric"
    c["nonnum"] = soft.astype(float)
    c["zx"] = c["z"] * c["nonnum"]
    main = ["z", "nonnum"]
    f_leg = pd.Series(np.where(soft, "long", "short"), index=c.index, dtype=object)
    leg = cross_leg(lab.pit_legs(c, "p", by="family", min_history=100), f_leg)
    early = lab.early(c)
    m = c[c["zx"].notna()]
    primary = lab.slope(c, "car", "zx", realized="day2", controls=main)
    secondary = {
        "early_half": lab.slope(c[early], "car", "zx", realized="day2", controls=main),
        "late_half": lab.slope(c[~early], "car", "zx", realized="day2", controls=main),
        "with_log_revenue": lab.slope(c, "car", "zx", realized="day2", controls=main + ["log_revenue_q"]),
        "market_adjusted": lab.slope(c, "car_mkt", "zx", realized="day2", controls=main),
        "main_effect_z": lab.slope(m, "car", "z", realized="day2", controls=["nonnum"]),
        "main_effect_nonnum": lab.slope(m, "car", "nonnum", realized="day2", controls=["z"]),
        "interaction_long_short_to_release": lab.long_short(c, leg),
    }
    return {"primary": primary, "secondary": secondary}
