"""A claim's probability beyond its base rate, against the same company's earlier claims; outcome: the release return."""
NAME = "relative_own_excess_release"
FAMILY = "company_relative"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Excess: the claim's probability p minus m_b0, the base rate of its family and issue year (capex has a base rate
near 0.3 and the other families near 0.8, so p itself, compared across a company's claims, mostly says which family a claim is
in). Signal: the excess minus the mean excess of the same company's claims with a strictly earlier t0 date, whatever their family
(lab.pit_standardize, by company, kind demean, at least 5 earlier claims; no outcome is used). Primary: the slope of the
three-day abnormal return at the claim's resolving release (car, realised on day2) on the signal, no control, errors clustered
by company. Secondary: the same slope on the claims dated up to the lab's fixed middle day and after it; with the size control
log_revenue_q; on the market-adjusted release return; with p itself against the company's earlier p (the literal version,
which the capex family dominates); with p against the earlier p of the same company and the same family (at least 5); and the
alpha of long the claims whose signal is above the 2/3 quantile of the signals of all earlier claims and short those at or below
the 1/3 quantile (at least 100 earlier signals), each held from its entry close to day +2 of its release.
The model's fold changes with the issue year, so part of the signal is a common shift between years.
"""

# Why it should work: how a company guides (always cautious, always ambitious) is a habit investors know, so the company's usual
# level of p is in the price. What they are slow to see is that this one promise is easier or harder than the company's usual
# promises, because they judge it by the company's reputation. A claim whose p is above the company's own norm should then be
# met more often than the market expects, and the release should bring a positive surprise: a positive slope.


def run(lab):
    c = lab.claims
    c["ex"] = c["p"] - c["m_b0"]
    c["rel"] = lab.pit_standardize(c, "ex", by="cik", kind="demean", min_history=5)
    c["rel_p"] = lab.pit_standardize(c, "p", by="cik", kind="demean", min_history=5)
    c["rel_fam"] = lab.pit_standardize(c, "p", by=["cik", "family"], kind="demean", min_history=5)
    c["leg"] = lab.pit_legs(c, "rel", min_history=100)
    early = lab.early(c)
    return {
        "primary": lab.slope(c, "car", "rel", realized="day2"),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "rel", realized="day2"),
            "late_half": lab.slope(c[~early], "car", "rel", realized="day2"),
            "size_control": lab.slope(c, "car", "rel", realized="day2", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(c, "car_mkt", "rel", realized="day2"),
            "raw_p_own_mean": lab.slope(c, "car", "rel_p", realized="day2"),
            "same_family_own_mean": lab.slope(c, "car", "rel_fam", realized="day2"),
            "long_short_to_release": lab.long_short(c, "leg"),
        },
    }
