"""Interaction: does the probability say more about the release return at small companies than at large ones?"""
import pandas as pd

NAME = "interact_small_car"
FAMILY = "interactions"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. z: the claim's probability p as a z-score against the claims of its own family with a strictly earlier t0 (at least
50 of them). small: minus the z-score of log_revenue_q (the last first-reported quarterly revenue public at t0) against all claims
with a strictly earlier t0 (at least 50), so it is high for a small company. Signal: zx = z * small. Primary: the slope of `car`
(the three-day three-factor abnormal return at the claim's resolving release, realised on day2) on zx, with the two main effects z
and small as controls, errors clustered by company, per standard deviation of zx. The signal holds a feature of the company (size),
so it is not one of the seen probability-only results. Secondaries: the same slope on the rows dated on or before lab.early's day
and on the later rows; with log_revenue_q as a further control; with the market-adjusted `car_mkt`; the two main effects on the rows
that have zx (car on z with small as control; car on small with z as control); and the alpha of the interaction portfolio held from
the close of the entry day to the close of day +2 of the release: p legs from lab.pit_legs within family (above the 2/3 quantile of
the earlier p = high, at or below the 1/3 quantile = low, 100 earlier claims), size legs from lab.pit_legs of small over all earlier
claims (top third = small, bottom third = large); long the high-p claims of small companies and the low-p claims of large ones,
short the low-p claims of small companies and the high-p claims of large ones; claims in a middle third are not held.
No count of rows and no presence indicator is used.
"""

# Why it should work: a small company has few analysts and little institutional attention, so whether its guidance is believable is
# less likely to be in the price before the release. If p holds information at all, the release return should rise with p more
# steeply at small companies: the expected sign of the interaction is positive.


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
    c["small"] = -lab.pit_standardize(c, "log_revenue_q", kind="z", min_history=50)
    c["zx"] = c["z"] * c["small"]
    main = ["z", "small"]
    leg = cross_leg(lab.pit_legs(c, "p", by="family", min_history=100), lab.pit_legs(c, "small", min_history=100))
    early = lab.early(c)
    m = c[c["zx"].notna()]
    primary = lab.slope(c, "car", "zx", realized="day2", controls=main)
    secondary = {
        "early_half": lab.slope(c[early], "car", "zx", realized="day2", controls=main),
        "late_half": lab.slope(c[~early], "car", "zx", realized="day2", controls=main),
        "with_log_revenue": lab.slope(c, "car", "zx", realized="day2", controls=main + ["log_revenue_q"]),
        "market_adjusted": lab.slope(c, "car_mkt", "zx", realized="day2", controls=main),
        "main_effect_z": lab.slope(m, "car", "z", realized="day2", controls=["small"]),
        "main_effect_small": lab.slope(m, "car", "small", realized="day2", controls=["z"]),
        "interaction_long_short_to_release": lab.long_short(c, leg),
    }
    return {"primary": primary, "secondary": secondary}
