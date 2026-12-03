"""Company-day share of claims whose p is below their family's earlier median, against the 20-session abnormal return."""
NAME = "composite_sharelow_drift20"
FAMILY = "composite_no_fit"
KIND = "slope"
SEEN = ""
PARENT = "composite_fammean_drift20"
DESCRIPTION = """
Unit: one company-day of issue (a company and a t0 date, `lab.events()`), entered at the close of its `entry_day` (the latest entry
day among the day's claims). Each claim's p (M4-15's kept model) is ranked against the earlier claims of its own family (the share
of the claims of that family with a strictly earlier t0 date that have a p at or below it; at least 50 of them). Nothing is fitted.
Claims without that history are left out, and a company-day with none has no signal (47 of the 4,268 company-days of the search
rows). Signal: the share of the day's claims whose rank is below 0.5, that is, whose p is below the median of the earlier p of their
family (`share_low`; 0 on 37% of the company-days, 1 on 35%, because the claims of one day mostly agree and a third of the days
have one claim).
Outcome: the three-factor abnormal return of the 20 sessions after the entry close (sessions +1 to +20, `lab.cars` named `drift`,
realised on session +20). The outcome leaves the release out: a release falls inside such a window for about 2% of the claims.
Primary: the slope of `drift` on `share_low`, per standard deviation, errors clustered by company, no control. The expected sign is
negative (more weak claims, lower drift). Secondaries: the same slope on the earlier and the later half (`lab.early`); with the
size control `log_revenue_q`; with the plain mean of the day's z-scores (`z_mean`, the reference z-score of each claim averaged
over the day) as a control, which asks whether the vote says anything the mean does not; on the market-adjusted return of the same
window; on the company-days with one family and on those with two or more; and a long-short portfolio by majority, long the
company-days where fewer than half of the claims are below their family's median, short those where more than half are (none on a
tie), each held from the entry close for 20 sessions: a positive alpha goes with a negative slope. With that holding period about
a third of the sessions are left out as thin (a leg under 10 positions; roughly 360 of 1,000 by a count on T0 columns before the
run, the exact number is `days_dropped_thin` of the record): the alpha is the alpha of the sessions counted.
Caveats. (1) Row presence (rule 8): a share over the day's rows weights each later-resolved claim once, and the split into one
family and two or more (`n_families`) is a fact about rows; a claim is a row only if it was later resolved. The split is a
comparison in the secondaries; no signal is a count. (2) The rank compares with all earlier years, and the level of p moves with the
model's fold of the issue year, so a part of the signal's variance lies between years and not between companies; the halves and the
long-short (a difference between two legs on the same sessions) show how much rests on that. (3) The five composites of this family
are close to one signal (correlation of `share_low` with the mean z-score: -0.79).
"""

# Why it could work: the same slow judgement as for the mean (how far a day's guidance can be trusted is priced over weeks, not
# on the day), read as a vote. A z-score mean is moved by one extreme p, and p is least reliable in its tails; the share of claims
# on the weak side of their family's median is a robust count of how broad the weakness is. A day on which every promise is of
# the kind that is usually missed should drift down (expected sign: negative).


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
    e["leg"] = None
    e.loc[e.share_low < 0.5, "leg"] = "long"
    e.loc[e.share_low > 0.5, "leg"] = "short"
    early, one = lab.early(e), e.n_families == 1
    primary = lab.slope(e, "drift", "share_low", realized="b")
    secondary = {
        "early_half": lab.slope(e[early], "drift", "share_low", realized="b"),
        "late_half": lab.slope(e[~early], "drift", "share_low", realized="b"),
        "size_control": lab.slope(e, "drift", "share_low", realized="b", controls=["log_revenue_q"]),
        "beyond_the_mean": lab.slope(e, "drift", "share_low", realized="b", controls=["z_mean"]),
        "market_adjusted": lab.slope(e, "drift_mkt", "share_low", realized="b"),
        "one_family": lab.slope(e[one], "drift", "share_low", realized="b"),
        "two_or_more_families": lab.slope(e[~one], "drift", "share_low", realized="b"),
        "long_short_20_majority": lab.long_short(e, "leg", entry="entry_day", last="b"),
    }
    return {"primary": primary, "secondary": secondary}
