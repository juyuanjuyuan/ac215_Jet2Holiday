"""Company-day: the kept model's probability minus the pooled LightGBM's, per claim, against the 20-session drift."""
NAME = "models_pool_gap_drift20"
FAMILY = "several_models"
KIND = "slope"
SEEN = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events). Per claim: g = p - m_pool, the kept model's probability minus the pooled LightGBM
model's probability of the same claim (what the kept model sees that the simpler model does not; g is nearly unrelated to the
level of p). g becomes a z-score against the claims of the same family with a strictly earlier t0 (at least 50). Signal of the
company-day: the mean of that z-score over its claims that have one (a mean, not a count). Outcome: the three-factor abnormal
return of the 20 sessions after the close of the company-day's entry day (sessions +1 to +20; entry = the latest entry day among
its claims), realised on session +20. The window leaves the release out: the resolving release falls inside it for about 2% of
the claims, hence SEEN = "". Primary: the slope of that drift on the signal, errors clustered by company. Secondary: the same
slope on the earlier and on the later half (lab.early), with the size control log_revenue_q, with the market-adjusted drift, and a
long-short alpha: long the company-days whose signal is above the 2/3 quantile of earlier company-days' signals, short those at or
below the 1/3 quantile (at least 100 earlier), held from the entry close for 20 sessions. With a 20-session hold many sessions
between earnings seasons hold fewer than 10 positions a leg and are left out: the alpha is that of the sessions counted.
Signal: probability columns only. Rows are claims that were later resolved (rule 8); no count is used as a signal.
"""

# Why it could work: what two models agree on is the obvious part of a claim's attainability (the family, the horizon, the
# company's record), which the market can see as well. The kept model was chosen because it predicts verdicts better than
# the pooled trees; the part of its view the simpler model misses is the part a quick reader of the filing is most likely
# to miss too, so it is the part most likely to be priced slowly. A weak prior: the gap is also where model noise lives.


def run(lab):
    c = lab.claims
    c["raw"] = c["p"] - c["m_pool"]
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
