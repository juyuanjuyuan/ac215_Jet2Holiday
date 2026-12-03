"""A company-day's probabilities against the company's public record of kept promises; outcome: the next 20 sessions."""
NAME = "relative_record_gap_drift20"
FAMILY = "company_relative"
KIND = "slope"
SEEN = ""
PARENT = "relative_record_gap_release"
DESCRIPTION = """
Unit: one company and t0 date (lab.events). For each claim, the excess is p minus m_b0 (the base rate of its family and issue
year). Record: over the same company's claims whose verdict was public strictly before the t0 date (y, by its public day
y_known), the share that were fulfilled minus the mean m_b0 of those same claims; it needs at least 10 public verdicts
(lab.pit_history, by company, for y and for m_b0). The gap of a claim is its excess minus the record. Signal: the mean gap over
the claims of the company-day. Outcome: the three-factor abnormal return over the 20 sessions after the entry close, from the
session after the company-day's entry day (the latest entry day among its claims) to the twentieth session after it; the
resolving release falls inside that window for about 2% of the claims. Primary: the slope of that return on the signal, realised
on the window's last day, no control, errors clustered by company. Secondary: the same slope on the company-days dated up to the
lab's fixed middle day and after it; with the size control log_revenue_q; on the market-adjusted return of the same window; and
the alpha of long the company-days whose signal is above the 2/3 quantile of the signals of all earlier company-days and short
those at or below the 1/3 quantile (at least 100 earlier signals), each held for the same 20 sessions. With a holding period of
20 sessions about half of the sessions, those between earnings seasons, hold fewer than 10 positions in a leg and are left out
of the alpha. A company has 10 public verdicts only after about a year in the data, so few company-days of the first year have
a signal.
"""

# Why it should work: investors judge new guidance by the company's visible record with earlier guidance, the model by the
# promises themselves. Where p is above what the record supports, the guidance is discounted too much on the day; if analysts
# take some weeks to see that, the price drifts up after the entry, and down where a good record covers hard promises: a positive
# slope.


def run(lab):
    c = lab.claims
    c["ex"] = c["p"] - c["m_b0"]
    c["rate"] = lab.pit_history(c, "y", "y_known", by="cik", min_history=10)
    c["base"] = lab.pit_history(c, "m_b0", "y_known", by="cik", min_history=10)
    c["gap"] = c["ex"] - (c["rate"] - c["base"])
    day = c.groupby(["cik", "t0_date"], as_index=False)["gap"].mean()
    ev = lab.events().merge(day, on=["cik", "t0_date"], how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["leg"] = lab.pit_legs(ev, "gap", min_history=100)
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift", "gap", realized="b"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "gap", realized="b"),
            "late_half": lab.slope(ev[~early], "drift", "gap", realized="b"),
            "size_control": lab.slope(ev, "drift", "gap", realized="b", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(ev, "drift_mkt", "gap", realized="b"),
            "long_short_20_sessions": lab.long_short(ev, "leg", last="b"),
        },
    }
