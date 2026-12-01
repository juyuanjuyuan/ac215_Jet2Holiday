"""Company-day, revenue claims: the kept model's probability minus the frozen candidate's, against the 20-session drift."""
NAME = "models_rev_pa_gap_drift20"
FAMILY = "several_models"
KIND = "slope"
SEEN = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events) that has at least one revenue claim with a registered probability p_a; other
company-days have no signal and are left out by the measure. Per revenue claim: g = p - p_a, the kept model's probability minus
the frozen candidate's (group A) probability of the same claim. g becomes a z-score against the revenue claims with a strictly
earlier t0 (by family; at least 50). Signal of the company-day: the mean of that z-score over its revenue claims that have one
(a mean, not a count). Outcome: the three-factor abnormal return of the 20 sessions after the close of the company-day's entry
day (sessions +1 to +20; entry = the latest entry day among all its claims), realised on session +20. The window leaves the
release out: the resolving release falls inside it for about 2% of the claims, hence SEEN = "". Primary: the slope of that drift
on the signal, errors clustered by company. Secondary: the same slope on the earlier and on the later half (lab.early), with the
size control log_revenue_q, with the market-adjusted drift, and a long-short alpha: long the company-days whose signal is above
the 2/3 quantile of earlier company-days' signals, short those at or below the 1/3 quantile (at least 100 earlier with a signal),
held from the entry close for 20 sessions. Few positions: most sessions hold fewer than 10 a leg and are left out, and the alpha
is that of the sessions counted. Signal: probability columns only. Rule 8: the row set is the company-days with a revenue claim
that was later resolved; that presence selects the rows but is not the signal, and both legs are selected alike.
"""

# Why it could work: the kept model and the frozen candidate were built at different times with different features and
# methods; where the newer model rates a revenue guidance as easier to meet than the older one does, it has found something
# about attainability that the simpler reading misses. As for the gap to the pooled trees, the part one model misses is the
# part a quick reader of the filing may miss too. A weak prior, and a small sample (about 1,250 company-days).


def run(lab):
    c = lab.claims
    c["raw"] = c["p"] - c["p_a"]
    c["z"] = lab.pit_standardize(c, "raw", by="family", kind="z", min_history=50)
    day = c.groupby(["cik", "t0_date"], as_index=False)["z"].mean().rename(columns={"z": "sig"})
    e = lab.events().merge(day, on=["cik", "t0_date"], how="left")
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["leg"] = lab.pit_legs(e, "sig", min_history=100)
    early = lab.early(e)
    return {
        "primary": lab.slope(e, "drift", "sig", realized="b"),
        "secondary": {
            "early_half": lab.slope(e[early], "drift", "sig", realized="b"),
            "late_half": lab.slope(e[~early], "drift", "sig", realized="b"),
            "size_control": lab.slope(e, "drift", "sig", realized="b", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(e, "drift_mkt", "sig", realized="b"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
