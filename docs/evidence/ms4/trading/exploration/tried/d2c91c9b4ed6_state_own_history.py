"""Company state against the company's own past year of states: is its open guidance a stretch by its own standards?"""
import pandas as pd

NAME = "state_own_history"
FAMILY = "company_state"
KIND = "alpha"
SEEN = ""
PARENT = "state_monthly_release"
DESCRIPTION = """
Unit: one company on one formation day. Formation days are the month-end sessions (a session whose next session lies in another
month, read from the lab's calendar), from the first entry day of any claim on.

State: each claim's probability p (M4-15's kept model) is turned into a z-score against the claims of its own family with a
strictly earlier t0 (lab.pit_standardize, by family, at least 50 earlier claims). At a formation day d a claim is KNOWN when its
event_entry_day is on or before d and OPEN when its period_end plus 31 calendar days is on or after d (both are T0 columns; no
release day is used; the 31 days keep a claim in the state until about its release, as in state_monthly_release). The company's
score is the plain mean of z over its known and open claims, and score_xs is that score minus the mean score of the companies of
the same formation day. A company without a known and open claim has no row that month; claims without a period_end (about 18%,
almost all non-numeric) or without a z are never in a score.

Signal: `rel` = score_xs minus the mean of the same company's score_xs on its earlier formation days of the last 365 days
(lab.pit_standardize on the company-month rows, by company, kind demean, at least 6 earlier months, t0 = the formation day). The
year is one full cycle of guidance, so that the seasonal mix of full-year and quarterly claims averages out; six months are two
quarters of guidance. A company-month with fewer than six earlier months in the last year has no signal.

Legs: within one formation day, long the companies whose rel is above the 2/3 quantile of that day's rel, short those at or
below the 1/3 quantile. A position is entered at the close of the formation day and held to the close of the next formation day;
a company that stays in its leg is rolled without cost (the lab merges it).

Primary: the gross alpha a year of that long-short portfolio (lab.long_short, default factors and minimum of positions).

Secondary: (a) the slope of the company's three-factor abnormal return over the next month (the sessions after the formation
day through the next formation day, about 21) on rel, clustered by company; (b) the same with the control log_revenue_q (the
value of the company's latest known open claim); (c) the same with the market-adjusted return; (d) the alpha and the slope on
the two halves of lab.early.

Rule 8 applies in full. A claim is a row only if it was later resolved, so the set of open claims of a company, whether the
company has a row in a month at all, and the months that make up its own history carry later information: withdrawn and
never-resolved guidance is missing from every score, and an open claim of the search is one that will be resolved by 2024. Both
legs are drawn from the same conditional set of companies. The positions are rolled from month to month and hold the releases
of most claims in the score. SEEN is empty: the signal is the company's state against its own earlier rows, which no seen result
used.
"""

# Why it could work. The level of the state is a lasting trait of a company (across companies, one month's score correlates
# 0.94 with the next month's): investors know from its reputation that a large, steady company usually meets its guidance,
# and the level showed no alpha. What they may miss is a company whose present open guidance is a stretch by its own
# standards: they anchor on the reputation and see late that this year's promises are harder than usual. Who is slow:
# investors who judge guidance by who gives it and not by how this guidance compares with what the company gave before.

GRACE_DAYS = 31  # a claim is open while period_end + GRACE_DAYS is on or after the formation day
OWN_DAYS = 365  # the company's own history: its formation days of the last year
OWN_MIN_MONTHS = 6


def month_ends(lab, first):
    """The month-end sessions from `first` on, a few of them past the lab's end (so that the last one has a next one)."""
    sess = pd.Series(lab.cal.between(first, lab.end + pd.Timedelta(days=150)))
    month = sess.dt.month
    return list(sess[(month != month.shift(-1)) & month.shift(-1).notna()])


def state_rows(lab, k, days):
    """One row per company and formation day (each with the next one), with the score and score_xs."""
    grace = pd.Timedelta(days=GRACE_DAYS)
    parts = []
    for d, nxt in zip(days[:-1], days[1:]):
        if d > lab.end:
            break
        live = k[(k.event_entry_day <= d) & (k.period_end + grace >= d)].sort_values(["t0_date", "claim_id"])
        g = live.groupby("cik").agg(score=("z", "mean"), log_revenue_q=("log_revenue_q", "last")).reset_index()
        g["fday"], g["next_fday"] = d, nxt
        g["score_xs"] = g.score - g.score.mean()
        g["id"] = g.cik.astype(str) + "_m_" + str(d.date())
        parts.append(g)
    m = pd.concat(parts, ignore_index=True)
    m["a"] = lab.shift(m.fday, 1)
    return m


def day_terciles(m, col):
    """Per formation day: long above the 2/3 quantile of that day's `col`, short at or below the 1/3 quantile."""
    lo = m.groupby("fday")[col].transform(lambda s: s.quantile(1 / 3))
    hi = m.groupby("fday")[col].transform(lambda s: s.quantile(2 / 3))
    leg = pd.Series(None, index=m.index, dtype=object)
    leg[m[col] > hi] = "long"
    leg[m[col] <= lo] = "short"
    return leg


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    k = c[c.z.notna() & c.period_end.notna()]
    k = k[["claim_id", "cik", "t0_date", "event_entry_day", "period_end", "z", "log_revenue_q"]]
    days = month_ends(lab, c.event_entry_day.min())

    m = state_rows(lab, k, days)
    m["rel"] = lab.pit_standardize(m, "score_xs", by="cik", kind="demean", min_history=OWN_MIN_MONTHS,
                                   lookback_days=OWN_DAYS, t0="fday")
    m["leg"] = day_terciles(m, "rel")
    m["nextm"] = lab.cars(m, "a", "next_fday", name="nextm")
    m["nextm_mkt"] = lab.cars(m, "a", "next_fday", model="market", name="nextm_mkt")

    early = lab.early(m, t0="fday")
    held = {"entry": "fday", "last": "next_fday", "id": "id", "t0": "fday"}
    dated = {"realized": "next_fday", "id": "id", "t0": "fday"}
    primary = lab.long_short(m, "leg", **held)
    secondary = {
        "slope_next_month": lab.slope(m, "nextm", "rel", **dated),
        "slope_next_month_size": lab.slope(m, "nextm", "rel", controls=["log_revenue_q"], **dated),
        "slope_next_month_market_adjusted": lab.slope(m, "nextm_mkt", "rel", **dated),
        "alpha_early_half": lab.long_short(m[early], "leg", **held),
        "alpha_late_half": lab.long_short(m[~early], "leg", **held),
        "slope_early_half": lab.slope(m[early], "nextm", "rel", **dated),
        "slope_late_half": lab.slope(m[~early], "nextm", "rel", **dated),
    }
    return {"primary": primary, "secondary": secondary}
