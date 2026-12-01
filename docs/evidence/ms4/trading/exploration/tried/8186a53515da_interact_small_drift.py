"""Interaction: does the probability say more about the 20 sessions after the filing at small companies than at large ones?"""
import pandas as pd

NAME = "interact_small_drift"
FAMILY = "interactions"
KIND = "slope"
SEEN = ""
PARENT = "interact_small_car"
DESCRIPTION = """
Unit: one claim. z: the claim's probability p as a z-score against the claims of its own family with a strictly earlier t0 (at least
50 of them). small: minus the z-score of log_revenue_q (the last first-reported quarterly revenue public at t0) against all claims
with a strictly earlier t0 (at least 50), so it is high for a small company. Signal: zx = z * small. Outcome: `drift`, the
three-factor abnormal return summed over the 20 sessions after the entry close (sessions +1 to +20 after the claim's entry_day),
realised on the last of them. The window leaves the resolving release out (it falls inside the span for about 2% of the claims),
and the signal holds a feature of the company, so SEEN is empty. Primary: the slope of drift on zx with the two main effects z and
small as controls, errors clustered by company, per standard deviation of zx. All claims of one company-day share the outcome.
Secondaries: the same slope on the rows dated on or before lab.early's day and on the later rows; with log_revenue_q as a further
control; with the market-adjusted return of the same 20 sessions (`drift_mkt`); the two main effects on the rows that have zx
(drift on z with small as control; drift on small with z as control); and the alpha of the interaction portfolio held for the same
20 sessions (entered at the close of entry_day, last day the 20th session after it): p legs from lab.pit_legs within family (above
the 2/3 quantile of the earlier p = high, at or below the 1/3 quantile = low, 100 earlier claims), size legs from lab.pit_legs of
small over all earlier claims (top third = small, bottom third = large); long the high-p claims of small companies and the low-p
claims of large ones, short the low-p claims of small companies and the high-p claims of large ones; middle thirds are not held.
With a 20-session hold the sessions between earnings seasons can be left out (a leg below 10 positions): that alpha is the alpha of
the sessions counted. No count of rows and no presence indicator is used.
"""

# Why it should work: the filing that carries the guidance is read at once for a large company and slowly for a small one (few
# analysts, little institutional attention). If p measures how believable the guidance is, the price of a small company should
# keep moving toward it in the weeks after the filing, and that of a large company should not: the expected sign is positive.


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
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    main = ["z", "small"]
    leg = cross_leg(lab.pit_legs(c, "p", by="family", min_history=100), lab.pit_legs(c, "small", min_history=100))
    early = lab.early(c)
    m = c[c["zx"].notna()]
    primary = lab.slope(c, "drift", "zx", realized="b", controls=main)
    secondary = {
        "early_half": lab.slope(c[early], "drift", "zx", realized="b", controls=main),
        "late_half": lab.slope(c[~early], "drift", "zx", realized="b", controls=main),
        "with_log_revenue": lab.slope(c, "drift", "zx", realized="b", controls=main + ["log_revenue_q"]),
        "market_adjusted": lab.slope(c, "drift_mkt", "zx", realized="b", controls=main),
        "main_effect_z": lab.slope(m, "drift", "z", realized="b", controls=["small"]),
        "main_effect_small": lab.slope(m, "drift", "small", realized="b", controls=["z"]),
        "interaction_long_short_20_sessions": lab.long_short(c, leg, last="b"),
    }
    return {"primary": primary, "secondary": secondary}
