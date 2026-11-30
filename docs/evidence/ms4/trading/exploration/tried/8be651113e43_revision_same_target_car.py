"""Revision of p against the company's previous guidance on the same target; the abnormal return at the resolving release."""
import pandas as pd

NAME = "revision_same_target_car"
FAMILY = "revision"
KIND = "slope"
SEEN = ""
PARENT = "revision_same_target_drift20"
DESCRIPTION = """
Unit: one claim. Signal dp: the claim's probability p minus the mean p of the same company's claims of the same family and the
same target period (target_fy, target_fq, target_is_fy) on the most recent strictly earlier t0_date that has such a claim. A
claim without a target period, or without such an earlier claim, has no signal and is left out by the slope (about 36% of the
search claims have one). The existence of the earlier claim is the presence of a row (rule 8: a claim is a row only if it was
later resolved); it decides which rows have a signal and is never a value of the signal. About one revision in seven compares
probabilities of two issue years (two folds of the model). Nothing is fitted. SEEN is empty because the signal uses the
company's earlier rows; the outcome holds the release.
Outcome: the three-factor abnormal return of day 0 to day +2 of the release that resolves the claim (car, realised on day2).
Primary: the slope of car on dp, per standard deviation, errors clustered by company. Claims of one release share car, and a
claim and the earlier claim it is compared with are usually resolved by the same release.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the control p (the revision
next to the level, which is the seen result); on the market-adjusted return car_mkt; and a long-short alpha: long the claims
whose dp is above the 2/3 quantile of the dp of earlier claims, short those at or below the 1/3 quantile (at least 100 earlier
revisions), each held from the close of event_entry_day to the close of day +2 of its release.
"""

# Why it could work: the release return shows whether the market had priced how achievable the target became. If p rose since
# the company's last guidance on this target (a narrower gap to the trailing actuals, less horizon left, a better record) and
# investors still hold the expectation they formed at the earlier guidance, the release is a positive surprise for them; if the
# revision was in the price, the slope is zero.


def revision(c):
    """dp per claim, from T0 columns only: p minus the mean p of the previous company-day with the same target."""
    c["tkey"] = (c.cik.astype(str) + "|" + c.family.astype(str) + "|" + c.target_fy.astype(str) + "|"
                 + c.target_fq.astype(str) + "|" + c.target_is_fy.astype(str))
    day = c[c.target_fy.notna()].groupby(["tkey", "t0_date"]).p.mean()      # sorted by target key, then by t0_date
    prev = day.groupby(level="tkey").shift(1)
    c["dp"] = c.p - prev.reindex(pd.MultiIndex.from_arrays([c.tkey, c.t0_date])).values
    return c


def run(lab):
    c = revision(lab.claims)
    c["leg"] = lab.pit_legs(c, "dp", min_history=100)
    early = lab.early(c)
    return {
        "primary": lab.slope(c, "car", "dp", realized="day2"),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "dp", realized="day2"),
            "late_half": lab.slope(c[~early], "car", "dp", realized="day2"),
            "size_control": lab.slope(c, "car", "dp", realized="day2", controls=["log_revenue_q"]),
            "level_control": lab.slope(c, "car", "dp", realized="day2", controls=["p"]),
            "market_adjusted": lab.slope(c, "car_mkt", "dp", realized="day2"),
            "long_short_to_release": lab.long_short(c, "leg", entry="event_entry_day"),
        },
    }
