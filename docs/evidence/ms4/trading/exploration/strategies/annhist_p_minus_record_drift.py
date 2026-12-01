"""A credible company-day from a company the market has learned to distrust, against the 20 sessions after the entry close."""
NAME = "annhist_p_minus_record_drift"
FAMILY = "announcement_history"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()).
`zrec`: the mean of car_first over the same company's earlier company-days whose first release was public (first_day2) strictly
before this t0 date, at least 4 of them; then a z-score against the records of all company-days with a strictly earlier t0 date in
the 365 days before (at least 100).
`zpe`: each claim's p as a z-score against the earlier claims (strictly earlier t0 date) of its own family and issue year (at
least 30); the mean of these z over the claims of the company-day that have one; then a z-score of that mean against the means of
all company-days with a strictly earlier t0 date in the 365 days before (at least 100).
Signal: `gap` = zpe - zrec.
Outcome: the abnormal return of sessions 1 to 20 after the close of the company-day's entry day (the latest entry day among its
claims), betas-only three-factor model (ff3b), realised on the 20th session. The release of a claim falls inside this span for
about 2% of the claims; the span holds no other release by construction.
Primary: the slope of that return on `gap`, clustered by company, no control.
EXPECTED SIGN, written before the first run: POSITIVE (the market is slow to credit a credible claim from a company that has
disappointed it).
Secondaries, the same calls whatever the data: the primary on the two halves (lab.early); with log_revenue_q; within the month of
the outcome (fe="M"); the market-adjusted return of the same span; with the stock's market-adjusted return of sessions -250 to -30
before the entry day as a control; and a long-short alpha: long the company-days whose gap is above the 2/3 quantile of the
earlier company-days' gap of the past 365 days (at least 100), short those at or below the 1/3 one, entered at the entry close,
held 20 sessions (expected positive; many sessions between earnings seasons hold fewer than 10 positions a leg and are left out,
so the alpha is that of the sessions counted).
Rows: the record needs four released company-days of the company, so 2019 is nearly empty. Rule 8: the mean over the claims of a
day and the existence of the record depend on which rows exist; neither signal is a count. The row set is conditional on later
resolution.
"""


def run(lab):
    # Who is slow to see what: after a run of disappointing releases, holders do not take a new claim at its word and wait for
    # proof. If the claim is a credible one for its kind, the price adjusts over the following weeks instead of on the day.
    ev = lab.events()
    ev["record"] = lab.pit_history(ev, "car_first", "first_day2", by="cik", stat="mean", min_history=4)
    ev["zrec"] = lab.pit_standardize(ev, "record", kind="z", min_history=100, lookback_days=365)

    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zp"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    zm = c.groupby(["cik", "t0_date"], as_index=False).agg(zp_mean=("zp", "mean"))
    ev = ev.merge(zm, on=["cik", "t0_date"], how="left")
    ev["zpe"] = lab.pit_standardize(ev, "zp_mean", kind="z", min_history=100, lookback_days=365)
    ev["gap"] = ev.zpe - ev.zrec
    ev["leg"] = lab.pit_legs(ev, "gap", min_history=100, lookback_days=365)

    ev["pa"], ev["pb"] = lab.shift(ev.entry_day, -250), lab.shift(ev.entry_day, -30)
    ev["past"] = lab.cars(ev, "pa", "pb", model="market")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", model="ff3b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")

    early = lab.early(ev)
    primary = lab.slope(ev, "drift", "gap", realized="b")
    secondary = {
        "early_half": lab.slope(ev[early], "drift", "gap", realized="b"),
        "late_half": lab.slope(ev[~early], "drift", "gap", realized="b"),
        "size_control": lab.slope(ev, "drift", "gap", realized="b", controls=["log_revenue_q"]),
        "within_month": lab.slope(ev, "drift", "gap", realized="b", fe="M"),
        "market_adjusted": lab.slope(ev, "drift_mkt", "gap", realized="b"),
        "past_year_control": lab.slope(ev, "drift", "gap", realized="b", controls=["past"]),
        "long_short_20_sessions": lab.long_short(ev, "leg", last="b"),
    }
    return {"primary": primary, "secondary": secondary}
