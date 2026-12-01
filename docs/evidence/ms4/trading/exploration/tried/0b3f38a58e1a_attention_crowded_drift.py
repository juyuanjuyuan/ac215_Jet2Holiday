"""Investor attention: does the 20-session drift after guidance follow the probability more on a day crowded with other companies' guidance?"""
import pandas as pd

NAME = "attention_crowded_drift"
FAMILY = "attention"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (`lab.events()`), entered at the close of its entry day (the latest entry day of its claims)
and dated on that day (`t0="entry_day"`), because the flag is complete only then.
Signal: zbar x crowded. zbar is the mean, over the claims of the company-day, of each claim's p as a z-score against the
earlier claims of its own family and issue year (strictly earlier t0, at least 30 of them; company-days with no such claim are
left out). crowded: count the other companies of the lab that have a company-day with the same entry day (their filings were
accepted before that session opened, so the count is public at the entry close); crowded = 1 when that count is above the
median of the counts of the company-days entered in the 365 days before (rank against strictly earlier entry days above 0.5,
at least 100 of them), else 0. Fixed before any run: Hirshleifer, Lim and Teoh (2009) count the announcements of the same day,
and the same first trading session is what the filings compete in; a count over a week would move little within a month.
RULE 8: the flag is a count of rows and is essential here (it is the hypothesis). A company-day is a row only if one of its
claims was later resolved, so the count carries that later information, and it measures crowding inside this universe of 299
companies only, not in the market. The median count is 11 other companies.
Outcome: the abnormal return of sessions 1 to 20 after the entry close, betas-only three-factor model (`ff3b`), realised on
session 20. The window leaves the release out (it falls inside for about 2% of the claims), so SEEN is empty.
Primary: the slope of that return on zbar x crowded with both main effects (zbar, crowded) as controls, clustered by company:
the difference between the slope on crowded days and the slope on quiet days, per standard deviation of the product.
Expected sign, written before the first run: POSITIVE. Why: on a day with many announcements each gets less attention
(Hirshleifer, Lim and Teoh 2009: a weaker first reaction and more drift); if what p knows about the guidance is absorbed more
slowly then, more of it is left for the next weeks.
Secondary: the same slope on the earlier and on the later half (`lab.early` on the entry day), with the size control, within
the month of the outcome (`fe="M"`: crowded days are the peak weeks of the earnings season, so their outcomes bunch), on the
market-adjusted return of the same window, with the stock's market-adjusted return of sessions -250 to -30 as a control; the
plain slope on zbar on crowded days alone and on quiet days alone; and an alpha: on crowded days only, long the company-days
whose zbar is above the 2/3 quantile of the earlier company-days' zbar, short those at or below the 1/3 quantile (at least 100
earlier), held for the 20 sessions after the entry close (sessions between earnings seasons are left out as thin).
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    g = c.groupby(["cik", "t0_date"]).agg(zbar=("z", "mean")).reset_index()
    ev = lab.events().merge(g, on=["cik", "t0_date"], how="left")
    ev["crowd"] = ev.groupby("entry_day").cik.transform("nunique") - 1          # other companies with the same entry day
    ev["crank"] = lab.pit_standardize(ev, "crowd", kind="rank", min_history=100, lookback_days=365, t0="entry_day")
    ev["flag"] = (ev.crank > 0.5).astype(float).where(ev.crank.notna())
    ev["x"] = ev.zbar * ev.flag
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", model="ff3b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["pa"], ev["pb"] = lab.shift(ev.entry_day, -250), lab.shift(ev.entry_day, -30)
    ev["past"] = lab.cars(ev, "pa", "pb", model="market")       # known at the entry close: a control
    legs = lab.pit_legs(ev, "zbar", min_history=100, t0="entry_day")
    ev["leg"] = pd.Series([s if f == 1 else None for s, f in zip(legs, ev.flag)], index=ev.index, dtype=object)
    main = ["zbar", "flag"]
    early = lab.early(ev, t0="entry_day")
    return {
        "primary": lab.slope(ev, "drift", "x", controls=main, realized="b", t0="entry_day"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "x", controls=main, realized="b", t0="entry_day"),
            "late_half": lab.slope(ev[~early], "drift", "x", controls=main, realized="b", t0="entry_day"),
            "size_control": lab.slope(ev, "drift", "x", controls=main + ["log_revenue_q"], realized="b", t0="entry_day"),
            "within_month": lab.slope(ev, "drift", "x", controls=main, fe="M", realized="b", t0="entry_day"),
            "market_adjusted": lab.slope(ev, "drift_mkt", "x", controls=main, realized="b", t0="entry_day"),
            "past_year_control": lab.slope(ev, "drift", "x", controls=main + ["past"], realized="b", t0="entry_day"),
            "z_on_flagged_days": lab.slope(ev[ev.flag == 1], "drift", "zbar", realized="b", t0="entry_day"),
            "z_on_other_days": lab.slope(ev[ev.flag == 0], "drift", "zbar", realized="b", t0="entry_day"),
            "long_short_flagged_20": lab.long_short(ev, "leg", entry="entry_day", last="b", t0="entry_day"),
        },
    }
