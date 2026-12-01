"""The company's record with the market (the mean abnormal return of its earlier releases) against its next release. No p."""
NAME = "annhist_record_release"
FAMILY = "announcement_history"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
A baseline without any probability. Unit: one company-day of issue (lab.events()).
Record: the mean of car_first (the three-day three-factor abnormal return at the first release of a company-day) over the same
company's earlier company-days whose first release was public (first_day2) strictly before this t0 date; at least 4 of them
(lab.pit_history by cik). Signal `zrec`: the record as a z-score against the records of all company-days with a strictly earlier
t0 date in the 365 days before (at least 100), so that one standard deviation is the same unit in both runs although records
tighten as histories grow.
Primary: the slope of car_first (realised on first_day2) on zrec, clustered by company, no control.
EXPECTED SIGN, written before the first run: POSITIVE (a company whose earlier releases disappointed keeps disappointing).
Secondaries, the same calls whatever the data: the primary on the two halves (lab.early); with log_revenue_q; within the month of
the outcome (fe="M"); with the stock's market-adjusted return of sessions -250 to -30 before the entry day as a control (is the
record only momentum?); the record as a rank against the same earlier records (outliers); at claim level, `car` and `car_mkt`
(realised on day2) on the company-day's zrec; at claim level, `car` on a record built from claims (the mean `car` of the company's
earlier claims with day2 before t0, at least 8 claims, the same z-score with at least 300 earlier claims); a long-short alpha (long
above the 2/3 quantile of the earlier records of the past 365 days, short at or below the 1/3 one, entered at the entry close, held
to first_day2); and the same signal against the 20 sessions after the entry close (sessions 1 to 20, betas-only three-factor
return; within the month; market-adjusted; with the past-year control). The release falls inside that span for about 2% of claims.
Rows: a company-day has a signal only from the company's fifth released company-day on, so 2019 is nearly empty. Rule 8: whether
the signal exists depends on a count of earlier rows already released at t0 (public then); the signal itself is a mean, not a count.
The row set is conditional on later resolution.
"""


def run(lab):
    # Who is slow to see what: investors anchor each quarter on the consensus and are slow to learn a company's habit (guiding low
    # and beating, or promising and missing). The serial correlation of surprises is underpriced (Bernard and Thomas; Chan,
    # Jegadeesh and Lakonishok), so the next release repeats the sign of the earlier ones.
    ev = lab.events()
    ev["record"] = lab.pit_history(ev, "car_first", "first_day2", by="cik", stat="mean", min_history=4)
    ev["zrec"] = lab.pit_standardize(ev, "record", kind="z", min_history=100, lookback_days=365)
    ev["rec_rank"] = lab.pit_standardize(ev, "record", kind="rank", min_history=100, lookback_days=365)
    ev["leg"] = lab.pit_legs(ev, "record", min_history=100, lookback_days=365)
    ev["pa"], ev["pb"] = lab.shift(ev.entry_day, -250), lab.shift(ev.entry_day, -30)
    ev["past"] = lab.cars(ev, "pa", "pb", model="market")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", model="ff3b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")

    c = lab.claims
    c["rec_claims"] = lab.pit_history(c, "car", "day2", by="cik", stat="mean", min_history=8)
    c["zrec_claims"] = lab.pit_standardize(c, "rec_claims", kind="z", min_history=300, lookback_days=365)
    c = c.merge(ev[["cik", "t0_date", "zrec"]], on=["cik", "t0_date"], how="left")

    early = lab.early(ev)
    primary = lab.slope(ev, "car_first", "zrec", realized="first_day2")
    secondary = {
        "early_half": lab.slope(ev[early], "car_first", "zrec", realized="first_day2"),
        "late_half": lab.slope(ev[~early], "car_first", "zrec", realized="first_day2"),
        "size_control": lab.slope(ev, "car_first", "zrec", realized="first_day2", controls=["log_revenue_q"]),
        "within_month": lab.slope(ev, "car_first", "zrec", realized="first_day2", fe="M"),
        "past_year_control": lab.slope(ev, "car_first", "zrec", realized="first_day2", controls=["past"]),
        "record_as_rank": lab.slope(ev, "car_first", "rec_rank", realized="first_day2"),
        "claims_car": lab.slope(c, "car", "zrec", realized="day2"),
        "claims_car_mkt": lab.slope(c, "car_mkt", "zrec", realized="day2"),
        "claims_record_of_claims": lab.slope(c, "car", "zrec_claims", realized="day2"),
        "long_short_to_first_release": lab.long_short(ev, "leg", last="first_day2"),
        "drift_1_20_ff3b": lab.slope(ev, "drift", "zrec", realized="b"),
        "drift_1_20_within_month": lab.slope(ev, "drift", "zrec", realized="b", fe="M"),
        "drift_1_20_market": lab.slope(ev, "drift_mkt", "zrec", realized="b"),
        "drift_1_20_past_year_control": lab.slope(ev, "drift", "zrec", realized="b", controls=["past"]),
    }
    return {"primary": primary, "secondary": secondary}
