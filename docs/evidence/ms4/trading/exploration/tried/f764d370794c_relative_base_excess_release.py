"""What the model adds beyond the base rate of a claim's family and year (p minus m_b0); outcome: the release return."""
NAME = "relative_base_excess_release"
FAMILY = "company_relative"
KIND = "slope"
SEEN = "V6a and V6b of the trading test (Test 1 and Test 2 on p for the six families together and within family): the signal is p minus the base rate of the family and issue year, probability columns only, and the outcome is the release return"
PARENT = ""
DESCRIPTION = """
Unit: one claim. Signal: the claim's probability p minus m_b0, the base-rate baseline of the same run (one value per family and
issue year): what the model adds beyond the base rate. Nothing of the company's earlier rows is used; this is the comparison
line for the company-relative strategies of this family. Primary: the slope of the three-day abnormal return at the claim's
resolving release (car, realised on day2) on the signal, no control, errors clustered by company. Secondary: the same slope on
the claims dated up to the lab's fixed middle day and after it; with the size control log_revenue_q; on the market-adjusted
release return; with the signal as a z-score against the earlier claims of its own family (strictly earlier t0, at least 50):
the same within family; the alpha of long the claims whose signal is above the 2/3 quantile of the signals of all earlier claims
and short those at or below the 1/3 quantile (at least 100 earlier signals), each held from its entry close to day +2 of its
release; and, per company and t0 date, the slope of the three-factor abnormal return over the 20 sessions after the entry close
(from the session after the company-day's entry day to the twentieth after it; the release falls inside for about 2% of the
claims) on the mean signal of the day's claims.
"""

# Why it should work: how often a kind of guidance is met is common knowledge and should be in the price. What the model adds
# beyond that base rate is specific to the claim, and investors may not have worked it out before the release shows whether the
# promise was kept: a positive slope.


def run(lab):
    c = lab.claims
    c["ex"] = c["p"] - c["m_b0"]
    c["ex_z_family"] = lab.pit_standardize(c, "ex", by="family", kind="z", min_history=50)
    c["leg"] = lab.pit_legs(c, "ex", min_history=100)
    early = lab.early(c)
    day = c.groupby(["cik", "t0_date"], as_index=False)["ex"].mean()
    ev = lab.events().merge(day, on=["cik", "t0_date"], how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    return {
        "primary": lab.slope(c, "car", "ex", realized="day2"),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "ex", realized="day2"),
            "late_half": lab.slope(c[~early], "car", "ex", realized="day2"),
            "size_control": lab.slope(c, "car", "ex", realized="day2", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(c, "car_mkt", "ex", realized="day2"),
            "within_family_z": lab.slope(c, "car", "ex_z_family", realized="day2"),
            "long_short_to_release": lab.long_short(c, "leg"),
            "company_day_drift_20_sessions": lab.slope(ev, "drift", "ex", realized="b"),
        },
    }
