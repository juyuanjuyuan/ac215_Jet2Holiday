"""Does the probability matter more for the 20 sessions after the filing when the claim is the company's first for its period?"""
import numpy as np
import pandas as pd

# Why it could work. A first guide for a period is new information of a kind the market has to weigh from scratch: is the number
# one this company usually meets? A repeat brings little that the reaction to the earlier guide and the reports in between have not
# shown. If investors react to the guided number on the day and take some weeks to weigh its credibility (analysts revise after
# talking to the company, the slow ones follow the analysts), a high-p initiation drifts up against a low-p one in the sessions
# after the filing, and more than a repeat does. Written before the first run: the interaction is POSITIVE.

NAME = "init_zxinit_drift"
FAMILY = "initiation_and_horizon"
KIND = "slope"
SEEN = ""
PARENT = "init_zxinit_car"
DESCRIPTION = """
Unit: one claim. Fold-aware z: the claim's probability p as a z-score against the earlier claims (strictly earlier t0) of its own
family and issue year (lab.pit_standardize, by family and fold, at least 30 of them; the first 30 claims of a family in a year have
no z, which leaves out much of January). Initiation flag, a T0 fact: 1 when no claim of the same company, family, target_fy,
target_fq and target_is_fy has a strictly earlier t0 date, 0 when one has; claims of the same day for the same target are all
initiations; claims without a target period (18% of the rows, all non-numeric) have no flag and are left out. Signal: z times the
flag. Outcome: the abnormal return of sessions 1 to 20 after the close of the claim's entry day, with the three-factor betas and
no intercept (model ff3b), realised on the window's last day; the resolving release falls inside the window for about 2% of the
claims. All claims of one company-day have the same outcome (errors are clustered by company). Primary: the slope of that return
on z times the flag, with both main effects (z, the flag) as controls, clustered by company: the difference between the drift's
slope on z among initiations and among repeats, per standard deviation of the product. Expected sign, written before the first
run: positive. SEEN is empty: the outcome leaves the release out and the signal uses the company's earlier rows.
Rule 8: the flag is built from the presence of earlier rows, and it is essential here (initiation is the subject). A claim is a
row only if it was later resolved, so an earlier guide for the same target that was withdrawn or never resolved is not a row and
its repeat counts as an initiation; claims issued before 2019 are not in the lab, so some repeats of early 2019 count as
initiations too (the later half is free of that).
Season: initiations of annual guidance cluster in the first quarter, so their 20-session windows bunch in February and March
(those of 2020 among them) and the flag is partly a season flag. The within-month slope (fe="M") compares only claims whose window
ended in the same calendar month, so a shock common to those months cannot produce it; a slope that is there without it and gone
with it is the season, not the initiation.
Secondary: the same slope on the earlier and the later half (lab.early), within the month the window ended, with log_revenue_q
added, on the market-adjusted return of the same window, with the stock's market-adjusted return of sessions -250 to -30 before
the entry day added as a control, and with the long-horizon flag (period_end more than 180 days after the t0 date) and z times
that flag added (initiation against horizon); and one long-short alpha that is the interaction as a portfolio: with breakpoints
of z at the 1/3 and 2/3 quantiles of the earlier z (at least 100), long the high-z initiations and the low-z repeats, short the
low-z initiations and the high-z repeats, one position per claim from the close of its entry day for 20 sessions (expected
positive; with a 20-session hold about half of the sessions are left out as thin, and the alpha is that of the sessions counted).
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
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    c["pa"], c["pb"] = lab.shift(c.entry_day, -250), lab.shift(c.entry_day, -30)
    c["past"] = lab.cars(c, "pa", "pb", model="market")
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
        "primary": lab.slope(c, "drift", "z_init", realized="b", controls=ctl),
        "secondary": {
            "early_half": lab.slope(c[early], "drift", "z_init", realized="b", controls=ctl),
            "late_half": lab.slope(c[~early], "drift", "z_init", realized="b", controls=ctl),
            "within_month": lab.slope(c, "drift", "z_init", realized="b", controls=ctl, fe="M"),
            "size_control": lab.slope(c, "drift", "z_init", realized="b", controls=ctl + ["log_revenue_q"]),
            "market_adjusted": lab.slope(c, "drift_mkt", "z_init", realized="b", controls=ctl),
            "past_year_control": lab.slope(c, "drift", "z_init", realized="b", controls=ctl + ["past"]),
            "net_of_horizon": lab.slope(c, "drift", "z_init", realized="b", controls=ctl + ["far", "z_far"]),
            "interaction_long_short_20": lab.long_short(c, leg, last="b"),
        },
    }
