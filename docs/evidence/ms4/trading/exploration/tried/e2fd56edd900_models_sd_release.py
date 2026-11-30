"""Claim: the disagreement of three models about the claim, against the abnormal return at its resolving release."""
NAME = "models_sd_release"
FAMILY = "several_models"
KIND = "slope"
SEEN = "V5/V6 of the trading test: signals of probability columns only (p, m_pool, m_fam, m_b0, p_a), compared within family, against the abnormal return at the release, as V6b's slope and sort, seen on all development rows of 2019 to 2024"
PARENT = "models_sd_drift20"
DESCRIPTION = """
The release version of the family's five signals, for comparison with the 20-session drift files; it relates to a seen result.
Unit: one claim. d = the standard deviation (population, ddof 0) across p (the kept model), m_pool (the pooled LightGBM) and
m_fam (the per-family LightGBM) of the claim; r_sd = its rank (the share at or below it) among the claims of the same family
with a strictly earlier t0 (at least 50). Primary: the slope of the three-day abnormal return at the claim's resolving release
(car, realised on day2) on r_sd, with the size control log_revenue_q, errors clustered by company (as the reference line).
Secondary, for the primary signal: the same slope on the earlier and on the later half (lab.early); with the level as a second
control (z_ens: the within-family z-score of the mean of the three probabilities, because d is larger where p is lower); with the
market-adjusted return car_mkt; and a long-short alpha: long the claims whose d is above the 2/3 quantile of the earlier d of
their family, short those at or below the 1/3 quantile (at least 100 earlier), each held from the close of its entry day to the
close of day +2 of its release. Secondary, the release versions of the other four signals, each the same slope of car with the
size control on a z-score against the earlier claims of the family (at least 50): z_b0 of p - m_b0 (the kept model against the
base rate of the family and issue year), z_ens of the mean of the three probabilities, z_pool of p - m_pool, and z_pa of
p - p_a (revenue claims with a registered probability only). Signal: probability columns only. Rows are claims that were later
resolved (rule 8); no count is used as a signal.
"""

# Hypothesis: models disagree where the history is thin or contradictory, so disagreement marks claims whose outcome is
# genuinely uncertain. If that uncertainty is priced, the stock carries a discount until the release resolves it, and the
# release return is higher for high-disagreement claims (as the earnings-announcement premium is larger for uncertain
# companies). The other four signals ask whether attainability the models see is news at the release.


def run(lab):
    c = lab.claims
    three = c[["p", "m_pool", "m_fam"]]
    c["d"] = three.std(axis=1, ddof=0)
    c["m"] = three.mean(axis=1)
    c["e_b0"] = c["p"] - c["m_b0"]
    c["e_pool"] = c["p"] - c["m_pool"]
    c["e_pa"] = c["p"] - c["p_a"]
    c["r_sd"] = lab.pit_standardize(c, "d", by="family", kind="rank", min_history=50)
    c["z_ens"] = lab.pit_standardize(c, "m", by="family", kind="z", min_history=50)
    c["z_b0"] = lab.pit_standardize(c, "e_b0", by="family", kind="z", min_history=50)
    c["z_pool"] = lab.pit_standardize(c, "e_pool", by="family", kind="z", min_history=50)
    c["z_pa"] = lab.pit_standardize(c, "e_pa", by="family", kind="z", min_history=50)
    c["leg"] = lab.pit_legs(c, "d", by="family", min_history=100)
    early = lab.early(c)
    size = ["log_revenue_q"]
    return {
        "primary": lab.slope(c, "car", "r_sd", realized="day2", controls=size),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "r_sd", realized="day2", controls=size),
            "late_half": lab.slope(c[~early], "car", "r_sd", realized="day2", controls=size),
            "level_control": lab.slope(c, "car", "r_sd", realized="day2", controls=["z_ens", "log_revenue_q"]),
            "market_adjusted": lab.slope(c, "car_mkt", "r_sd", realized="day2", controls=size),
            "long_short_to_release": lab.long_short(c, "leg"),
            "release_edge_b0": lab.slope(c, "car", "z_b0", realized="day2", controls=size),
            "release_ens": lab.slope(c, "car", "z_ens", realized="day2", controls=size),
            "release_pool_gap": lab.slope(c, "car", "z_pool", realized="day2", controls=size),
            "release_rev_pa_gap": lab.slope(c, "car", "z_pa", realized="day2", controls=size),
        },
    }
