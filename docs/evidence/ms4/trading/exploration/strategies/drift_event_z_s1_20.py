"""Company-day mean of the fold-aware z of p against the betas-only abnormal return of the 20 sessions after the entry close."""
NAME = "drift_event_z_s1_20"
FAMILY = "drift_clean"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Expected sign, written before the first run: POSITIVE (credible guidance is absorbed slowly).

Unit: the company-day of issue (one row of lab.events() per company and t0 date; entry at the close of the latest entry day
among the day's claims). Signal: for each claim, p as a z-score against the earlier claims (strictly earlier t0 date) of the
same family and the same issue year, at least 30 of them (the model is refitted per issue year, so the comparison stays inside
the fold); the company-day's signal is the mean of that z over its claims that have one (a claim without 30 earlier claims of
its family and year has none; a company-day where no claim has one is left out by the measure). Nothing is fitted. The signal is
built from probability columns only; no count or presence of rows enters it.

Outcome: the abnormal return of sessions 1 to 20 after the entry close, three-factor betas fitted on sessions -250 to -30
before the window, without the intercept (model ff3b), realised on the 20th session. The resolving release of a claim falls
inside these 20 sessions for about 2% of the claims (the guide's figure), so the outcome leaves the release out and SEEN is "".

Primary: the slope of that return on the signal (per standard deviation of the signal), errors clustered by company, no control.
Why sessions 1 to 20 and not 6 to 20 as the primary (chosen by argument before any run): the entry close already lies one full
session after the filing, so the announcement reaction is outside both windows; if credible guidance is absorbed slowly the
drift is strongest right after the news, so leaving the first week out removes the part where the hypothesis has most power; a
position taken at the entry close earns sessions 1 to 20, so the slope and the long-short alpha of this family measure the same
thing; and round 1 showed a larger t for 6 to 20 with the biased return model, so choosing it now would be choosing by a result.
The cost: for guidance issued with earnings, sessions 1 to 5 hold the tail of the reaction to the same earnings release, which
is noise for this signal and may go with p. Sessions 6 to 20 are therefore the first secondary.

Secondaries (the same calls whatever the data): the slope for sessions 6 to 20 (ff3b); the primary on the earlier and on the
later half (lab.early); with the control log_revenue_q; within the calendar month of the outcome (fe="M"); with the
market-adjusted return of sessions 1 to 20; with a control for the stock's market-adjusted return of sessions -250 to -30
before the entry day; with the variant signal (the mean over the day's claims of the z of p against the claims of the same
family of the last 90 days, at least 30); and the gross alpha of long the company-days whose signal is above the 2/3 quantile
of the signals of all earlier company-days, short those at or below the 1/3 quantile (at least 100 earlier company-days), each
held from the entry close through session 20 (about half of the sessions are left out as thin, between earnings seasons).
"""

# Why it should work: p says how likely the guided number is to be met, given the claim and the company's record. If investors
# take guidance at face value on the day (the same weight for a reliable guider and for an unreliable one), the price moves too
# little for guidance that is credible (often conservative) and too much for guidance that is not; analysts and investors who
# are slow to tell the two apart correct this over the following weeks, as notes, conferences and peers' reports come in.


def company_days(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["z90"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=30, lookback_days=90)
    per_day = c.groupby(["cik", "t0_date"])[["z", "z90"]].mean()
    return lab.events().join(per_day, on=["cik", "t0_date"])


def run(lab):
    e = company_days(lab)
    e["a"], e["a6"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 6), lab.shift(e.entry_day, 20)
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["drift20"] = lab.cars(e, "a", "b", model="ff3b", name="drift20")
    e["drift6_20"] = lab.cars(e, "a6", "b", model="ff3b", name="drift6_20")
    e["drift20_mkt"] = lab.cars(e, "a", "b", model="market", name="drift20_mkt")
    e["past_year"] = lab.cars(e, "pa", "pb", model="market")
    e["leg"] = lab.pit_legs(e, "z", min_history=100)
    early = lab.early(e)
    primary = lab.slope(e, "drift20", "z", realized="b")
    secondary = {
        "sessions_6_20": lab.slope(e, "drift6_20", "z", realized="b"),
        "early_half": lab.slope(e[early], "drift20", "z", realized="b"),
        "late_half": lab.slope(e[~early], "drift20", "z", realized="b"),
        "size_control": lab.slope(e, "drift20", "z", realized="b", controls=["log_revenue_q"]),
        "within_month": lab.slope(e, "drift20", "z", realized="b", fe="M"),
        "market_adjusted": lab.slope(e, "drift20_mkt", "z", realized="b"),
        "past_year_control": lab.slope(e, "drift20", "z", realized="b", controls=["past_year"]),
        "z_last_90_days": lab.slope(e, "drift20", "z90", realized="b"),
        "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
    }
    return {"primary": primary, "secondary": secondary}
