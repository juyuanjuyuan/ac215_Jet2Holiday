"""A credible claim from a company the market has learned to distrust: z of p minus z of the record, against the release."""
NAME = "annhist_p_minus_record_release"
FAMILY = "announcement_history"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Two ingredients, the same as in annhist_p_x_record_release.
`zrec`: per company-day of issue, the mean of car_first over the same company's earlier company-days whose first release was
public (first_day2) strictly before the t0 date, at least 4 of them; then a z-score against the records of all company-days with a
strictly earlier t0 date in the 365 days before (at least 100). Every claim of the company-day gets it.
`zp` (fold-aware): the claim's p as a z-score against the earlier claims (strictly earlier t0 date) of its own family and issue
year, at least 30 of them.
Signal: `gap` = zp - zrec (high when the claim is credible for its family and year while the company's releases have disappointed).
Primary: the slope of `car` (the three-day three-factor abnormal return at the claim's resolving release, realised on day2) on
`gap`, clustered by company, no control.
EXPECTED SIGN, written before the first run: POSITIVE. (This is the opposite of what a persistent record would give through the
record alone, the expectation written in annhist_record_release; the two files were written together before either ran.)
Secondaries, the same calls whatever the data: the primary on the two halves (lab.early); with log_revenue_q; within the month of
the outcome (fe="M"); with the stock's market-adjusted return of sessions -250 to -30 before the company-day's entry day as a
control; on car_mkt; and a long-short alpha: long the claims whose gap is above the 2/3 quantile of the earlier claims' gap of
the past 365 days (at least 100), short those at or below the 1/3 one, entered at the close of event_entry_day, held to day2
(expected positive).
Rows: the record needs four released company-days of the company, so 2019 is nearly empty; zp is missing for the first 30 claims
of a family in an issue year. Rule 8: whether the signal exists depends on counts of earlier rows public at t0; the signal is not a
count. The row set is conditional on later resolution.
"""


def run(lab):
    # Who is slow to see what: a market that was disappointed by a company's last releases expects the next one to disappoint
    # too and prices its claims low; when the claim is in fact a credible one, the release is better than that expectation.
    ev = lab.events()
    ev["record"] = lab.pit_history(ev, "car_first", "first_day2", by="cik", stat="mean", min_history=4)
    ev["zrec"] = lab.pit_standardize(ev, "record", kind="z", min_history=100, lookback_days=365)
    ev["pa"], ev["pb"] = lab.shift(ev.entry_day, -250), lab.shift(ev.entry_day, -30)
    ev["past"] = lab.cars(ev, "pa", "pb", model="market")

    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zp"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c = c.merge(ev[["cik", "t0_date", "zrec", "past"]], on=["cik", "t0_date"], how="left")
    c["gap"] = c.zp - c.zrec
    c["leg"] = lab.pit_legs(c, "gap", min_history=100, lookback_days=365)

    early = lab.early(c)
    primary = lab.slope(c, "car", "gap", realized="day2")
    secondary = {
        "early_half": lab.slope(c[early], "car", "gap", realized="day2"),
        "late_half": lab.slope(c[~early], "car", "gap", realized="day2"),
        "size_control": lab.slope(c, "car", "gap", realized="day2", controls=["log_revenue_q"]),
        "within_month": lab.slope(c, "car", "gap", realized="day2", fe="M"),
        "past_year_control": lab.slope(c, "car", "gap", realized="day2", controls=["past"]),
        "market_adjusted": lab.slope(c, "car_mkt", "gap", realized="day2"),
        "long_short_to_release": lab.long_short(c, "leg", entry="event_entry_day"),
    }
    return {"primary": primary, "secondary": secondary}
