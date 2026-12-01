"""Does p say more about the release where the market has learned to distrust the company? p times the record, main effects in."""
NAME = "annhist_p_x_record_release"
FAMILY = "announcement_history"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Two ingredients.
`zrec` (the company's record with the market, the same as in annhist_record_release): per company-day of issue, the mean of
car_first over the same company's earlier company-days whose first release was public (first_day2) strictly before the t0 date,
at least 4 of them; then a z-score against the records of all company-days with a strictly earlier t0 date in the 365 days before
(at least 100). Every claim of the company-day gets it.
`zp` (fold-aware): the claim's p as a z-score against the earlier claims (strictly earlier t0 date) of its own family and issue
year, at least 30 of them.
Signal: `inter` = zp * zrec.
Primary: the slope of `car` (the three-day three-factor abnormal return at the claim's resolving release, realised on day2) on
`inter` with both main effects zp and zrec as controls, clustered by company.
EXPECTED SIGN, written before the first run: NEGATIVE (p goes with the release return more where the record is poor).
Secondaries, the same calls whatever the data: the primary on the two halves (lab.early); with log_revenue_q added; within the
month of the outcome (fe="M"); with the stock's market-adjusted return of sessions -250 to -30 before the company-day's entry day
added; on car_mkt; and a long-short alpha: long the claims whose -inter is above the 2/3 quantile of the earlier claims' -inter of
the past 365 days (at least 100), short those at or below the 1/3 one, entered at the close of event_entry_day, held to day2
(expected positive).
Rows: the record needs four released company-days of the company, so 2019 is nearly empty; zp is missing for the first 30 claims
of a family in an issue year (most of gross margin and directional). Rule 8: whether the signal exists depends on counts of
earlier rows public at t0; the signal is not a count. The row set is conditional on later resolution.
"""


def run(lab):
    # Who is slow to see what: the market sets its expectation of a claim by its experience with the company. After a run of
    # disappointing releases it discounts every claim of that company, the credible ones too, so what the model sees in a claim
    # is under-used exactly there; where the record is good the claim is believed already and p adds nothing.
    ev = lab.events()
    ev["record"] = lab.pit_history(ev, "car_first", "first_day2", by="cik", stat="mean", min_history=4)
    ev["zrec"] = lab.pit_standardize(ev, "record", kind="z", min_history=100, lookback_days=365)
    ev["pa"], ev["pb"] = lab.shift(ev.entry_day, -250), lab.shift(ev.entry_day, -30)
    ev["past"] = lab.cars(ev, "pa", "pb", model="market")

    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zp"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c = c.merge(ev[["cik", "t0_date", "zrec", "past"]], on=["cik", "t0_date"], how="left")
    c["inter"] = c.zp * c.zrec
    c["neg_inter"] = -c.inter
    c["leg"] = lab.pit_legs(c, "neg_inter", min_history=100, lookback_days=365)

    main = ["zp", "zrec"]
    early = lab.early(c)
    primary = lab.slope(c, "car", "inter", realized="day2", controls=main)
    secondary = {
        "early_half": lab.slope(c[early], "car", "inter", realized="day2", controls=main),
        "late_half": lab.slope(c[~early], "car", "inter", realized="day2", controls=main),
        "size_control": lab.slope(c, "car", "inter", realized="day2", controls=main + ["log_revenue_q"]),
        "within_month": lab.slope(c, "car", "inter", realized="day2", controls=main, fe="M"),
        "past_year_control": lab.slope(c, "car", "inter", realized="day2", controls=main + ["past"]),
        "market_adjusted": lab.slope(c, "car_mkt", "inter", realized="day2", controls=main),
        "long_short_to_release": lab.long_short(c, "leg", entry="event_entry_day"),
    }
    return {"primary": primary, "secondary": secondary}
