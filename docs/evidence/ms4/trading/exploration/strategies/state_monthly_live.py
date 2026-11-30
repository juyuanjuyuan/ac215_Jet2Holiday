"""Company state: at each month end, companies sorted on the mean within-family z of p over their live claims; held a month."""
import pandas as pd

NAME = "state_monthly_live"
FAMILY = "company_state"
KIND = "alpha"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company on one formation day. Formation days are the month-end sessions (a session whose next session lies in another
month, read from the lab's calendar), from the first entry day of any claim on.

Score: each claim's probability p (M4-15's kept model) is turned into a z-score against the claims of its own family with a
strictly earlier t0 (lab.pit_standardize, by family, at least 50 earlier claims). At a formation day d a claim is KNOWN when its
event_entry_day is on or before d and LIVE when its period_end is on or after d (both are T0 columns; no release day is used).
The company's score is the plain mean of z over its known and live claims; a company without one has no row that month. Claims
without a period_end (about 18% of the claims, almost all non-numeric) or without a z are never in a score. `score_xs` is the
score minus the mean score of the companies of the same formation day (public at its close).

Legs: within one formation day, long the companies whose score is above the 2/3 quantile of that day's scores, short those at or
below the 1/3 quantile. A position is entered at the close of the formation day and held to the close of the next formation day;
a company that stays in its leg is rolled without cost (the lab merges it).

Primary: the gross alpha a year of that long-short portfolio (lab.long_short, default factors and minimum of positions).

Secondary: (a) the slope of the company's three-factor abnormal return over the next month (the sessions after the formation
day through the next formation day, about 21) on score_xs, clustered by company; (b) the same with the control log_revenue_q
(the value of the company's latest known live claim); (c) the same with the market-adjusted return; (d) the alpha and the slope
on the two halves of lab.early; (e) a quarterly schedule: the same score and legs on the formation days of March, June,
September and December only, held to the next of them, with its alpha and the slope of the next quarter's abnormal return.
The quarterly schedule is argued, not searched: nine in ten period ends fall on a calendar quarter end, so on those days the
claims about the period that just closed are all still live, and the releases that resolve them fall inside the three months
that follow.

Rule 8 applies in full. A claim is a row only if it was later resolved, so the set of live claims of a company, and whether the
company has a row in a month at all, carry later information: withdrawn and never-resolved guidance is missing from every
score, and an open claim of the search is one that will be resolved by 2024. Both legs are drawn from the same conditional set of
companies, which limits what this can do to a long-short difference but does not remove it. The positions are rolled from month
to month and therefore hold the releases of many claims (with this definition of live, mostly the interim releases of a
full-year claim and the releases of the quarter that just closed; a full-year claim leaves the score at the first month end
after its period end). SEEN is empty because the score at a formation day is built from the company's earlier rows (every claim
it issued before and that is still live), not from the claims of one t0.
"""

# Why it could work. p is built from public facts (the record of the company and of its family, the kind and horizon of the
# guidance). If investors take guidance at face value, a company whose open guidance is unlikely to be met is priced too high
# until the news arrives, and the news arrives over the whole life of a claim (interim quarters, peers, pre-announcements), not
# only at its release. A sort across companies on one calendar day picks that up wherever it arrives and is free of the season
# of issue. Who is slow: investors who do not discount guidance by how often such guidance is met.

GRACE_DAYS = 0  # a claim is live while period_end + GRACE_DAYS is on or after the formation day
QUARTER_MONTHS = (3, 6, 9, 12)


def month_ends(lab, first):
    """The month-end sessions from `first` on, a few of them past the lab's end (so that the last one has a next one)."""
    sess = pd.Series(lab.cal.between(first, lab.end + pd.Timedelta(days=150)))
    month = sess.dt.month
    return list(sess[(month != month.shift(-1)) & month.shift(-1).notna()])


def state_rows(lab, k, days, tag):
    """One row per company and formation day of `days` (each with the next one), with the score, score_xs and the leg."""
    grace = pd.Timedelta(days=GRACE_DAYS)
    parts = []
    for d, nxt in zip(days[:-1], days[1:]):
        if d > lab.end:
            break
        live = k[(k.event_entry_day <= d) & (k.period_end + grace >= d)].sort_values(["t0_date", "claim_id"])
        g = live.groupby("cik").agg(score=("z", "mean"), log_revenue_q=("log_revenue_q", "last")).reset_index()
        g["fday"], g["next_fday"] = d, nxt
        g["score_xs"] = g.score - g.score.mean()
        lo, hi = g.score.quantile(1 / 3), g.score.quantile(2 / 3)
        g["leg"] = None
        g.loc[g.score > hi, "leg"] = "long"
        g.loc[g.score <= lo, "leg"] = "short"
        g["id"] = g.cik.astype(str) + "_" + tag + "_" + str(d.date())
        parts.append(g)
    m = pd.concat(parts, ignore_index=True)
    m["a"] = lab.shift(m.fday, 1)
    return m


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    k = c[c.z.notna() & c.period_end.notna()]
    k = k[["claim_id", "cik", "t0_date", "event_entry_day", "period_end", "z", "log_revenue_q"]]
    days = month_ends(lab, c.event_entry_day.min())
    qdays = [d for d in days if d.month in QUARTER_MONTHS]

    m = state_rows(lab, k, days, "m")
    m["nextm"] = lab.cars(m, "a", "next_fday", name="nextm")
    m["nextm_mkt"] = lab.cars(m, "a", "next_fday", model="market", name="nextm_mkt")
    q = state_rows(lab, k, qdays, "q")
    q["nextq"] = lab.cars(q, "a", "next_fday", name="nextq")

    early = lab.early(m, t0="fday")
    held = {"entry": "fday", "last": "next_fday", "id": "id", "t0": "fday"}
    dated = {"realized": "next_fday", "id": "id", "t0": "fday"}
    primary = lab.long_short(m, "leg", **held)
    secondary = {
        "slope_next_month": lab.slope(m, "nextm", "score_xs", **dated),
        "slope_next_month_size": lab.slope(m, "nextm", "score_xs", controls=["log_revenue_q"], **dated),
        "slope_next_month_market_adjusted": lab.slope(m, "nextm_mkt", "score_xs", **dated),
        "alpha_early_half": lab.long_short(m[early], "leg", **held),
        "alpha_late_half": lab.long_short(m[~early], "leg", **held),
        "slope_early_half": lab.slope(m[early], "nextm", "score_xs", **dated),
        "slope_late_half": lab.slope(m[~early], "nextm", "score_xs", **dated),
        "alpha_quarterly": lab.long_short(q, "leg", **held),
        "slope_next_quarter": lab.slope(q, "nextq", "score_xs", **dated),
    }
    return {"primary": primary, "secondary": secondary}
