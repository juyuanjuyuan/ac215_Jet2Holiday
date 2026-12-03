"""Quintile legs instead of terciles, held to the release: long the high-quintile claims of p, short the low-quintile ones."""
import numpy as np
import pandas as pd

NAME = "tails_quintile_legs_release"
FAMILY = "tails"
KIND = "alpha"
SEEN = "V6b of the trading test (Test 2 within family), seen on all development rows of 2019 to 2024 before the exploration: the same p and a hold to the release, quintile legs in place of terciles"
PARENT = ""
DESCRIPTION = """
Signal, tail size and primary were fixed before any run of the family; the file was written after the search run of
tails_low_quintile_drift20 (primary t -1.22) and before any run on the release return.
Unit: one claim, one position per claim. The point-in-time rank of its probability p among the earlier claims (strictly earlier
t0) of the same family issued in the same calendar year, at least 50 of them (lab.pit_standardize, kind "rank", by family x issue
year; the issue year is the model's fold, and p is recalibrated every year). The first 50 claims of a family in a year get no
rank, so gross margin and directional claims are almost all left out. Legs: long when the rank is above 0.8, short when it is at
or below 0.2, nothing in between (the breakpoints of lab.pit_legs with low=0.2 and high=0.8, fixed before any run; the reference
strategy uses terciles against the whole history of the family).
Positions: entered at the close of the claim's entry day and held to the close of day +2 of its resolving release (the lab's
default); a claim not yet released is held to the lab's last day.
Primary: the gross alpha a year of long minus short on the three factors plus momentum (lab.long_short, default factors and
minimum of 10 positions a leg).
Secondary: the long leg alone and the short leg alone (the one leg against the risk-free rate on the same factors; for the short
leg alone a positive alpha means that the low-quintile companies lost against the factors); the long-short alpha of the claims
of the earlier and of the later half (lab.early); the slope of the release return `car` on the tail (1 high, 0 low, the middle
left out; not standardised: high minus low) with the size control log_revenue_q, clustered by company.
SEEN: the signal is built from p alone and the position holds the release, so it relates to V6b.
Rule 8: a claim is a row only if it was later resolved. A one-legged portfolio holds companies whose claims were later resolved,
so its alpha is conditional on the row set and is also the alpha of the universe over the period; only the difference between
the legs speaks about p.
Hypothesis: if p carries information up to the release, it is at the two ends (expected misses lose, near-certain claims gain,
because investors take guidance at face value until the numbers are out), and the middle three fifths only add noise to a
tercile sort.
"""


def run(lab):
    c = lab.claims
    # the model's fold is the issue year: rank p only against earlier claims scored by the same fold
    c["fold"] = c.family + "_" + pd.to_datetime(c.t0_date).dt.year.astype(str)
    c["r"] = lab.pit_standardize(c, "p", by="fold", kind="rank", min_history=50)
    # who is slow: investors who take guidance at face value until the numbers are out; the ends of p say where it is wrong
    c["leg"] = np.where(c.r > 0.8, "long", np.where(c.r <= 0.2, "short", None))
    c["long_only"] = np.where(c.r > 0.8, "long", None)
    c["short_only"] = np.where(c.r <= 0.2, "short", None)
    c["tail"] = np.where(c.r > 0.8, 1.0, np.where(c.r <= 0.2, 0.0, np.nan))
    first, second = c[lab.early(c)], c[~lab.early(c)]
    return {
        "primary": lab.long_short(c, "leg"),
        "secondary": {
            "long_leg_alone": lab.long_short(c, "long_only"),
            "short_leg_alone": lab.long_short(c, "short_only"),
            "early_half": lab.long_short(first, "leg"),
            "late_half": lab.long_short(second, "leg"),
            "slope_tail_release": lab.slope(c, "car", "tail", realized="day2", controls=["log_revenue_q"],
                                            standardize=False),
        },
    }
