"""Does the probability matter more at the release for a claim whose target period ends more than 180 days after the filing?"""
import numpy as np
import pandas as pd

# Why it could work. With more than half a year to the end of the period the market has no reported quarter of that period to go
# on: what it believes about the outcome is the guide itself. Shortly before the period ends most of it is known from the quarters
# already reported and little of p can be unpriced. If the credibility of a far guide is underweighted and stays so, the resolving
# release surprises in p's direction more for a far claim than for a near one. Against it: the quarterly reports between the
# filing and the resolving release of a far claim tell most of the story early, which would make the interaction zero, not
# negative. Written before the first run: the interaction is POSITIVE.

NAME = "init_zxfar_car"
FAMILY = "initiation_and_horizon"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Fold-aware z: the claim's probability p as a z-score against the earlier claims (strictly earlier t0) of its own
family and issue year (lab.pit_standardize, by family and fold, at least 30 of them; the first 30 claims of a family in a year have
no z, which leaves out much of January). Long-horizon flag, a T0 fact of the claim: 1 when period_end is more than 180 days
after the t0 date, else 0; claims without a target period (18% of the rows, all non-numeric) have no flag and are left out. The
threshold is fixed by argument: annual guidance given with the fourth-quarter or the first-quarter report has about 330 or 240
days to run, annual guidance from mid-year on and next-quarter guidance 150 days or fewer, so "more than 180 days" means that at
least two quarterly reports of the period are still to come. Signal: z times the flag. Primary: the slope of the three-day abnormal
return at the claim's resolving release (car, realised on day2) on z times the flag, with both main effects (z, the flag) as
controls, clustered by company: the difference between the slope of car on z among far and among near claims, per standard
deviation of the product. Expected sign, written before the first run: positive. SEEN is empty because the signal uses a feature
of the claim (its horizon), not probability columns alone.
Season: far claims are mostly annual guidance issued in the first quarter, resolved a year later in the same months, so the flag
is partly a season flag. The within-month slope (fe="M") compares only claims whose release fell in the same calendar month, so a
shock common to a month of releases (the spring of 2020) cannot produce it; a slope that is there without it and gone with it is
the season, not the horizon.
Secondary: the same slope on the earlier and the later half (lab.early), within the month of the release, with log_revenue_q
added, on the market-adjusted release return (car_mkt), and with the initiation flag (1 when no claim of the same company, family,
target_fy, target_fq and target_is_fy has a strictly earlier t0 date; built from the presence of earlier rows, rule 8, used here
only as a control) and z times that flag added as controls (horizon against initiation); and one long-short alpha that is the
interaction as a portfolio: with breakpoints of z at the 1/3 and 2/3 quantiles of the earlier z (at least 100), long the high-z far
claims and the low-z near claims, short the low-z far claims and the high-z near claims, one position per claim from the close of
its entry day to the close of day +2 of its release (expected positive).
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
    ctl = ["zf", "far"]
    early = lab.early(c)
    leg = interaction_legs(lab, c, "far")
    return {
        "primary": lab.slope(c, "car", "z_far", realized="day2", controls=ctl),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "z_far", realized="day2", controls=ctl),
            "late_half": lab.slope(c[~early], "car", "z_far", realized="day2", controls=ctl),
            "within_month": lab.slope(c, "car", "z_far", realized="day2", controls=ctl, fe="M"),
            "size_control": lab.slope(c, "car", "z_far", realized="day2", controls=ctl + ["log_revenue_q"]),
            "market_adjusted": lab.slope(c, "car_mkt", "z_far", realized="day2", controls=ctl),
            "net_of_initiation": lab.slope(c, "car", "z_far", realized="day2", controls=ctl + ["init", "z_init"]),
            "interaction_long_short_to_release": lab.long_short(c, leg),
        },
    }
