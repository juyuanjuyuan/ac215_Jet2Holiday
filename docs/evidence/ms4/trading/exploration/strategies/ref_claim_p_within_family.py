"""Reference strategy: one claim, one probability, compared inside its family (V6b of the trading test, in the lab's terms)."""
NAME = "ref_claim_p_within_family"
FAMILY = "reference"
KIND = "slope"
DESCRIPTION = """
Unit: one claim. Signal: the claim's probability p (M4-15's kept model) as a z-score against the earlier claims of its own family
(every claim of that family with a strictly earlier t0; at least 50 of them). Primary: the slope of the three-day abnormal return at
the claim's resolving release (`car`) on that z-score, with the size control `log_revenue_q`, errors clustered by company.
Secondary: long the claims whose p is above the 2/3 quantile of the earlier p of their family, short those at or below the 1/3
quantile (at least 100 earlier claims), each held from the close of its entry day to the close of day +2 of its release.
This is V6b with breakpoints and standardisation taken from earlier claims only. V6b was seen on all development rows before the
exploration began, so this strategy is a reference line and not a discovery.
"""


def run(lab):
    c = lab.claims.copy()
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    c["leg"] = lab.pit_legs(c, "p", by="family", min_history=100)
    return {"primary": lab.slope(c, "car", "z", controls=["log_revenue_q"]),
            "secondary": {"long_short_to_release": lab.long_short(c, "leg")}}
