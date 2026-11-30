"""Company-days whose guidance the model expects to be missed (the low quintile of p), and the 20 sessions after the entry."""
import numpy as np
import pandas as pd

NAME = "tails_low_quintile_drift20"
FAMILY = "tails"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events). Step 1, per claim: the point-in-time rank of its probability p among the earlier
claims (strictly earlier t0) of the same family issued in the same calendar year, at least 50 of them (lab.pit_standardize, kind
"rank", by family x issue year). The issue year is the model's fold: p is recalibrated every year, and a rank against all earlier
years is moved by that recalibration (seen on T0 columns only: against the whole history 29 to 61% of a family's 2021 claims are
in its "lowest fifth"). The first 50 claims of a family in a year get no rank, so gross margin and directional claims are almost
all left out. Step 2, per company-day: the mean of the ranks of its claims (claims without a rank left out). Step 3: the rank of
that mean among all earlier company-days (at least 100). Signal `low`: 1 when that rank is at or below 0.2 (the lowest quintile:
the days whose guidance the model expects to be missed), 0 otherwise, missing without a rank. The quintile was fixed before any
run: a decile leaves about 90 company-days a year, too few for a portfolio of 10 positions a leg.
Outcome: the three-factor abnormal return over sessions +1 to +20 after the company-day's entry close (entry = the latest entry
day of its claims), realised on session +20. The resolving release of a claim falls inside these 20 sessions for about 2% of the
claims; otherwise the outcome leaves the release out, hence SEEN = "".
Primary: the slope of that return on `low`, not standardised (the mean difference between low-quintile days and all other ranked
days), with the size control log_revenue_q (on T0 columns the low quintile holds much smaller companies), clustered by company.
Secondary: without the size control; on the earlier and the later half (lab.early); with the market-adjusted return; with the
high-quintile indicator as a second control (low against the middle three fifths); the slope on the company-day rank itself
(standardised: the whole range); the alpha of a portfolio short the low-quintile days and long all other ranked days, each held
for the 20 sessions (a session counts only with 10 positions a leg: most sessions between earnings seasons are left out, and the
alpha is the alpha of the sessions counted).
Rule 8: a claim is a row only if it was later resolved; the mean of step 2 is over the rows of the day (a day with fewer claims
has a more extreme mean), and a company-day exists only if one of its claims was later resolved.
Hypothesis: the information of p is in the expected misses, not across the whole range. Most guidance is met (p is near 0.75),
so p separates little among ordinary claims; a low p marks guidance that is ambitious against the company's own record. Analysts
and investors anchor on the guided numbers at the release and take the weeks after it to discount them, and bad news is priced
more slowly than good news (short-sale limits, managers who delay it): low-quintile days should drift down after the entry.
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
    e["low"] = np.where(e.rr.notna(), (e.rr <= 0.2).astype(float), np.nan)
    e["high"] = np.where(e.rr.notna(), (e.rr > 0.8).astype(float), np.nan)
    # who is slow: analysts anchored on the guided numbers; the 20 sessions after the entry close leave the release out
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["leg"] = np.where(e.low == 1, "short", np.where(e.low == 0, "long", None))
    size = ["log_revenue_q"]
    first, second = e[lab.early(e)], e[~lab.early(e)]
    return {
        "primary": lab.slope(e, "drift", "low", realized="b", controls=size, standardize=False),
        "secondary": {
            "no_size_control": lab.slope(e, "drift", "low", realized="b", standardize=False),
            "early_half": lab.slope(first, "drift", "low", realized="b", controls=size, standardize=False),
            "late_half": lab.slope(second, "drift", "low", realized="b", controls=size, standardize=False),
            "market_adjusted": lab.slope(e, "drift_mkt", "low", realized="b", controls=size, standardize=False),
            "low_against_middle": lab.slope(e, "drift", "low", realized="b", controls=["high", "log_revenue_q"],
                                            standardize=False),
            "whole_range": lab.slope(e, "drift", "rr", realized="b", controls=size),
            "alpha_low_against_rest_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
