"""Does the probability matter more at the release for a claim that is the company's first for its target period?"""
import numpy as np
import pandas as pd

# Why it could work. A first guide for a period (an initiation) meets a market that has no earlier company guide for that target and
# has not yet seen the company walk it up or down; a repeat comes after one or more quarterly reports and after the market's own
# reaction to the earlier guide. If investors take a first guide at face value and are slow to weigh how credible it is (what p
# measures: will the company deliver what it said), the part of p that is not priced is largest at initiation, and the release that
# resolves the claim surprises in p's direction more for an initiation than for a repeat. Written before the first run: the
# interaction is POSITIVE.

NAME = "init_zxinit_car"
FAMILY = "initiation_and_horizon"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Fold-aware z: the claim's probability p as a z-score against the earlier claims (strictly earlier t0) of its own
family and issue year (lab.pit_standardize, by family and fold, at least 30 of them; the first 30 claims of a family in a year have
no z, which leaves out much of January). Initiation flag, a T0 fact: 1 when no claim of the same company, family, target_fy,
target_fq and target_is_fy has a strictly earlier t0 date, 0 when one has; claims of the same day for the same target are all
initiations; claims without a target period (18% of the rows, all non-numeric) have no flag and are left out. Signal: z times the
flag. Primary: the slope of the three-day abnormal return at the claim's resolving release (car, realised on day2) on z times the
flag, with both main effects (z, the flag) as controls, clustered by company: the difference between the slope of car on z among
initiations and among repeats, per standard deviation of the product. Expected sign, written before the first run: positive.
SEEN is empty because the signal uses the company's earlier rows (the flag), not probability columns alone.
Rule 8: the flag is built from the presence of earlier rows, and it is essential here (initiation is the subject). A claim is a
row only if it was later resolved, so an earlier guide for the same target that was withdrawn or never resolved is not a row and
its repeat counts as an initiation; claims issued before 2019 are not in the lab, so some repeats of early 2019 count as
initiations too (the later half is free of that).
Season: initiations of annual guidance cluster in the first quarter and their resolving releases a year later in the same
months, so the flag is partly a season flag. The within-month slope (fe="M") compares only claims whose release fell in the same
calendar month, so a shock common to a month of releases (the spring of 2020) cannot produce it; a slope that is there without it
and gone with it is the season, not the initiation.
Secondary: the same slope on the earlier and the later half (lab.early), within the month of the release, with log_revenue_q
added, on the market-adjusted release return (car_mkt), and with the long-horizon flag (period_end more than 180 days after the
t0 date) and z times that flag added as controls (initiation against horizon); and one long-short alpha that is the interaction as
a portfolio: with breakpoints of z at the 1/3 and 2/3 quantiles of the earlier z (at least 100), long the high-z initiations and
the low-z repeats, short the low-z initiations and the high-z repeats, one position per claim from the close of its entry day to
the close of day +2 of its release (expected positive).
"""


def prepare(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zf"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["isfy"] = c.target_is_fy.map({True: 1.0, False: 0.0})
    key = ["cik", "family", "target_fy", "target_fq", "isfy"]
    known = c[key].notna().all(axis=1) & c.period_end.notna()
    first = c[known].groupby(key).t0_date.transform("min")
    c["init"] = np.nan
    c.loc[known, "init"] = (c.loc[known, "t0_date"] == first).astype(float)
    days = (c.period_end - c.t0_date).dt.days
    c["far"] = np.nan
    c.loc[known, "far"] = (days[known] > 180).astype(float)
    c["z_init"] = c["zf"] * c["init"]
    c["z_far"] = c["zf"] * c["far"]
    return c


def interaction_legs(lab, c, flag):
    hl = lab.pit_legs(c, "zf", min_history=100)
    hi, lo, on, off = hl == "long", hl == "short", c[flag] == 1, c[flag] == 0
    leg = pd.Series([None] * len(c), index=c.index, dtype=object)
    leg[(hi & on) | (lo & off)] = "long"
    leg[(lo & on) | (hi & off)] = "short"
    return leg


def run(lab):
    c = prepare(lab)
    ctl = ["zf", "init"]
    early = lab.early(c)
    leg = interaction_legs(lab, c, "init")
    return {
        "primary": lab.slope(c, "car", "z_init", realized="day2", controls=ctl),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "z_init", realized="day2", controls=ctl),
            "late_half": lab.slope(c[~early], "car", "z_init", realized="day2", controls=ctl),
            "within_month": lab.slope(c, "car", "z_init", realized="day2", controls=ctl, fe="M"),
            "size_control": lab.slope(c, "car", "z_init", realized="day2", controls=ctl + ["log_revenue_q"]),
            "market_adjusted": lab.slope(c, "car_mkt", "z_init", realized="day2", controls=ctl),
            "net_of_horizon": lab.slope(c, "car", "z_init", realized="day2", controls=ctl + ["far", "z_far"]),
            "interaction_long_short_to_release": lab.long_short(c, leg),
        },
    }
