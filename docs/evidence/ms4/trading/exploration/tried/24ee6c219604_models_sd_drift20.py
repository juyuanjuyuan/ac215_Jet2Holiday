"""Company-day: the disagreement of three models about each claim, against the 20-session drift after the filing."""
NAME = "models_sd_drift20"
FAMILY = "several_models"
KIND = "slope"
SEEN = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events). Per claim: d = the standard deviation (population, ddof 0) across three
probabilities of the same claim: p (the kept model), m_pool (the pooled LightGBM) and m_fam (the per-family LightGBM). d is
right-skewed, so it becomes a rank (the share at or below it) among the claims of the same family with a strictly earlier t0 (at
least 50). Signal of the company-day: the mean of that rank over its claims that have one (a mean, not a count). Outcome: the
three-factor abnormal return of the 20 sessions after the close of the company-day's entry day (sessions +1 to +20; entry = the
latest entry day among its claims), realised on session +20. The window leaves the release out: the resolving release falls
inside it for about 2% of the claims, hence SEEN = "". Primary: the slope of that drift on the signal, errors clustered by
company. Secondary: the same slope on the earlier and on the later half (lab.early), with the size control log_revenue_q, with
the level of the three models as a control (lvl: the company-day mean of the within-family z-score of the mean of the three
probabilities; d is larger where p is lower, so this asks whether disagreement says anything beyond the level), with the
market-adjusted drift, and a long-short alpha: long the company-days whose signal is above the 2/3 quantile of earlier
company-days' signals, short those at or below the 1/3 quantile (at least 100 earlier), held from the entry close for 20
sessions. With a 20-session hold many sessions between earnings seasons hold fewer than 10 positions a leg and are left out: the
alpha is that of the sessions counted. Signal: probability columns only. Rows are claims that were later resolved (rule 8); no
count is used as a signal.
"""

# Hypothesis: three models trained on the same history disagree where the history is thin or contradictory, so disagreement
# marks claims whose outcome is genuinely uncertain. If investors face the same uncertainty and dislike it, the stock carries a
# discount at issue that unwinds as analysts digest the guidance over the next weeks: a positive drift. The opposite reading
# (uncertain stories are overpriced when pessimists cannot short) gives a negative one; the test is two-sided.


def run(lab):
    c = lab.claims
    three = c[["p", "m_pool", "m_fam"]]
    c["d"] = three.std(axis=1, ddof=0)
    c["m"] = three.mean(axis=1)
    c["r"] = lab.pit_standardize(c, "d", by="family", kind="rank", min_history=50)
    c["zm"] = lab.pit_standardize(c, "m", by="family", kind="z", min_history=50)
    day = c.groupby(["cik", "t0_date"], as_index=False)[["r", "zm"]].mean().rename(columns={"r": "sig", "zm": "lvl"})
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
            "level_control": lab.slope(e, "drift", "sig", realized="b", controls=["lvl", "log_revenue_q"]),
            "market_adjusted": lab.slope(e, "drift_mkt", "sig", realized="b"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
