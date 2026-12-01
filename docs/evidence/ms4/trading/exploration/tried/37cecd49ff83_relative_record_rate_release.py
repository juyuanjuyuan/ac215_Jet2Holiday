"""The company's public record of kept promises beyond the base rate, by itself; outcome: the release return."""
NAME = "relative_record_rate_release"
FAMILY = "company_relative"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Signal: the record of the claim's company as it was public at t0: over the same company's claims whose verdict
was public strictly before the claim's t0 date (y, by its public day y_known), the share that were fulfilled minus the mean
m_b0 (the base rate of family and issue year) of those same claims; it needs at least 10 public verdicts (lab.pit_history, by
company, for y and for m_b0). The claim's own probability is not used: this is the comparison for the strategies that set p
against the record. Primary: the slope of the three-day abnormal return at the claim's resolving release (car, realised on day2)
on the signal, no control, errors clustered by company. Secondary: the same slope on the claims dated up to the lab's fixed
middle day and after it; with the size control log_revenue_q; on the market-adjusted release return; with the fulfilment rate
itself, without the base rates; the alpha of long the claims whose signal is above the 2/3 quantile of the signals of all
earlier claims and short those at or below the 1/3 quantile (at least 100 earlier signals), each held from its entry close to
day +2 of its release; and, per company and t0 date, the slope of the three-factor abnormal return over the 20 sessions after
the entry close (from the session after the company-day's entry day to the twentieth after it; the release falls inside for
about 2% of the claims) on the signal. The signal is the same for all claims of a company-day and moves slowly within a
company. A company has 10 public verdicts only after about a year in the data, so few claims of the first year have a signal.
"""

# Why it should work: how a company guides is a habit (one that sets easy targets keeps setting them), so a record above the base
# rate predicts further kept promises. If investors give too little weight to that persistence, as with strings of earnings
# beats, the releases of companies with a good record bring positive surprises: a positive slope. It is the opposite reading of
# the record to the gap strategy, where the market is said to lean on the record too much.


def run(lab):
    c = lab.claims
    c["rate"] = lab.pit_history(c, "y", "y_known", by="cik", min_history=10)
    c["base"] = lab.pit_history(c, "m_b0", "y_known", by="cik", min_history=10)
    c["rec"] = c["rate"] - c["base"]
    c["leg"] = lab.pit_legs(c, "rec", min_history=100)
    early = lab.early(c)
    day = c.groupby(["cik", "t0_date"], as_index=False)["rec"].mean()
    ev = lab.events().merge(day, on=["cik", "t0_date"], how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    return {
        "primary": lab.slope(c, "car", "rec", realized="day2"),
        "secondary": {
            "early_half": lab.slope(c[early], "car", "rec", realized="day2"),
            "late_half": lab.slope(c[~early], "car", "rec", realized="day2"),
            "size_control": lab.slope(c, "car", "rec", realized="day2", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(c, "car_mkt", "rec", realized="day2"),
            "rate_without_base": lab.slope(c, "car", "rate", realized="day2"),
            "long_short_to_release": lab.long_short(c, "leg"),
            "company_day_drift_20_sessions": lab.slope(ev, "drift", "rec", realized="b"),
        },
    }
