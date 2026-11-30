"""Quintile legs instead of terciles: long the high-quintile company-days of p, short the low-quintile ones, for 20 sessions."""
import numpy as np
import pandas as pd

NAME = "tails_quintile_legs_hold20"
FAMILY = "tails"
KIND = "alpha"
SEEN = ""
PARENT = ""
DESCRIPTION = """
The same signal as tails_low_quintile_drift20 and tails_high_quintile_drift20, the two tails against each other. Its signal, tail
size and primary were fixed together with theirs, before any run; the file itself was written after the search run of
tails_low_quintile_drift20 (primary t -1.22) and before the run of tails_high_quintile_drift20.
Unit: one company-day of issue (lab.events), one position per company-day. Step 1, per claim: the point-in-time rank of its
probability p among the earlier claims (strictly earlier t0) of the same family issued in the same calendar year, at least 50 of
them (lab.pit_standardize, kind "rank", by family x issue year; the issue year is the model's fold). The first 50 claims of a
family in a year get no rank, so gross margin and directional claims are almost all left out. Step 2, per company-day: the mean
of the ranks of its claims. Step 3: the rank of that mean among all earlier company-days (at least 100). Legs: long when that
rank is above 0.8, short when it is at or below 0.2, nothing in between (quintile legs, fixed before any run; the reference
strategy uses terciles of the claims).
Positions: entered at the close of the company-day's entry day (the latest entry day of its claims) and held for the next 20
sessions. The resolving release of a claim falls inside these 20 sessions for about 2% of the claims; otherwise the position
leaves the release out, hence SEEN = "".
Primary: the gross alpha a year of long minus short on the three factors plus momentum (lab.long_short, default factors and
minimum of 10 positions a leg). With a 20-session hold about half of the sessions, those between earnings seasons, are left out
because a leg holds fewer than 10 positions: the alpha is the alpha of the sessions counted.
Secondary: the long leg alone and the short leg alone (the one leg against the risk-free rate on the same factors; for the short
leg alone a positive alpha means that the low-quintile companies lost against the factors); the long-short alpha of the earlier
and of the later half of the company-days (lab.early); the slope of the 20-session three-factor abnormal return on the tail
(1 high, 0 low, the middle left out; not standardised: high minus low) with the size control log_revenue_q, clustered by company.
Rule 8: a claim is a row only if it was later resolved, and a company-day exists only if one of its claims was. A one-legged
portfolio holds companies whose claims were later resolved, so its alpha is conditional on the row set and is also the alpha of
the universe over the period; only the difference between the legs speaks about p. The mean of step 2 is over the rows of the
day.
Hypothesis: if p carries information for the weeks after the guidance at all, it is at the two ends (expected misses drift
down, near-certain claims drift up, because analysts anchor on the guided numbers), and the middle three fifths only add noise
to a tercile sort.
"""


def run(lab):
    c = lab.claims
    # the model's fold is the issue year: rank p only against earlier claims scored by the same fold
    c["fold"] = c.family + "_" + pd.to_datetime(c.t0_date).dt.year.astype(str)
    c["r"] = lab.pit_standardize(c, "p", by="fold", kind="rank", min_history=50)
    rbar = c.groupby(["cik", "t0_date"]).r.mean().rename("rbar").reset_index()
    e = lab.events()[["event_id", "cik", "t0_date", "entry_day", "log_revenue_q"]]
    e = e.merge(rbar, on=["cik", "t0_date"], how="left")
    e["rr"] = lab.pit_standardize(e, "rbar", kind="rank", min_history=100)
    e["leg"] = np.where(e.rr > 0.8, "long", np.where(e.rr <= 0.2, "short", None))
    e["long_only"] = np.where(e.rr > 0.8, "long", None)
    e["short_only"] = np.where(e.rr <= 0.2, "short", None)
    e["tail"] = np.where(e.rr > 0.8, 1.0, np.where(e.rr <= 0.2, 0.0, np.nan))
    # who is slow: analysts anchored on the guided numbers at both ends; 20 sessions after the entry close leave the release out
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", name="drift")
    first, second = e[lab.early(e)], e[~lab.early(e)]
    return {
        "primary": lab.long_short(e, "leg", entry="entry_day", last="b"),
        "secondary": {
            "long_leg_alone": lab.long_short(e, "long_only", entry="entry_day", last="b"),
            "short_leg_alone": lab.long_short(e, "short_only", entry="entry_day", last="b"),
            "early_half": lab.long_short(first, "leg", entry="entry_day", last="b"),
            "late_half": lab.long_short(second, "leg", entry="entry_day", last="b"),
            "slope_tail_drift20": lab.slope(e, "drift", "tail", realized="b", controls=["log_revenue_q"],
                                            standardize=False),
        },
    }
