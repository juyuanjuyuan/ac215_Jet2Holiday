"""Long-short on the company-day mean of the within-family z-scores of p over the day's claims, each position held 20 sessions."""
NAME = "composite_claimmean_ls20"
FAMILY = "composite_no_fit"
KIND = "alpha"
SEEN = ""
PARENT = "composite_fammean_drift20"
DESCRIPTION = """
Unit: one company-day of issue (a company and a t0 date, `lab.events()`), one position per company-day. Signal, nothing fitted:
each claim's p (M4-15's kept model) as a z-score against the earlier claims of its own family (every claim of that family with a
strictly earlier t0 date, at least 50 of them: the reference z-score); the equal-weighted mean of the z-scores of the day's claims
(`z_mean`, every claim once, so a family with more claims weighs more). Claims without a z-score are left out, and a company-day
with none has no signal (47 of the 4,268 company-days of the search rows). Legs: long the company-days whose `z_mean` is above the
2/3 quantile of the `z_mean` of the company-days of the 365 days before, short those at or below the 1/3 quantile (at least 100
earlier company-days; the trailing year because the level of p moves with the model's fold of the issue year). Each position is
entered at the close of the company-day's `entry_day` (the latest entry day among the day's claims) and held for 20 sessions (to
the close of session +20). The position leaves the release out: a release falls inside such a window for about 2% of the claims.
Primary: the gross alpha a year of the long-short portfolio on the three factors plus momentum (`lab.long_short`, default factors
and minimum of positions). About half of the sessions are left out as thin (a leg under 10 positions between earnings seasons;
roughly 480 of 980 by a count on T0 columns before the run, the exact number is `days_dropped_thin` of the record): the alpha is
the alpha of the sessions counted, mostly earnings seasons. Secondaries: the same portfolio from the company-days of the earlier
half and from those of the later half (`lab.early`); the same positions on five factors plus momentum; and the other measure,
the slope of the three-factor abnormal return of sessions +1 to +20 (`drift`, realised on session +20) on `z_mean`, without and
with the size control `log_revenue_q` (the first of the two is also a secondary of composite_fammean_drift20: the same number).
The portfolio is not split by the number of families: a leg of the company-days with two or more families holds about 11
positions on average and would be thin almost always.
Caveats. (1) Row presence (rule 8): a mean over the day's rows weights each later-resolved claim once; no signal is a count.
(2) `z_mean` and the mean over families of composite_fammean_drift20 are one signal (correlation 0.99); this file is the same
signal with the other measure as its primary and is not a second finding.
"""

# Why it could work: on a guidance day the market prices the guided numbers at once; how far the guidance can be trusted is a
# slower judgement that analysts make over the following weeks. If p holds a part of it, company-days of low p drift down and
# those of high p drift up after the entry close, and a portfolio long the high and short the low third earns that drift
# (expected sign: positive). The mean over the day's claims should read the day better than one p. A portfolio is the form in
# which the drift could be held, and as a difference of two legs on the same sessions it is not moved by the level of p in a year.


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
    e["leg"] = lab.pit_legs(e, "z_mean", min_history=100, lookback_days=365)
    early = lab.early(e)
    primary = lab.long_short(e, "leg", entry="entry_day", last="b")
    pos, counts = lab.positions(e, "leg", entry="entry_day", last="b")
    secondary = {
        "early_half": lab.long_short(e[early], "leg", entry="entry_day", last="b"),
        "late_half": lab.long_short(e[~early], "leg", entry="entry_day", last="b"),
        "five_factors": lab.alpha_of(lab.daily(pos), cost_bps=0.0, factors="ff5_mom"),
        "slope_20": lab.slope(e, "drift", "z_mean", realized="b"),
        "slope_20_size_control": lab.slope(e, "drift", "z_mean", realized="b", controls=["log_revenue_q"]),
    }
    return {"primary": primary, "secondary": secondary}
