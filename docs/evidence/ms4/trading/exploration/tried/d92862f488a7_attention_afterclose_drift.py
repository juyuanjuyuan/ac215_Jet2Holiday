"""Investor attention: does the 20-session drift after guidance follow the probability more when the filing came after the close?"""
import pandas as pd

NAME = "attention_afterclose_drift"
FAMILY = "attention"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (`lab.events()`), entered at the close of its entry day (the latest entry day of its claims).
Signal: zbar x after. zbar is the mean, over the claims of the company-day, of each claim's p as a z-score against the earlier
claims of its own family and issue year (strictly earlier t0, at least 30 of them; company-days with no such claim are left
out). after = 1 when the first filing of the company-day was accepted by EDGAR at 16:00 Eastern or later (the hour of the
earliest `t0_at` among its claims is 16 or more), else 0 (before the open or during the session). The definition was fixed
before any run: the news is public with the first filing of the day, and a later filing of the same day repeats it. 57% of the
company-days are after the close.
Outcome: the abnormal return of sessions 1 to 20 after the entry close, betas-only three-factor model (`ff3b`), realised on
session 20. The window leaves the release out (it falls inside for about 2% of the claims), so SEEN is empty.
Primary: the slope of that return on zbar x after with both main effects (zbar, after) as controls, clustered by company: the
difference between the slope on after-close days and the slope on the other days, per standard deviation of the product.
Expected sign, written before the first run: POSITIVE. Why: deHaan, Shevlin and Thornock (2015) measure less attention to
announcements made after trading hours; if what p knows about the guidance is absorbed more slowly then, the part left for the
next weeks is larger. Against it: a filing after the close has a night and a full session before the entry close, a filing
before the open only the session, so the sign could as well be the other one; the assignment fixes after-close as the
low-attention side and I keep that.
Secondary: the same slope on the earlier and on the later half (`lab.early`), with the size control, within the month of the
outcome (`fe="M"`), on the market-adjusted return of the same window, with the stock's market-adjusted return of sessions -250
to -30 as a control; the plain slope on zbar on after-close days alone and on the other days alone; and an alpha: on
after-close days only, long the company-days whose zbar is above the 2/3 quantile of the earlier company-days' zbar, short
those at or below the 1/3 quantile (at least 100 earlier), held for the 20 sessions after the entry close (sessions between
earnings seasons are left out as thin).
The first filing of a day is the first among the claims that are rows, and a claim is a row only if it was later resolved.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    g = c.groupby(["cik", "t0_date"]).agg(zbar=("z", "mean"), first_at=("t0_at", "min")).reset_index()
    ev = lab.events().merge(g, on=["cik", "t0_date"], how="left")
    ev["flag"] = (ev.first_at.dt.hour >= 16).astype(float)
    ev["x"] = ev.zbar * ev.flag
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", model="ff3b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["pa"], ev["pb"] = lab.shift(ev.entry_day, -250), lab.shift(ev.entry_day, -30)
    ev["past"] = lab.cars(ev, "pa", "pb", model="market")       # known at the entry close: a control
    legs = lab.pit_legs(ev, "zbar", min_history=100)
    ev["leg"] = pd.Series([s if f == 1 else None for s, f in zip(legs, ev.flag)], index=ev.index, dtype=object)
    main = ["zbar", "flag"]
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift", "x", realized="b", controls=main),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "x", realized="b", controls=main),
            "late_half": lab.slope(ev[~early], "drift", "x", realized="b", controls=main),
            "size_control": lab.slope(ev, "drift", "x", realized="b", controls=main + ["log_revenue_q"]),
            "within_month": lab.slope(ev, "drift", "x", realized="b", controls=main, fe="M"),
            "market_adjusted": lab.slope(ev, "drift_mkt", "x", realized="b", controls=main),
            "past_year_control": lab.slope(ev, "drift", "x", realized="b", controls=main + ["past"]),
            "z_on_flagged_days": lab.slope(ev[ev.flag == 1], "drift", "zbar", realized="b"),
            "z_on_other_days": lab.slope(ev[ev.flag == 0], "drift", "zbar", realized="b"),
            "long_short_flagged_20": lab.long_short(ev, "leg", entry="entry_day", last="b"),
        },
    }
