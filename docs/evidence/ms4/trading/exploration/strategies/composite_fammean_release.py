"""Is the mean of a company-day's z-scores of p sharper than one of them at the first release? (relates to a seen result)"""
import numpy as np

NAME = "composite_fammean_release"
FAMILY = "composite_no_fit"
KIND = "slope"
SEEN = ("V5/V6 of the trading test: V6b (Test 1 and Test 2 within family, seen on all development rows of 2019 to 2024); the signal is "
        "the same within-family z-score of p, averaged over the claims of a company-day, and the outcome is the release")
PARENT = "composite_fammean_drift20"
DESCRIPTION = """
Unit: one company-day of issue (a company and a t0 date, `lab.events()`). Signal, nothing fitted: each claim's p (M4-15's kept
model) as a z-score against the earlier claims of its own family (every claim of that family with a strictly earlier t0 date, at
least 50 of them: the reference z-score); per company-day the z-scores are averaged within each family and then across the
families the day has (`z_fam`). Claims without a z-score are left out, and a company-day with none has no signal (47 of the 4,268
company-days of the search rows). Outcome: `car_first`, the three-day three-factor abnormal return at the earliest release among
the day's claims (realised on `first_day2`). Primary: the slope of `car_first` on `z_fam`, per standard deviation, errors
clustered by company, no control. The signal is built from probability columns only and the outcome is the release, so the
strategy relates to the seen results V5/V6 and is confirmed outside the corrected family.
The question is whether averaging the probabilities of one t0 is sharper than one probability. Secondaries: the same slope on one
claim's z-score per company-day (`z_one`: one claim drawn among the day's claims with a z-score, from random numbers drawn per
company in the order of t0 date and claim id by a generator seeded with the company's CIK; one draw, so the comparison carries
that draw's noise; its correlation with `z_fam` is 0.89, and 0.84 on the days with two or more claims); both slopes on the
company-days with two or more claims that have a z-score (`n_z` of 2 or more, 2,802 company-days), the only days on which a mean
differs from one claim; the same slope on the other four composites of the family (the mean over claims `z_mean`, the minimum
`z_min`, the maximum `z_max`, and `share_low`, the share of the day's claims whose p is below the median of the earlier p of their
family, expected with the opposite sign); the primary on the earlier and the later half (`lab.early`); with the size control
`log_revenue_q`; on the company-days with one family and on those with two or more; and a long-short portfolio, long the
company-days whose `z_fam` is above the 2/3 quantile of the `z_fam` of the company-days of the 365 days before, short those at or
below the 1/3 quantile (at least 100 earlier company-days), each entered at the close of the company-day's `entry_day` (the latest
among its claims) and held to the close of day +2 of its first release.
Caveats. (1) Row presence (rule 8): the splits by `n_z` and by `n_families` are facts about rows, and a claim is a row only if it
was later resolved; so is the first release itself (the earliest among the later-resolved claims). They are comparisons in the
secondaries; no signal is a count, but the minimum and the maximum are mechanically more extreme on days with more claims.
(2) The z-score compares with all earlier years, and the level of p moves with the model's fold of the issue year.
"""

# Why it could work: if a low p says that a promise is of the kind that is usually missed, and the market does not fully price
# that at t0, the miss shows at the release as a negative abnormal return (expected sign: positive). One p is a noisy reading of
# how careful a management is being on that day; the claims of the day share that, so their mean should be the sharper signal:
# a larger slope per standard deviation, and a larger t, on the days with several claims. The seen results say that one p per
# claim shows little at the release; this file asks only whether pooling the day's claims changes that.


def company_days(lab):
    """One row per company and t0 date with the composites of its claims' z-scores and one drawn claim's z; T0 columns only."""
    c = lab.claims[["claim_id", "cik", "family", "t0_date", "p"]].copy()
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    c["rk"] = lab.pit_standardize(c, "p", by="family", kind="rank", min_history=50)
    c = c[c.z.notna()].assign(low=lambda d: (d.rk < 0.5).astype(float))
    c = c.sort_values(["cik", "t0_date", "claim_id"]).reset_index(drop=True)
    # one random number per claim, per company in the order of t0: the same numbers whatever comes later
    c["u"] = np.concatenate([np.random.default_rng(int(k)).random(len(g)) for k, g in c.groupby("cik", sort=True)])
    day = ["cik", "t0_date"]
    comp = c.groupby(day).agg(z_mean=("z", "mean"), z_min=("z", "min"), z_max=("z", "max"), share_low=("low", "mean"),
                              n_z=("z", "size"))
    comp["z_fam"] = c.groupby(day + ["family"]).z.mean().groupby(level=day).mean()
    one = c.loc[c.groupby(day).u.idxmax(), day + ["z"]].rename(columns={"z": "z_one"})
    return lab.events().merge(comp.reset_index().merge(one, on=day, how="left"), on=day, how="left")


def run(lab):
    e = company_days(lab)
    e["leg"] = lab.pit_legs(e, "z_fam", min_history=100, lookback_days=365)
    early, one, multi = lab.early(e), e.n_families == 1, e.n_z >= 2
    first = dict(realized="first_day2")
    primary = lab.slope(e, "car_first", "z_fam", **first)
    secondary = {
        "one_probability": lab.slope(e, "car_first", "z_one", **first),
        "several_claims_mean": lab.slope(e[multi], "car_first", "z_fam", **first),
        "several_claims_one_probability": lab.slope(e[multi], "car_first", "z_one", **first),
        "claim_mean": lab.slope(e, "car_first", "z_mean", **first),
        "minimum": lab.slope(e, "car_first", "z_min", **first),
        "maximum": lab.slope(e, "car_first", "z_max", **first),
        "share_low": lab.slope(e, "car_first", "share_low", **first),
        "early_half": lab.slope(e[early], "car_first", "z_fam", **first),
        "late_half": lab.slope(e[~early], "car_first", "z_fam", **first),
        "size_control": lab.slope(e, "car_first", "z_fam", controls=["log_revenue_q"], **first),
        "one_family": lab.slope(e[one], "car_first", "z_fam", **first),
        "two_or_more_families": lab.slope(e[~one], "car_first", "z_fam", **first),
        "long_short_to_first_release": lab.long_short(e, "leg", entry="entry_day", last="first_day2"),
    }
    return {"primary": primary, "secondary": secondary}
