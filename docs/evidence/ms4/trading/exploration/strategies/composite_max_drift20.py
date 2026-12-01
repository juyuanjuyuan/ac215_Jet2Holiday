"""Company-day maximum of the within-family z-scores of p (the day's safest claim), against the 20-session abnormal return."""
NAME = "composite_max_drift20"
FAMILY = "composite_no_fit"
KIND = "slope"
SEEN = ""
PARENT = "composite_fammean_drift20"
DESCRIPTION = """
Unit: one company-day of issue (a company and a t0 date, `lab.events()`), entered at the close of its `entry_day` (the latest entry
day among the day's claims). Each claim's p (M4-15's kept model) is turned into a z-score against the earlier claims of its own
family (every claim of that family with a strictly earlier t0 date, at least 50 of them: the reference z-score). Nothing is fitted.
Claims without a z-score (a family history under 50) are left out, and a company-day with none has no signal (47 of the 4,268
company-days of the search rows).
Signal: the maximum of the z-scores of the day's claims (`z_max`).
Outcome: the three-factor abnormal return of the 20 sessions after the entry close (sessions +1 to +20, `lab.cars` named
`drift`, realised on session +20). The outcome leaves the release out: a release falls inside such a window for about 2% of the
claims.
Primary: the slope of `drift` on `z_max`, per standard deviation, errors clustered by company, no control. Secondaries: the same
slope on the earlier and the later half (`lab.early`); with the size control `log_revenue_q`; with the size control and the number
of claims the maximum is taken over (`n_z`); with the plain mean of the day's z-scores (`z_mean`) as a control, which asks whether
the maximum says anything the mean does not; on the market-adjusted return of the same window; on the company-days with one family
and on those with two or more; and a long-short portfolio, long the company-days whose `z_max` is above the 2/3 quantile of the
`z_max` of the company-days of the 365 days before, short those at or below the 1/3 quantile (at least 100 earlier company-days),
each held from the entry close for 20 sessions. With that holding period about half of the sessions are left out as thin (a leg
under 10 positions; roughly 475 of 980 by a count on T0 columns before the run, the exact number is `days_dropped_thin` of the
record): the alpha is the alpha of the sessions counted.
Caveats. (1) Row presence (rule 8), essential here: the maximum over more claims is mechanically more extreme (the correlation of
`z_max` with `n_z` is +0.20 in the search rows), and a claim is a row only if it was later resolved, so the signal carries the
number of later-resolved claims of the day. The secondary with `n_z` as a control shows how much of the slope that is; `n_z` and
the split into one family and two or more (`n_families`) are used nowhere else. On a day with one claim the maximum is that
claim's z-score. (2) The z-score compares with all earlier years, and the level of p moves with the model's fold of the issue
year (the mean z by issue year in the search rows is +0.08, +0.21, -0.53, -0.07), so a part of the signal's variance lies between
years and not between companies; the halves and the long-short (a difference between two legs on the same sessions) show how much
rests on that.
(3) The five composites of this family are close to one signal (correlation of `z_max` with the mean: 0.86).
"""

# Why it could work: the mirror of the minimum. If even the safest claim of a day is a weak one, the whole day is weak, and
# the market may take weeks to see it (expected sign: positive). The prior is weaker than for the minimum: most days carry one
# safe claim, so a high maximum says little, and a beat is rewarded less than a miss is punished. It is run because the
# assignment lists it and because a null here next to an effect of the minimum would itself say where the information sits.


def company_days(lab):
    """One row per company and t0 date with the composites of its claims' z-scores; T0 columns only."""
    c = lab.claims[["claim_id", "cik", "family", "t0_date", "p"]].copy()
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    c["rk"] = lab.pit_standardize(c, "p", by="family", kind="rank", min_history=50)
    c = c[c.z.notna()].assign(low=lambda d: (d.rk < 0.5).astype(float))
    day = ["cik", "t0_date"]
    comp = c.groupby(day).agg(z_mean=("z", "mean"), z_min=("z", "min"), z_max=("z", "max"), share_low=("low", "mean"),
                              n_z=("z", "size"))
    comp["z_fam"] = c.groupby(day + ["family"]).z.mean().groupby(level=day).mean()
    e = lab.events().merge(comp.reset_index(), on=day, how="left")
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    return e


def run(lab):
    e = company_days(lab)
    e["drift"] = lab.cars(e, "a", "b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["leg"] = lab.pit_legs(e, "z_max", min_history=100, lookback_days=365)
    early, one = lab.early(e), e.n_families == 1
    primary = lab.slope(e, "drift", "z_max", realized="b")
    secondary = {
        "early_half": lab.slope(e[early], "drift", "z_max", realized="b"),
        "late_half": lab.slope(e[~early], "drift", "z_max", realized="b"),
        "size_control": lab.slope(e, "drift", "z_max", realized="b", controls=["log_revenue_q"]),
        "size_and_count_control": lab.slope(e, "drift", "z_max", realized="b", controls=["log_revenue_q", "n_z"]),
        "beyond_the_mean": lab.slope(e, "drift", "z_max", realized="b", controls=["z_mean"]),
        "market_adjusted": lab.slope(e, "drift_mkt", "z_max", realized="b"),
        "one_family": lab.slope(e[one], "drift", "z_max", realized="b"),
        "two_or_more_families": lab.slope(e[~one], "drift", "z_max", realized="b"),
        "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
    }
    return {"primary": primary, "secondary": secondary}
