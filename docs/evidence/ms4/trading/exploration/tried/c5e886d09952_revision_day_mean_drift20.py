"""Company-day revision: the mean within-family z of p minus that of the company's previous company-day; 20-session drift."""
import pandas as pd

NAME = "revision_day_mean_drift20"
FAMILY = "revision"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (a row of lab.events()). z: each claim's probability p as a z-score against the claims of its
family with a strictly earlier t0 (at least 50). z_day: the mean z of the company's claims of the day. Signal dz: z_day minus
the z_day of the company's previous company-day, the most recent strictly earlier t0_date on which the company has a claim
with a z. The first company-day of a company has no signal and is left out by the slope (about 92% of the search company-days
have one). Which day is the previous one, and which claims enter a day's mean, depend on the company's rows (rule 8: a claim
is a row only if it was later resolved); the number of rows is never a value of the signal. Nothing is fitted.
Outcome: the three-factor abnormal return of the 20 sessions after the close of the event's entry day (sessions +1 to +20; the
entry day is the latest entry day among the day's claims). The window leaves the release out for most claims (the guide: the
release falls inside it for about 2% of the claims). Primary: the slope of that return on dz, per standard deviation, errors
clustered by company, realised on the window's last day.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the control z_day (the revision
next to the level); on the market-adjusted return of the same window; and a long-short alpha: long the company-days whose dz
is above the 2/3 quantile of the dz of earlier company-days, short those at or below the 1/3 quantile (at least 100), one
position per company-day held from the close of its entry day for 20 sessions. Sessions on which a leg holds fewer than 10
positions (many sessions between earnings seasons) are left out of that alpha.
"""

# Why it could work: the model's view of a company's guidance, taken over everything it issued that day, has moved against the
# last day the company guided. That move is public only to somebody who scores every claim of both days; investors who react
# to the headline (raised, cut, reiterated) may price it slowly, which gives a drift in the direction of the revision. If the
# move is in the price at the entry close, or is only a change in the mix of what was guided, the slope is zero.


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    day = c.groupby(["cik", "t0_date"]).z.mean().dropna()      # sorted by company, then by t0_date
    prev = day.groupby(level="cik").shift(1)
    e = lab.events()
    eidx = pd.MultiIndex.from_arrays([e.cik, e.t0_date])
    e["z_day"] = day.reindex(eidx).values
    e["dz"] = e.z_day - prev.reindex(eidx).values
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift20"] = lab.cars(e, "a", "b", name="drift20")
    e["drift20_mkt"] = lab.cars(e, "a", "b", model="market", name="drift20_mkt")
    e["leg"] = lab.pit_legs(e, "dz", min_history=100)
    early = lab.early(e)
    return {
        "primary": lab.slope(e, "drift20", "dz", realized="b"),
        "secondary": {
            "early_half": lab.slope(e[early], "drift20", "dz", realized="b"),
            "late_half": lab.slope(e[~early], "drift20", "dz", realized="b"),
            "size_control": lab.slope(e, "drift20", "dz", realized="b", controls=["log_revenue_q"]),
            "level_control": lab.slope(e, "drift20", "dz", realized="b", controls=["z_day"]),
            "market_adjusted": lab.slope(e, "drift20_mkt", "dz", realized="b"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
