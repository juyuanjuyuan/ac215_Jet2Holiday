"""A claim's within-family z of p against the mean z of the company's previous company-day; the return at its release."""
import pandas as pd

NAME = "revision_claim_vs_prev_day_car"
FAMILY = "revision"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. z: the claim's probability p as a z-score against the claims of its family with a strictly earlier t0 (at
least 50). Signal dz: z minus the mean z of all claims of the same company on its previous company-day, the most recent
strictly earlier t0_date on which the company has a claim with a z. The first company-day of a company and the first claims of
a family have no signal and are left out by the slope (about 92% of the search claims have one). Which day is the previous one
depends on the company's rows (rule 8: a claim is a row only if it was later resolved); that decides the comparison day and is
never a value of the signal. Nothing is fitted. SEEN is empty because the signal uses the company's earlier rows; the outcome
holds the release.
Outcome: the three-factor abnormal return of day 0 to day +2 of the release that resolves the claim (car, realised on day2).
Primary: the slope of car on dz, per standard deviation, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the control z (the revision
next to the level, which is the seen result); on the market-adjusted return car_mkt; the slope of the three-factor abnormal
return of the 20 sessions after the close of event_entry_day on dz (all claims of a company-day share that return, so it is
the company-day revision weighted by the number of claims); and a long-short alpha: long the claims whose dz is above the 2/3
quantile of the dz of earlier claims, short those at or below the 1/3 quantile (at least 100), each held from the close of
event_entry_day to the close of day +2 of its release.
"""

# Why it could work: investors know a company's guidance by its habit (this management guides low, that one stretches). A claim
# whose probability stands above the level of what the company issued last time is, against that habit, easier to meet; if
# investors keep the old habit in mind, the release surprises them upwards. Within-family z-scores make the claims of two days
# comparable when the days hold different families. If the market reads each guidance afresh, the slope is zero.


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    day = c.groupby(["cik", "t0_date"]).z.mean().dropna()      # sorted by company, then by t0_date
    prev = day.groupby(level="cik").shift(1)
    c["dz"] = c.z - prev.reindex(pd.MultiIndex.from_arrays([c.cik, c.t0_date])).values
    c["a"], c["b"] = lab.shift(c.event_entry_day, 1), lab.shift(c.event_entry_day, 20)
    c["drift20"] = lab.cars(c, "a", "b", name="drift20")
    c["leg"] = lab.pit_legs(c, "dz", min_history=100)
    early = lab.early(c)
    return {
        "primary": lab.slope(c, "car", "dz", realized="day2"),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "dz", realized="day2"),
            "late_half": lab.slope(c[~early], "car", "dz", realized="day2"),
            "size_control": lab.slope(c, "car", "dz", realized="day2", controls=["log_revenue_q"]),
            "level_control": lab.slope(c, "car", "dz", realized="day2", controls=["z"]),
            "market_adjusted": lab.slope(c, "car_mkt", "dz", realized="day2"),
            "drift20": lab.slope(c, "drift20", "dz", realized="b"),
            "long_short_to_release": lab.long_short(c, "leg", entry="event_entry_day"),
        },
    }
