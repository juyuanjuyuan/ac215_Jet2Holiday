"""Claims the model expects to be missed (the low quintile of p within family and fold), and the return at their release."""
import numpy as np
import pandas as pd

NAME = "tails_low_quintile_release"
FAMILY = "tails"
KIND = "slope"
SEEN = "V6b of the trading test (Test 1 and Test 2 within family), seen on all development rows of 2019 to 2024 before the exploration: the same p and the same release return, a low-quintile indicator in place of the z-score"
PARENT = ""
DESCRIPTION = """
Signal, tail size and primary were fixed before any run of the family; the file was written after the search run of
tails_low_quintile_drift20 (primary t -1.22) and before any run on the release return.
Unit: one claim. The point-in-time rank of its probability p among the earlier claims (strictly earlier t0) of the same family
issued in the same calendar year, at least 50 of them (lab.pit_standardize, kind "rank", by family x issue year; the issue year
is the model's fold, and p is recalibrated every year). The first 50 claims of a family in a year get no rank, so gross margin
and directional claims are almost all left out. Signal `low`: 1 when the rank is at or below 0.2 (the lowest quintile: the
claims the model expects to be missed), 0 otherwise, missing without a rank. The quintile was fixed before any run.
Outcome: `car`, the three-factor abnormal return of day 0 to day +2 of the claim's resolving release, realised on day2.
Primary: the slope of `car` on `low`, not standardised (the mean difference between low-quintile claims and all other ranked
claims), with the size control log_revenue_q (on T0 columns the low quintile holds much smaller companies), clustered by company.
Secondary: without the size control; on the earlier and the later half (lab.early); with the market-adjusted return `car_mkt`;
with the high-quintile indicator as a second control (low against the middle three fifths); the high-quintile indicator (rank
above 0.8) in place of `low`; the slope on the rank itself (standardised: the whole range); the alpha of a portfolio short the
low-quintile claims and long all other ranked claims, each claim one position from the close of its entry day to the close of
day +2 of its release.
SEEN: the signal is built from p alone and the outcome is the release return, so it relates to V6b.
Rule 8: a claim is a row only if it was later resolved.
Hypothesis: the information of p is in the expected misses, not across the whole range. Most guidance is met (p is near 0.75),
so p separates little among ordinary claims; a low p marks guidance that is ambitious against the company's own record. If
investors take that guidance at face value until the numbers are out, the miss is news at the release and low-quintile claims
have a lower release return.
"""


def run(lab):
    c = lab.claims
    # the model's fold is the issue year: rank p only against earlier claims scored by the same fold
    c["fold"] = c.family + "_" + pd.to_datetime(c.t0_date).dt.year.astype(str)
    c["r"] = lab.pit_standardize(c, "p", by="fold", kind="rank", min_history=50)
    c["low"] = np.where(c.r.notna(), (c.r <= 0.2).astype(float), np.nan)
    c["high"] = np.where(c.r.notna(), (c.r > 0.8).astype(float), np.nan)
    # who is slow: investors who take ambitious guidance at face value until the release
    c["leg"] = np.where(c.low == 1, "short", np.where(c.low == 0, "long", None))
    size = ["log_revenue_q"]
    first, second = c[lab.early(c)], c[~lab.early(c)]
    return {
        "primary": lab.slope(c, "car", "low", realized="day2", controls=size, standardize=False),
        "secondary": {
            "no_size_control": lab.slope(c, "car", "low", realized="day2", standardize=False),
            "early_half": lab.slope(first, "car", "low", realized="day2", controls=size, standardize=False),
            "late_half": lab.slope(second, "car", "low", realized="day2", controls=size, standardize=False),
            "market_adjusted": lab.slope(c, "car_mkt", "low", realized="day2", controls=size, standardize=False),
            "low_against_middle": lab.slope(c, "car", "low", realized="day2", controls=["high", "log_revenue_q"],
                                            standardize=False),
            "high_tail": lab.slope(c, "car", "high", realized="day2", controls=size, standardize=False),
            "whole_range": lab.slope(c, "car", "r", realized="day2", controls=size),
            "alpha_low_against_rest_to_release": lab.long_short(c, "leg"),
        },
    }
