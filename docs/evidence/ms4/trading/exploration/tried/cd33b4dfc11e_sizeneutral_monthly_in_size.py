"""Monthly portfolio: companies sorted on the fold-aware z of their latest guidance inside size terciles of the month's cross-section."""
import numpy as np
import pandas as pd

NAME = "sizeneutral_monthly_in_size"
FAMILY = "size_neutral"
KIND = "alpha"
SEEN = (
    "V6b of the trading test (the Test 1 slope and the Test 2 alpha of p within family): the same probabilities sorted inside "
    "size groups; the monthly positions hold the releases, and two secondaries are the release slope and the hold to the release"
)
PARENT = "sizeneutral_legs_in_size_hold20"
DESCRIPTION = """
Why it should work, and the sign written down before the first run: POSITIVE alpha. Investors are slow to judge how credible a
company's guidance is, so the companies whose latest claims the model rates most likely to be met should outperform those rated
least likely, among companies of the same size. The portfolio is formed on a schedule so that every session counts (a 20-session
hold after each filing leaves out about half of the sessions as thin).

Unit: one company and formation day. Formation days: the last session of each calendar month.
Score `zff` of a company-day of issue: for each claim, p as a z-score against the earlier claims of the same family and issue
year (at least 30); the mean over the company-day's claims that have one. Nothing is fitted.
Cross-section of a formation day f: every company with a company-day whose entry day (the latest entry day of its claims) is on
or before f and after the session 63 sessions before f, with a score and a `log_revenue_q`; the company's latest such
company-day gives its score and its size. Only what is public at the close of f is used.
Legs: the cross-section is cut into three size groups at the 1/3 and 2/3 ranks of its own `log_revenue_q`; inside each size
group a company is long when the rank of its score is above 2/3 and short when at or below 1/3.
Position: entered at the close of f, held to the close of the next formation day; a company that stays in the same leg is one
position (the lab merges it, no cost at the roll). The positions hold the resolving releases of the claims: with a signal of
probability columns sorted inside size groups this is the seen V6b with a size control, hence SEEN.
Primary: the gross alpha a year of long minus short on the three factors plus momentum (`lab.long_short`, default factors and
minimum of positions).
Secondary (the same calls whatever the data): the primary on the formation days of the earlier and of the later half
(`lab.early`); the slope, within the month, of the abnormal return from the session after f to the next formation day (`ff3b`) on
the score standardised inside the formation day's size group; and, as the comparison with the reference line, at claim level:
the slope of the release return `car` on the z of p within family, issue year and size tercile (size tercile: the rank of the
company-day's `log_revenue_q` among the company-days of the 365 days before, at least 50), the same slope within the month of
the release, and the alpha of legs sorted on the fold-aware z of p inside the size tercile (above the 2/3 quantile, at or below
the 1/3 quantile of the earlier claims of the size tercile, at least 100), each claim held from its entry close to day +2 of its
release.
The row set is conditional on later resolution (rule 8): a company is in a cross-section only if a claim of its latest filing
was later resolved. No count is used as a signal.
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
    c["leg_release"] = labels(lab.pit_legs(sized, "z_ff", by=["sg"], min_history=100), c.index)
    means = c.groupby(["cik", "t0_date"])[["z_ff"]].mean()
    zff_of = dict(zip(means.index, means.z_ff))
    e["zff"] = [zff_of.get(k, np.nan) for k in zip(e.cik, e.t0_date)]
    return c, e


def labels(leg, index):
    return pd.Series([v if v in ("long", "short") else None for v in leg.reindex(index)], index=index, dtype=object)


def monthly(lab, e):
    ses = pd.Series(lab.cal.between(e.entry_day.min(), lab.end + pd.Timedelta(days=45)))
    nxt = lab.shift(ses, 1)
    ends = ses[(nxt.dt.month != ses.dt.month).values].reset_index(drop=True)
    known = e[e.zff.notna() & e.log_revenue_q.notna()]
    parts = []
    for k, (f, nf) in enumerate(zip(ends[:-1], ends[1:])):
        back = lab.cal.shift(f, -63)
        x = known[(known.entry_day <= f) & (known.entry_day > back)]
        x = x.sort_values(["cik", "entry_day"]).groupby("cik").tail(1)
        x = x[["cik", "zff", "log_revenue_q"]].copy()
        size_pct = x.log_revenue_q.rank(pct=True)
        x["sz"] = np.where(size_pct <= 1 / 3, 0, np.where(size_pct <= 2 / 3, 1, 2))
        pct = x.groupby("sz").zff.rank(pct=True)
        x["leg"] = pd.Series(["long" if v > 2 / 3 else "short" if v <= 1 / 3 else None for v in pct], index=x.index, dtype=object)
        x["zcs"] = (x.zff - x.groupby("sz").zff.transform("mean")) / x.groupby("sz").zff.transform("std")
        x["f"], x["nf"] = f, nf
        x["mid"] = x.cik.astype(str) + "@" + str(k)
        parts.append(x)
    m = pd.concat(parts, ignore_index=True)
    m = m[m.f <= lab.end].reset_index(drop=True)
    m["f"], m["nf"] = m.f.astype(e.entry_day.dtype), m.nf.astype(e.entry_day.dtype)
    m["leg"] = pd.Series([v if v in ("long", "short") else None for v in m.leg], index=m.index, dtype=object)
    return m


def run(lab):
    c, e = prepare(lab)
    m = monthly(lab, e)
    m["fa"] = lab.shift(m.f, 1)
    m["next_month"] = lab.cars(m, "fa", "nf", model="ff3b", name="next_month")
    early = lab.early(m, t0="f")
    return {
        "primary": lab.long_short(m, "leg", entry="f", last="nf", id="mid", t0="f"),
        "secondary": {
            "early_half": lab.long_short(m[early], "leg", entry="f", last="nf", id="mid", t0="f"),
            "late_half": lab.long_short(m[~early], "leg", entry="f", last="nf", id="mid", t0="f"),
            "monthly_slope_within_month": lab.slope(m, "next_month", "zcs", realized="nf", id="mid", t0="f", fe="M"),
            "release_slope": lab.slope(c, "car", "z_sn", realized="day2"),
            "release_slope_within_month": lab.slope(c, "car", "z_sn", realized="day2", fe="M"),
            "release_legs_in_size": lab.long_short(c, "leg_release"),
        },
    }
