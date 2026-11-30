"""Company-day revision: the mean within-family z of p minus that of the company's previous company-day; the first release."""
import pandas as pd

NAME = "revision_day_mean_car"
FAMILY = "revision"
KIND = "slope"
SEEN = ""
PARENT = "revision_day_mean_drift20"
DESCRIPTION = """
Unit: one company-day of issue (a row of lab.events()). z: each claim's probability p as a z-score against the claims of its
family with a strictly earlier t0 (at least 50). z_day: the mean z of the company's claims of the day. Signal dz: z_day minus
the z_day of the company's previous company-day, the most recent strictly earlier t0_date on which the company has a claim
with a z. The first company-day of a company has no signal and is left out by the slope (about 92% of the search company-days
have one). Which day is the previous one, and which claims enter a day's mean, depend on the company's rows (rule 8: a claim
is a row only if it was later resolved); the number of rows is never a value of the signal. Nothing is fitted. SEEN is empty
because the signal uses the company's earlier rows; the outcome holds the release.
Outcome: car_first, the three-factor abnormal return of day 0 to day +2 of the earliest release among the day's claims
(realised on first_day2): the next news the company gives on what it guided. Primary: the slope of car_first on dz, per
standard deviation, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the control z_day (the revision
next to the level, which is the seen result); the slope of car_mean (the mean over the distinct releases of the day's claims,
realised on last_day2, only where every claim is released) on dz; and a long-short alpha: long the company-days whose dz is
above the 2/3 quantile of the dz of earlier company-days, short those at or below the 1/3 quantile (at least 100), one position
per company-day held from the close of its entry day to the close of day +2 of its first release.
"""

# Why it could work: if the probabilities of what a company guides rose against its last guidance day and investors priced
# only the headline, the next release, where the first of these claims is settled, brings the rest of the news: a positive
# return after an upward revision. If the revision was in the price, or only reflects a change in the mix of what was guided,
# the slope is zero.


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    day = c.groupby(["cik", "t0_date"]).z.mean().dropna()      # sorted by company, then by t0_date
    prev = day.groupby(level="cik").shift(1)
    e = lab.events()
    eidx = pd.MultiIndex.from_arrays([e.cik, e.t0_date])
    e["z_day"] = day.reindex(eidx).values
    e["dz"] = e.z_day - prev.reindex(eidx).values
    e["leg"] = lab.pit_legs(e, "dz", min_history=100)
    early = lab.early(e)
    return {
        "primary": lab.slope(e, "car_first", "dz", realized="first_day2"),
        "secondary": {
            "early_half": lab.slope(e[early], "car_first", "dz", realized="first_day2"),
            "late_half": lab.slope(e[~early], "car_first", "dz", realized="first_day2"),
            "size_control": lab.slope(e, "car_first", "dz", realized="first_day2", controls=["log_revenue_q"]),
            "level_control": lab.slope(e, "car_first", "dz", realized="first_day2", controls=["z_day"]),
            "all_releases": lab.slope(e, "car_mean", "dz", realized="last_day2"),
            "long_short_to_first_release": lab.long_short(e, "leg", entry="entry_day", last="first_day2"),
        },
    }
