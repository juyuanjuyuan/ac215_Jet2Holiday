"""Investor attention: does the market's first reaction to a guidance filing continue more when the day was crowded?"""
import pandas as pd

NAME = "attention_crowded_reaction"
FAMILY = "attention"
KIND = "slope"
SEEN = ""
PARENT = "attention_crowded_drift"
DESCRIPTION = """
The news here is the market's own first reaction, not p (no probability column is used).
Unit: one company-day of issue (`lab.events()`), dated and entered on its entry day (`t0="entry_day"`, the latest entry day
of its claims): the signal is complete at that close.
Signal: rk x crowded. The first reaction is the three-factor abnormal return (`ff3`) from the first session that closes after
the first filing of the company-day (its `t0_date` when the earliest `t0_at` is before 16:00, else the entry day) to the entry
day: one session for 82% of the company-days, two for a filing during trading hours or a second filing after the close. rk is
its rank among the first reactions of the company-days entered in the 365 days before (strictly earlier entry days, at least
100 of them), minus 0.5; a rank because announcement returns have heavy tails. crowded: count the other companies of the lab
that have a company-day with the same entry day (their filings were accepted before that session opened); crowded = 1 when
that count is above the median of the counts of the company-days entered in the 365 days before (rank above 0.5, at least 100
of them), else 0. The flag is the one of `attention_crowded_drift`, fixed before any run; it is the primary flag of this file
because Hirshleifer, Lim and Teoh (2009) is a result about exactly this: the first reaction and the drift after it.
RULE 8: the flag is a count of rows and is essential here (it is the hypothesis). A company-day is a row only if one of its
claims was later resolved, so the count carries that later information, and it measures crowding inside this universe of 299
companies only, not in the market.
Outcome: the abnormal return of sessions 1 to 20 after the entry day, betas-only three-factor model (`ff3b`), realised on
session 20. The window leaves the release out (it falls inside for about 2% of the claims) and the signal uses returns, so
SEEN is empty.
Primary: the slope of that return on rk x crowded with both main effects (rk, crowded) as controls, clustered by company: the
difference between the continuation of the first reaction on crowded days and on quiet days, per standard deviation of the
product.
Expected sign, written before the first run: POSITIVE. Why: when many companies report at once, each filing gets less
attention, the first reaction is a smaller part of the full response and the rest arrives as drift in the same direction
(Hirshleifer, Lim and Teoh 2009).
Secondary: the same slope on the earlier and on the later half (`lab.early` on the entry day), with the size control, within
the month of the outcome (`fe="M"`), on the market-adjusted return of the same window, with the stock's market-adjusted return
of sessions -250 to -30 as a control; the plain slope on rk on all days, on crowded days alone and on quiet days alone; an
alpha: on crowded days only, long the company-days whose first reaction is above the 2/3 quantile of the first reactions of
the 365 days before, short those at or below the 1/3 quantile (at least 100 earlier), held for the 20 sessions after the entry
day (sessions between earnings seasons are left out as thin); and the same interaction with the two other flags of the family:
after (the first filing of the company-day was accepted at 16:00 Eastern or later) and friday (`t0_date` is a Friday).
"""


def run(lab):
    c = lab.claims
    g = c.groupby(["cik", "t0_date"]).agg(first_at=("t0_at", "min")).reset_index()
    ev = lab.events().merge(g, on=["cik", "t0_date"], how="left")
    s0 = lab.shift(ev.t0_date, 0)                   # the first session on or after the date of the filing
    ev["ra"] = s0.where((ev.first_at.dt.hour < 16) & (s0 <= ev.entry_day), ev.entry_day)
    ev["react"] = lab.cars(ev, "ra", "entry_day", model="ff3")      # known at the entry close: the signal
    ev["rk"] = lab.pit_standardize(ev, "react", kind="rank", min_history=100, lookback_days=365, t0="entry_day") - 0.5
    ev["crowd"] = ev.groupby("entry_day").cik.transform("nunique") - 1          # other companies with the same entry day
    ev["crank"] = lab.pit_standardize(ev, "crowd", kind="rank", min_history=100, lookback_days=365, t0="entry_day")
    ev["flag"] = (ev.crank > 0.5).astype(float).where(ev.crank.notna())
    ev["x"] = ev.rk * ev.flag
    ev["after"] = (ev.first_at.dt.hour >= 16).astype(float)
    ev["x_after"] = ev.rk * ev.after
    ev["friday"] = (ev.t0_date.dt.dayofweek == 4).astype(float)
    ev["x_friday"] = ev.rk * ev.friday
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", model="ff3b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["pa"], ev["pb"] = lab.shift(ev.entry_day, -250), lab.shift(ev.entry_day, -30)
    ev["past"] = lab.cars(ev, "pa", "pb", model="market")       # known at the entry close: a control
    legs = lab.pit_legs(ev, "react", min_history=100, lookback_days=365, t0="entry_day")
    ev["leg"] = pd.Series([s if f == 1 else None for s, f in zip(legs, ev.flag)], index=ev.index, dtype=object)
    main = ["rk", "flag"]
    early = lab.early(ev, t0="entry_day")
    return {
        "primary": lab.slope(ev, "drift", "x", realized="b", controls=main, t0="entry_day"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "x", realized="b", controls=main, t0="entry_day"),
            "late_half": lab.slope(ev[~early], "drift", "x", realized="b", controls=main, t0="entry_day"),
            "size_control": lab.slope(ev, "drift", "x", realized="b", controls=main + ["log_revenue_q"], t0="entry_day"),
            "within_month": lab.slope(ev, "drift", "x", realized="b", controls=main, fe="M", t0="entry_day"),
            "market_adjusted": lab.slope(ev, "drift_mkt", "x", realized="b", controls=main, t0="entry_day"),
            "past_year_control": lab.slope(ev, "drift", "x", realized="b", controls=main + ["past"], t0="entry_day"),
            "reaction_all_days": lab.slope(ev, "drift", "rk", realized="b", t0="entry_day"),
            "reaction_on_flagged_days": lab.slope(ev[ev.flag == 1], "drift", "rk", realized="b", t0="entry_day"),
            "reaction_on_other_days": lab.slope(ev[ev.flag == 0], "drift", "rk", realized="b", t0="entry_day"),
            "long_short_flagged_20": lab.long_short(ev, "leg", entry="entry_day", last="b", t0="entry_day"),
            "after_flag": lab.slope(ev, "drift", "x_after", realized="b", controls=["rk", "after"], t0="entry_day"),
            "friday_flag": lab.slope(ev, "drift", "x_friday", realized="b", controls=["rk", "friday"], t0="entry_day"),
        },
    }
