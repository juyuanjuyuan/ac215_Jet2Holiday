"""Company-day mean over families of the within-family z-score of p, against the 20-session abnormal return after the entry close."""
NAME = "composite_fammean_drift20"
FAMILY = "composite_no_fit"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (a company and a t0 date, `lab.events()`), entered at the close of its `entry_day` (the latest entry
day among the day's claims). Signal, nothing fitted: each claim's p (M4-15's kept model) as a z-score against the earlier claims of
its own family (every claim of that family with a strictly earlier t0 date, at least 50 of them: the reference z-score); per
company-day the z-scores are averaged within each family and then across the families the day has, so that each family counts once
(`z_fam`). Claims without a z-score (a family history under 50) are left out, and a company-day with none has no signal (47 of the
4,268 company-days of the search rows). Outcome: the three-factor abnormal return of the 20 sessions after the entry close (sessions
+1 to +20, `lab.cars` named `drift`, realised on session +20). The outcome leaves the release out: a release falls inside such a
window for about 2% of the claims. Primary: the slope of `drift` on `z_fam`, per standard deviation, errors clustered by company, no
control. Secondaries: the same slope on the plain mean of z over the day's claims (`z_mean`, correlation 0.99 with `z_fam`); on the
earlier and the later half (`lab.early`); with the size control `log_revenue_q`; on the market-adjusted return of the same window;
on the company-days with one family and on those with two or more; and a long-short portfolio, long the company-days whose `z_fam`
is above the 2/3 quantile of the `z_fam` of the company-days of the 365 days before, short those at or below the 1/3 quantile (at
least 100 earlier company-days), each held from the entry close for 20 sessions. With that holding period about half of the
sessions are left out as thin (a leg under 10 positions; roughly 490 of 980 by a count on T0 columns before the run, the exact
number is `days_dropped_thin` of the record): the alpha is the alpha of the sessions counted.
Two caveats. (1) Row presence (rule 8): which families a day has, and the split into one family and two or more (`n_families`),
are facts about rows, and a claim is a row only if it was later resolved; the split is a comparison in the secondaries, no signal
is a count. (2) The z-score compares with all earlier years, and the level of p moves with the model's fold of the issue year (the
mean z by issue year in the search rows is +0.08, +0.21, -0.53, -0.07), so a part of the signal's variance lies between years and
not between companies. The halves and the long-short (a difference between two legs on the same sessions) show how much rests on
that.
"""

# Why it could work: on a guidance day the market prices the guided numbers at once. How far that guidance can be trusted is a
# slower judgement, which analysts make over the following weeks as they revise. If p holds a part of that judgement, company-days
# with low p drift down and those with high p drift up after the entry close (expected sign: positive). One p is a noisy reading
# of how careful this management is being today; the claims of one day share that, so their mean should be a sharper reading than
# any one of them. Each family counts once because the claims of one family on one day are near copies of each other.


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
    e["leg"] = lab.pit_legs(e, "z_fam", min_history=100, lookback_days=365)
    early, one = lab.early(e), e.n_families == 1
    primary = lab.slope(e, "drift", "z_fam", realized="b")
    secondary = {
        "claim_mean": lab.slope(e, "drift", "z_mean", realized="b"),
        "early_half": lab.slope(e[early], "drift", "z_fam", realized="b"),
        "late_half": lab.slope(e[~early], "drift", "z_fam", realized="b"),
        "size_control": lab.slope(e, "drift", "z_fam", realized="b", controls=["log_revenue_q"]),
        "market_adjusted": lab.slope(e, "drift_mkt", "z_fam", realized="b"),
        "one_family": lab.slope(e[one], "drift", "z_fam", realized="b"),
        "two_or_more_families": lab.slope(e[~one], "drift", "z_fam", realized="b"),
        "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
    }
    return {"primary": primary, "secondary": secondary}
