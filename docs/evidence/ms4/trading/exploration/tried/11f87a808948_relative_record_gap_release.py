"""A claim's probability against the company's public record of kept promises, both beyond the base rate; outcome: the release return."""
NAME = "relative_record_gap_release"
FAMILY = "company_relative"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Excess: the claim's probability p minus m_b0, the base rate of its family and issue year. Record: over the same
company's claims whose verdict was public strictly before the claim's t0 date (y, by its public day y_known), the share that
were fulfilled minus the mean m_b0 of those same claims, that is, how much more often than the base rates of its kinds of
promise the company has kept its word; it needs at least 10 public verdicts (lab.pit_history, by company, for y and for m_b0).
Signal: the excess minus the record. Primary: the slope of the three-day abnormal return at the claim's resolving release (car,
realised on day2) on the signal, no control, errors clustered by company. Secondary: the same slope on the claims dated up to
the lab's fixed middle day and after it; with the size control log_revenue_q; on the market-adjusted release return; with the
literal gap, p minus the company's public fulfilment rate; the slope on the excess alone with the record as a control, on the
claims that have a record (the claim's side of the gap); and the alpha of long the claims whose signal is above the 2/3 quantile
of the signals of all earlier claims and short those at or below the 1/3 quantile (at least 100 earlier signals), each held from
its entry close to day +2 of its release. A company has 10 public verdicts only after about a year in the data, so few claims
of the first year have a signal.
"""

# Why it should work: a company's record with its guidance is a simple, visible number, and investors judge a new promise by it.
# The model's p looks at the promise itself. When p is above what the record supports (a company with a poor record makes an
# easy promise) the market expects a miss too often and the release brings a positive surprise; a company with a good record
# that makes a hard promise is trusted too much. Both give a positive slope.


def run(lab):
    c = lab.claims
    c["ex"] = c["p"] - c["m_b0"]
    c["rate"] = lab.pit_history(c, "y", "y_known", by="cik", min_history=10)
    c["base"] = lab.pit_history(c, "m_b0", "y_known", by="cik", min_history=10)
    c["rec"] = c["rate"] - c["base"]
    c["gap"] = c["ex"] - c["rec"]
    c["gap_raw"] = c["p"] - c["rate"]
    c["leg"] = lab.pit_legs(c, "gap", min_history=100)
    early = lab.early(c)
    has_record = c[c["rec"].notna()]
    return {
        "primary": lab.slope(c, "car", "gap", realized="day2"),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "gap", realized="day2"),
            "late_half": lab.slope(c[~early], "car", "gap", realized="day2"),
            "size_control": lab.slope(c, "car", "gap", realized="day2", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(c, "car_mkt", "gap", realized="day2"),
            "literal_p_minus_rate": lab.slope(c, "car", "gap_raw", realized="day2"),
            "excess_given_record": lab.slope(has_record, "car", "ex", realized="day2", controls=["rec"]),
            "long_short_to_release": lab.long_short(c, "leg"),
        },
    }
