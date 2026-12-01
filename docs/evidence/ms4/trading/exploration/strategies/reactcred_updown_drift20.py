"""Credibility after a positive and after a negative three-session reaction, as two indicators: which side carries it?"""
import numpy as np
import pandas as pd

# Why it should work (written before the first run). The product of reaction and credibility says two things at once. After a
# POSITIVE reaction: guidance the model doubts was cheered too much and fades, credible guidance keeps its gain (slope of the
# later return on credibility positive). After a NEGATIVE reaction the product says the mirror image (credible bad news
# continues: slope negative), but the plain reading of p says the opposite (guidance likely to be missed has more bad news to
# come: slope positive). The good-news side is where both readings agree, and where the slow party is clear: investors who
# take optimistic guidance at face value. So the primary, sign fixed here, is the POSITIVE slope on credibility after a
# positive reaction; the negative-reaction side is reported next to it as the diagnostic the question asks for.
NAME = "reactcred_updown_drift20"
FAMILY = "reaction_credibility"
KIND = "slope"
SEEN = ""
PARENT = "reactcred_product_drift20"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Dated on b = the second session after the day's entry day (the latest entry day
among its claims); nothing is measured before the close of b.
Reaction: the three-factor abnormal return (model ff3) summed over the entry day and the two sessions after it (a to b). Two
indicators: up = 1 when it is above zero, down = 1 when it is zero or below (both empty without a reaction). Only the sign of
the reaction is used.
Credibility: each claim's p as a z-score against the earlier claims of its own family and issue year (strictly earlier t0, at
least 30 of them); the company-day's credibility is the mean of that z over its claims that have one (rule 8 applies to the
mean as to every company-day mean; no count or presence indicator is a signal).
Signals: x_up = up times credibility, x_dn = down times credibility.
Outcome: the abnormal return of sessions 1 to 20 after b (entry day +3 to +22), betas without the intercept (ff3b), realised on
its last day. The window leaves the release out: a resolving release falls inside it for about 2% of the claims.
Primary: the slope of that return on x_up with the controls up and x_dn (the slope on credibility among positive reactions),
clustered by company. Expected sign: POSITIVE (a positive reaction to doubted guidance fades, one to credible guidance holds).
Secondaries: that slope on the two halves (lab.early on b), with log_revenue_q, within the month of the outcome (fe M), on the
market-adjusted return of the same window, and with the stock's market-adjusted return of sessions -250 to -30 before the entry
day as a control; the slope on x_dn with the controls up and x_up (credibility among negative reactions; negative if credible
bad news continues, positive if doubted guidance has more bad news to come), on all rows, on the two halves, within the month
and with the past-year control; two long-shorts on credibility (long above the 2/3 quantile of the credibility of earlier
company-days, short at or below the 1/3, at least 100 earlier company-days), one over the positive reactions and one over the
negative ones, entered at the close of b and held 20 sessions. Each leg is a sixth of the company-days, so most sessions
outside the earnings seasons are left out as thin (fewer than 10 positions in a leg): the alphas are those of the sessions
counted. Nothing is fitted.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zp"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    day = c.groupby(["cik", "t0_date"], as_index=False).agg(cred=("zp", "mean"))
    e = lab.events().merge(day, on=["cik", "t0_date"], how="left")

    e["a"], e["b"] = e.entry_day, lab.shift(e.entry_day, 2)
    e["o1"], e["o2"] = lab.shift(e.entry_day, 3), lab.shift(e.entry_day, 22)
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["react"] = lab.cars(e, "a", "b", model="ff3")
    e["past"] = lab.cars(e, "pa", "pb", model="market")
    e["drift"] = lab.cars(e, "o1", "o2", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "o1", "o2", model="market", name="drift_mkt")

    e["up"] = np.where(e.react.isna(), np.nan, (e.react > 0).astype(float))
    e["x_up"] = e.up * e.cred
    e["x_dn"] = (1.0 - e.up) * e.cred
    tercile = lab.pit_legs(e, "cred", min_history=100, t0="b")
    e["leg_up"] = pd.Series([v if u == 1.0 and v in ("long", "short") else None for v, u in zip(tercile, e.up)],
                            index=e.index, dtype=object)
    e["leg_dn"] = pd.Series([v if u == 0.0 and v in ("long", "short") else None for v, u in zip(tercile, e.up)],
                            index=e.index, dtype=object)
    cu, cd = ["up", "x_dn"], ["up", "x_up"]
    early = lab.early(e, t0="b")
    kw = dict(realized="o2", t0="b")
    return {
        "primary": lab.slope(e, "drift", "x_up", controls=cu, **kw),
        "secondary": {
            "up_early_half": lab.slope(e[early], "drift", "x_up", controls=cu, **kw),
            "up_late_half": lab.slope(e[~early], "drift", "x_up", controls=cu, **kw),
            "up_with_size": lab.slope(e, "drift", "x_up", controls=cu + ["log_revenue_q"], **kw),
            "up_within_month": lab.slope(e, "drift", "x_up", controls=cu, fe="M", **kw),
            "up_market_adjusted": lab.slope(e, "drift_mkt", "x_up", controls=cu, **kw),
            "up_past_year_control": lab.slope(e, "drift", "x_up", controls=cu + ["past"], **kw),
            "down": lab.slope(e, "drift", "x_dn", controls=cd, **kw),
            "down_early_half": lab.slope(e[early], "drift", "x_dn", controls=cd, **kw),
            "down_late_half": lab.slope(e[~early], "drift", "x_dn", controls=cd, **kw),
            "down_within_month": lab.slope(e, "drift", "x_dn", controls=cd, fe="M", **kw),
            "down_past_year_control": lab.slope(e, "drift", "x_dn", controls=cd + ["past"], **kw),
            "long_short_up_20": lab.long_short(e, "leg_up", entry="b", last="o2", t0="b"),
            "long_short_down_20": lab.long_short(e, "leg_dn", entry="b", last="o2", t0="b"),
        },
    }
