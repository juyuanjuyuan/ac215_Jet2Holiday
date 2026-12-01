"""Interaction: does the probability say more about the release return when the target period ends soon after t0?"""
import pandas as pd

NAME = "interact_horizon_car"
FAMILY = "interactions"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim that names a target period (period_end is missing for about a third of the non-numeric claims; those rows have no
signal). z: the claim's probability p as a z-score against the claims of its own family with a strictly earlier t0 (at least 50).
h: the horizon in calendar days, period_end minus t0_date (nominal; it can be negative when the period has already ended). near:
0.5 minus the share of all claims with a strictly earlier t0 whose h is at or below the claim's h (lab.pit_standardize, kind rank,
at least 50), so it runs from -0.5 (the longest horizon seen so far) to 0.5 (the shortest). The rank is over all families, because
the argument is about time itself; h has two modes (a quarter ahead, a fiscal year ahead) and a long tail, hence a rank and not a
z-score. Signal: zx = z * near. Primary: the slope of `car` (the three-day three-factor abnormal return at the claim's resolving
release, realised on day2) on zx, with the main effects z and near as controls, errors clustered by company, per standard deviation
of zx. The signal holds a feature of the claim (its horizon), so it is not one of the seen probability-only results. Secondaries:
the same slope on the rows dated on or before lab.early's day and on the later rows; with log_revenue_q as a further control; with
the market-adjusted `car_mkt`; the two main effects on the rows that have zx (car on z with near as control; car on near with z as
control); the same interaction slope with the three-factor abnormal return of the 20 sessions after the entry close as the outcome
(sessions +1 to +20 after entry_day, realised on the last of them; the release falls inside that span for about 2% of the claims);
and the alpha of the interaction portfolio held from the close of the entry day to the close of day +2 of the release: p legs from
lab.pit_legs within family (above the 2/3 quantile of the earlier p = high, at or below the 1/3 quantile = low, 100 earlier
claims), horizon legs from lab.pit_legs of near over all earlier claims (top third = near, bottom third = far); long the high-p
near claims and the low-p far claims, short the low-p near claims and the high-p far claims; middle thirds are not held.
No count of rows and no presence indicator is used.
"""

# Why it should work: a claim about the quarter in progress is resolved by the next release with nothing reported in between, so
# whatever the market has not taken from p arrives in the three days of that release. A claim about a fiscal year is resolved after
# several interim reports that reveal most of the outcome early, so the last release holds little of it. If p holds information,
# the release return should rise with p more steeply for near claims: the expected sign of the interaction is positive.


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
    c["h"] = (c["period_end"] - c["t0_date"]).dt.days
    c["near"] = 0.5 - lab.pit_standardize(c, "h", kind="rank", min_history=50)
    c["zx"] = c["z"] * c["near"]
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    main = ["z", "near"]
    leg = cross_leg(lab.pit_legs(c, "p", by="family", min_history=100), lab.pit_legs(c, "near", min_history=100))
    early = lab.early(c)
    m = c[c["zx"].notna()]
    primary = lab.slope(c, "car", "zx", realized="day2", controls=main)
    secondary = {
        "early_half": lab.slope(c[early], "car", "zx", realized="day2", controls=main),
        "late_half": lab.slope(c[~early], "car", "zx", realized="day2", controls=main),
        "with_log_revenue": lab.slope(c, "car", "zx", realized="day2", controls=main + ["log_revenue_q"]),
        "market_adjusted": lab.slope(c, "car_mkt", "zx", realized="day2", controls=main),
        "main_effect_z": lab.slope(m, "car", "z", realized="day2", controls=["near"]),
        "main_effect_near": lab.slope(m, "car", "near", realized="day2", controls=["z"]),
        "drift_20_sessions": lab.slope(c, "drift", "zx", realized="b", controls=main),
        "interaction_long_short_to_release": lab.long_short(c, leg),
    }
    return {"primary": primary, "secondary": secondary}
