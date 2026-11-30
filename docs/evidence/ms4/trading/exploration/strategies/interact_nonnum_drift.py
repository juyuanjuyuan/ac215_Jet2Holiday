"""Interaction: does the probability say more about the 20 sessions after the filing for non-numeric claims than for numeric ones?"""
import numpy as np
import pandas as pd

NAME = "interact_nonnum_drift"
FAMILY = "interactions"
KIND = "slope"
SEEN = ""
PARENT = "interact_nonnum_car"
DESCRIPTION = """
Unit: one claim. z: the claim's probability p as a z-score against the claims of its own family with a strictly earlier t0 (at least
50). nonnum: 1 for a claim of the family non_numeric (a statement without a guided number, resolved from later filings), 0 for a
claim of the five families resolved against reported numbers (revenue, gross_margin, capex, nongaap, directional). Signal: zx = z *
nonnum, that is z for a non-numeric claim and 0 for the others. Outcome: `drift`, the three-factor abnormal return summed over the
20 sessions after the entry close (sessions +1 to +20 after the claim's entry_day), realised on the last of them. The window leaves
the resolving release out (it falls inside the span for about 2% of the claims), which is why SEEN is empty although the feature
is the family: the seen per-family results (V5) are about the release return and the hold to the release. Primary: the slope of
drift on zx with the main effects z and nonnum as controls, errors clustered by company, per standard deviation of zx: the
difference between the slope of the non-numeric claims and that of the others. All claims of one company-day share the outcome.
Secondaries: the same slope on the rows dated on or before lab.early's day and on the later rows; with log_revenue_q as a further
control; with the market-adjusted return of the same 20 sessions (`drift_mkt`); the two main effects on the rows that have zx
(drift on z with nonnum as control; drift on nonnum with z as control); and the alpha of the interaction portfolio held for the
same 20 sessions (entered at the close of entry_day, last day the 20th session after it): p legs from lab.pit_legs within family
(above the 2/3 quantile of the earlier p = high, at or below the 1/3 quantile = low, 100 earlier claims); long the high-p
non-numeric claims and the low-p claims of the other families, short the low-p non-numeric claims and the high-p claims of the
other families; the middle third of p is not held. With a 20-session hold the sessions between earnings seasons can be left out (a
leg below 10 positions): that alpha is the alpha of the sessions counted. The family of a row is a feature of the claim; no count
of rows and no presence indicator is used.
"""

# Why it should work: a guided number is in the consensus within days of the filing, so nothing about it is left for the weeks
# after. A statement without a number takes reading to assess (soft information is processed slowly), so if p measures how
# believable it is, the price should keep moving toward p after the filing for these claims only: expected sign positive.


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
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    main = ["z", "nonnum"]
    f_leg = pd.Series(np.where(soft, "long", "short"), index=c.index, dtype=object)
    leg = cross_leg(lab.pit_legs(c, "p", by="family", min_history=100), f_leg)
    early = lab.early(c)
    m = c[c["zx"].notna()]
    primary = lab.slope(c, "drift", "zx", realized="b", controls=main)
    secondary = {
        "early_half": lab.slope(c[early], "drift", "zx", realized="b", controls=main),
        "late_half": lab.slope(c[~early], "drift", "zx", realized="b", controls=main),
        "with_log_revenue": lab.slope(c, "drift", "zx", realized="b", controls=main + ["log_revenue_q"]),
        "market_adjusted": lab.slope(c, "drift_mkt", "zx", realized="b", controls=main),
        "main_effect_z": lab.slope(m, "drift", "z", realized="b", controls=["nonnum"]),
        "main_effect_nonnum": lab.slope(m, "drift", "nonnum", realized="b", controls=["z"]),
        "interaction_long_short_20_sessions": lab.long_short(c, leg, last="b"),
    }
    return {"primary": primary, "secondary": secondary}
