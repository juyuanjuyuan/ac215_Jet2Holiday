"""A company-day's probabilities beyond their base rates, against the company's earlier claims; outcome: the next 20 sessions."""
NAME = "relative_own_excess_drift20"
FAMILY = "company_relative"
KIND = "slope"
SEEN = ""
PARENT = "relative_own_excess_release"
DESCRIPTION = """
Unit: one company and t0 date (lab.events). For each claim, the excess is p minus m_b0 (the base rate of its family and issue
year), and its relative excess is the excess minus the mean excess of the same company's claims with a strictly earlier t0 date
(lab.pit_standardize, by company, kind demean, at least 5 earlier claims; no outcome is used). Signal: the mean relative excess
over the claims of the company-day. Outcome: the three-factor abnormal return over the 20 sessions after the entry close, from
the session after the company-day's entry day (the latest entry day among its claims) to the twentieth session after it; the
resolving release falls inside that window for about 2% of the claims. Primary: the slope of that return on the signal, realised
on the window's last day, no control, errors clustered by company. Secondary: the same slope on the company-days dated up to the
lab's fixed middle day and after it; with the size control log_revenue_q; on the market-adjusted return of the same window; and
the alpha of long the company-days whose signal is above the 2/3 quantile of the signals of all earlier company-days and short
those at or below the 1/3 quantile (at least 100 earlier signals), each held for the same 20 sessions. With a holding period of
20 sessions about half of the sessions, those between earnings seasons, hold fewer than 10 positions in a leg and are left out
of the alpha. The model's fold changes with the issue year, so part of the signal is a common shift between years.
"""

# Why it should work: investors know a company's guiding habit, and are slow to see that the promises of this day are easier or
# harder than the company's usual ones. Guidance that is easy by the company's own standard looks unambitious on the day; if
# analysts take some weeks to see that it will be met (and guidance that is hard by its own standard to see that it will not),
# the price drifts after the entry: a positive slope.


def run(lab):
    c = lab.claims
    c["ex"] = c["p"] - c["m_b0"]
    c["rel"] = lab.pit_standardize(c, "ex", by="cik", kind="demean", min_history=5)
    day = c.groupby(["cik", "t0_date"], as_index=False)["rel"].mean()
    ev = lab.events().merge(day, on=["cik", "t0_date"], how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["leg"] = lab.pit_legs(ev, "rel", min_history=100)
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift", "rel", realized="b"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "rel", realized="b"),
            "late_half": lab.slope(ev[~early], "drift", "rel", realized="b"),
            "size_control": lab.slope(ev, "drift", "rel", realized="b", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(ev, "drift_mkt", "rel", realized="b"),
            "long_short_20_sessions": lab.long_short(ev, "leg", last="b"),
        },
    }
