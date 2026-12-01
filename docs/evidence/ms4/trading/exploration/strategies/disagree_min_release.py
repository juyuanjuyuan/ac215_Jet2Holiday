"""The weakest link of a company-day (the lowest within-family z-score among its claims) and the return at its first release."""
import numpy as np
import pandas as pd

NAME = "disagree_min_release"
FAMILY = "disagreement_within_t0"
KIND = "slope"
SEEN = "V6a/V6b of the trading test (Test 1 and Test 2 on the six families' probabilities): probability columns only, outcome at the release"
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Each claim's p is turned into a z-score against the earlier claims of its own
family (strictly earlier t0, at least 50 of them). Signal: the lowest of these z-scores among the claims of the company-day (the
weakest link); it is used only on company-days with at least two claims that have a z-score. THAT RESTRICTION IS A ROW-PRESENCE
CONDITION (rule 8): a claim is a row only if it was later resolved; the minimum also falls mechanically with the number of
claims. Outcome: car_first, the three-day abnormal return at the earliest release among the day's claims, realised on
first_day2. Primary: the slope of car_first on the minimum z-score, errors clustered by company. Expected sign: positive (a
weak link drags the release return). The signal is probability columns only and the outcome is the release: it relates to the
seen results V6a/V6b (SEEN).
The minimum is close to the mean z-score of the day (correlation about 0.9 on the search rows' T0 columns): the secondary with
the mean as a control says whether the weak link adds anything of its own.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the controls mean z-score of the
day and number of z-scored claims (a count, rule 8, used only as a control); the alpha of long the top third / short the bottom
third of the minimum (breakpoints from earlier company-days, at least 100), one position per company-day held from the event
entry close to the close of day +2 of its first release. And the family's other disagreement signals against the same outcome
car_first, one slope each: the sample SD (ddof 1) of the day's z-scores (at least two; expected negative); the log of the
product of the raw p of all claims of the day (at least two claims; it carries the count, rule 8; expected positive); the mean
revenue z minus the mean non-GAAP z (days with both; expected negative); the lowest family mean of z on days with at least two
families (expected positive). There is no market-adjusted car_first in the lab, so that secondary is absent.
"""

# Why it could work: at the release every promise of the day that falls due is checked at once, and a miss is punished more
# than a beat is rewarded. The market prices the day's guidance by its headline and its average credibility; the claim least
# likely to be kept is the one most likely to produce the bad surprise, so a low minimum should be followed by a lower
# abnormal return at the first release.

KEYS = ["cik", "t0_date"]


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    c["log_p"] = np.log(c["p"])
    day = c.groupby(KEYS).agg(n_z=("z", "count"), z_low=("z", "min"), z_mean=("z", "mean"), z_sd=("z", "std"),
                              n_p=("log_p", "count"), log_sum=("log_p", "sum")).reset_index()
    day["z_min"] = day["z_low"].where(day["n_z"] >= 2)
    day["log_prod"] = day["log_sum"].where(day["n_p"] >= 2)
    fz = c.groupby(KEYS + ["family"])["z"].mean().unstack("family").reindex(columns=list(lab.FAMILIES))
    fam = pd.DataFrame({"conflict": fz["revenue"] - fz["nongaap"],
                        "fam_min": fz.min(axis=1).where(fz.notna().sum(axis=1) >= 2)}).reset_index()
    ev = lab.events().merge(day, on=KEYS, how="left").merge(fam, on=KEYS, how="left")
    ev["leg"] = lab.pit_legs(ev, "z_min", min_history=100)
    early = lab.early(ev)
    out, done = "car_first", "first_day2"
    return {
        "primary": lab.slope(ev, out, "z_min", realized=done),
        "secondary": {
            "early_half": lab.slope(ev[early], out, "z_min", realized=done),
            "late_half": lab.slope(ev[~early], out, "z_min", realized=done),
            "size_control": lab.slope(ev, out, "z_min", realized=done, controls=["log_revenue_q"]),
            "beyond_mean_and_count": lab.slope(ev, out, "z_min", realized=done, controls=["z_mean", "n_z"]),
            "long_short_to_first_release": lab.long_short(ev, "leg", entry="entry_day", last="first_day2"),
            "sd_release": lab.slope(ev, out, "z_sd", realized=done),
            "log_product_release": lab.slope(ev, out, "log_prod", realized=done),
            "conflict_release": lab.slope(ev, out, "conflict", realized=done),
            "two_families_min_release": lab.slope(ev, out, "fam_min", realized=done),
        },
    }
