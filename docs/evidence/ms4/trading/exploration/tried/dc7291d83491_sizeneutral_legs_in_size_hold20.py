"""Company-days sorted on the fold-aware z of p inside their size tercile, long the top third and short the bottom, held 20 sessions."""
import numpy as np
import pandas as pd

NAME = "sizeneutral_legs_in_size_hold20"
FAMILY = "size_neutral"
KIND = "alpha"
SEEN = ""
PARENT = "sizeneutral_event_z_drift20"
DESCRIPTION = """
Why it should work, and the sign written down before the first run: POSITIVE alpha. Investors take weeks to judge how credible
a company's new guidance is, so the companies whose claims the model rates most likely to be met should outperform, over the
month after the filing, those rated least likely. A plain sort on p is long large companies (large companies get a higher p in
every family); here the sort is made inside a size group, so each leg holds about as many small, middle and large companies.
On T0 facts alone the legs still differ in size inside a tercile (mean log revenue of the long leg about 0.5 above the short
leg's, against 1.7 for the plain sort): the SMB loading of the alpha says what is left.

Unit: one company-day of issue (`lab.events()`), one position per company-day.
Size group (a T0 fact): the rank of the company-day's `log_revenue_q` among the company-days with a strictly earlier t0 date of
the last 365 days (at least 50); S at or below 1/3, M at or below 2/3, L above. No size group, no position.
Score `zff`: for each claim, p as a z-score against the earlier claims of the same family and issue year (at least 30); the
company-day's score is the mean over its claims that have one. Nothing is fitted.
Legs: long when `zff` is above the 2/3 quantile of the `zff` of the earlier company-days of the same size group, short when at
or below their 1/3 quantile (`pit_legs`, by size group, at least 100 earlier company-days in the group).
Position: entered at the close of the company-day's `entry_day` (the latest entry day of its claims), held for the next 20
sessions. The resolving release of a claim falls inside these 20 sessions for about 2% of the claims.
Primary: the gross alpha a year of long minus short on the three factors plus momentum (`lab.long_short`, default factors and
minimum of positions). Only the sessions on which each leg holds at least 10 positions count: about half of the sessions, those
between earnings seasons, are left out as thin, and the alpha is the alpha of the sessions counted.
Secondary (the same calls whatever the data): the primary on the earlier and the later half (`lab.early`); the same portfolio's
alpha on the five factors plus momentum; the alpha of the sort that is NOT size-neutral (legs from the earlier `zff` of all
company-days), for its SMB loading; the alpha of the pooled sort on `zsn`, the mean z of p within family, issue year and size
group (a repeat of the secondary of the parent strategy, here for its factor loadings); and three slopes of the abnormal return
of sessions 1 to 20 after the entry close (`ff3b`, realised on session 20) on `zff` standardised against the earlier company-days
of its size group: plain, within the month of the outcome (fe="M"), and with a control for the stock's market-adjusted return of
sessions -250 to -30.
The row set is conditional on later resolution (rule 8); no count is used as a signal.
"""


def prepare(lab):
    c, e = lab.claims, lab.events()
    rank = lab.pit_standardize(e, "log_revenue_q", kind="rank", min_history=50, lookback_days=365)
    e["sg"] = np.where(rank.isna(), "none", np.where(rank <= 1 / 3, "S", np.where(rank <= 2 / 3, "M", "L")))
    sg_of = dict(zip(zip(e.cik, e.t0_date), e.sg))
    c["sg"] = [sg_of.get(k, "none") for k in zip(c.cik, c.t0_date)]
    c["fold"] = c.t0_date.dt.year
    c["z_ff"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    sized = c[c.sg != "none"]
    z_sn = lab.pit_standardize(sized, "p", by=["family", "fold", "sg"], kind="z", min_history=30)
    c["z_sn"] = z_sn.reindex(c.index)
    means = c.groupby(["cik", "t0_date"])[["z_ff", "z_sn"]].mean()
    zff_of, zsn_of = dict(zip(means.index, means.z_ff)), dict(zip(means.index, means.z_sn))
    e["zff"] = [zff_of.get(k, np.nan) for k in zip(e.cik, e.t0_date)]
    e["zsn"] = [zsn_of.get(k, np.nan) for k in zip(e.cik, e.t0_date)]
    return c, e


def labels(leg, index):
    return pd.Series([v if v in ("long", "short") else None for v in leg.reindex(index)], index=index, dtype=object)


def run(lab):
    c, e = prepare(lab)
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past_year"] = lab.cars(e, "pa", "pb", model="market")
    sized = e[e.sg != "none"]
    e["leg"] = labels(lab.pit_legs(sized, "zff", by=["sg"], min_history=100), e.index)
    e["leg_plain"] = labels(lab.pit_legs(e, "zff", min_history=100), e.index)
    e["leg_zsn"] = labels(lab.pit_legs(e, "zsn", min_history=100), e.index)
    e["z_in_sg"] = lab.pit_standardize(sized, "zff", by=["sg"], kind="z", min_history=100).reindex(e.index)
    early = lab.early(e)
    primary = lab.long_short(e, "leg", entry="entry_day", last="b")
    pos, counts = lab.positions(e, "leg", entry="entry_day", last="b")
    daily = lab.daily(pos)
    return {
        "primary": primary,
        "secondary": {
            "early_half": lab.long_short(e[early], "leg", entry="entry_day", last="b"),
            "late_half": lab.long_short(e[~early], "leg", entry="entry_day", last="b"),
            "five_factors": lab.alpha_of(daily, cost_bps=0.0, factors="ff5_mom"),
            "not_size_neutral": lab.long_short(e, "leg_plain", entry="entry_day", last="b"),
            "zsn_pooled_legs": lab.long_short(e, "leg_zsn", entry="entry_day", last="b"),
            "slope_in_size_group": lab.slope(e, "drift", "z_in_sg", realized="b"),
            "slope_within_month": lab.slope(e, "drift", "z_in_sg", realized="b", fe="M"),
            "slope_past_year_control": lab.slope(e, "drift", "z_in_sg", realized="b", controls=["past_year"]),
        },
    }
