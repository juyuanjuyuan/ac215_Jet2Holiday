"""Interaction: does the probability say more about the release return when the guided range is wide (a vague numeric claim)?"""
import numpy as np
import pandas as pd

NAME = "interact_width_car"
FAMILY = "interactions"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one numeric claim, that is a claim with guided_low and guided_high (revenue, gross margin, capex and non-GAAP claims; the
directional and non-numeric claims have no range and no signal). z: the claim's probability p as a z-score against the claims of
its own family with a strictly earlier t0 (at least 50). width: for a quantity stated as a level (its `quantity` name holds neither
"pct" nor "bps"), |guided_high - guided_low| divided by the absolute midpoint (missing when the midpoint is 0); for a quantity
stated in per cent or basis points (a growth rate, a margin), |guided_high - guided_low| itself, because a range of 1% to 3% growth
is not a 100% wide claim. wide: the share of the earlier claims of the same `quantity` (strictly earlier t0, at least 50) whose
width is at or below the claim's, minus 0.5 (lab.pit_standardize, kind rank, by quantity), so widths are compared only among
claims stated in the same way; a point value (width 0, about 40% of the numeric claims) has the lowest rank. Signal: zx = z * wide.
Primary: the slope of `car` (the three-day three-factor abnormal return at the claim's resolving release, realised on day2) on zx,
with the main effects z and wide as controls, errors clustered by company, per standard deviation of zx. The signal holds a feature
of the claim (its guided width), so it is not one of the seen probability-only results. Secondaries: the same slope on the rows
dated on or before lab.early's day and on the later rows; with log_revenue_q as a further control; with the market-adjusted
`car_mkt`; the two main effects on the rows that have zx (car on z with wide as control; car on wide with z as control); the same
interaction slope with the three-factor abnormal return of the 20 sessions after the entry close as the outcome (sessions +1 to
+20 after entry_day, realised on the last of them; the release falls inside that span for about 2% of the claims); and the alpha
of the interaction portfolio held from the close of the entry day to the close of day +2 of the release: p legs from lab.pit_legs
within family (above the 2/3 quantile of the earlier p = high, at or below the 1/3 quantile = low, 100 earlier claims), width
legs from lab.pit_legs of width within quantity (above the 2/3 quantile of the earlier widths = wide, at or below the 1/3 quantile
= narrow, mostly point values; 100 earlier claims); long the high-p wide claims and the low-p narrow claims, short the low-p wide
claims and the high-p narrow claims; middle thirds are not held. No count of rows and no presence indicator is used.
"""

# Why it should work: a tight range or a point value gives analysts a number to anchor on, and whether it is met is followed
# closely; a wide range leaves room for disagreement about where the company will land, and missing a wide range is a large
# shortfall. If p holds information the price lacks, it should be in the vague claims: the expected sign is positive.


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
    c["qty"] = c["quantity"].fillna("none")
    in_points = c["qty"].str.contains("pct|bps")
    span = (c["guided_high"] - c["guided_low"]).abs()
    mid = ((c["guided_high"] + c["guided_low"]) / 2).abs()
    c["width"] = np.where(in_points, span, span / mid.where(mid > 0))
    c["wide"] = lab.pit_standardize(c, "width", by="qty", kind="rank", min_history=50) - 0.5
    c["zx"] = c["z"] * c["wide"]
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    main = ["z", "wide"]
    leg = cross_leg(lab.pit_legs(c, "p", by="family", min_history=100), lab.pit_legs(c, "width", by="qty", min_history=100))
    early = lab.early(c)
    m = c[c["zx"].notna()]
    primary = lab.slope(c, "car", "zx", realized="day2", controls=main)
    secondary = {
        "early_half": lab.slope(c[early], "car", "zx", realized="day2", controls=main),
        "late_half": lab.slope(c[~early], "car", "zx", realized="day2", controls=main),
        "with_log_revenue": lab.slope(c, "car", "zx", realized="day2", controls=main + ["log_revenue_q"]),
        "market_adjusted": lab.slope(c, "car_mkt", "zx", realized="day2", controls=main),
        "main_effect_z": lab.slope(m, "car", "z", realized="day2", controls=["wide"]),
        "main_effect_wide": lab.slope(m, "car", "wide", realized="day2", controls=["z"]),
        "drift_20_sessions": lab.slope(c, "drift", "zx", realized="b", controls=main),
        "interaction_long_short_to_release": lab.long_short(c, leg),
    }
    return {"primary": primary, "secondary": secondary}
