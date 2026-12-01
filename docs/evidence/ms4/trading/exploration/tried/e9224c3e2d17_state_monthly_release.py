"""Company state kept through the release: a claim stays in the month-end score until 31 days after its period end."""
import pandas as pd

NAME = "state_monthly_release"
FAMILY = "company_state"
KIND = "alpha"
SEEN = ""
PARENT = "state_monthly_live"
DESCRIPTION = """
Unit: one company on one formation day. Formation days are the month-end sessions (a session whose next session lies in another
month, read from the lab's calendar), from the first entry day of any claim on.

Score: each claim's probability p (M4-15's kept model) is turned into a z-score against the claims of its own family with a
strictly earlier t0 (lab.pit_standardize, by family, at least 50 earlier claims). At a formation day d a claim is KNOWN when its
event_entry_day is on or before d and OPEN when its period_end plus 31 calendar days is on or after d (both are T0 columns; no
release day is used). The company's score is the plain mean of z over its known and open claims; a company without one has no
row that month. Claims without a period_end (about 18% of the claims, almost all non-numeric) or without a z are never in a
score. `score_xs` is the score minus the mean score of the companies of the same formation day (public at its close).

The one difference from state_monthly_live is the 31 days, chosen by argument before any run of this file and from T0 columns
only: a claim is not settled at its period end but at the release some weeks later. With "period_end on or after d" the
full-year claims of a December year leave every score on the January formation day (the number of live claims falls from about
2,200 to about 900), just before the releases that resolve them. With 31 days such a claim is in the score of the January
formation day and the position is held to the end of February, 59 days after the period end, which covers the 40-day and
60-day filing deadlines of a large accelerated filer. The price: for a company that has already reported, a settled claim
stays in its score for one more month.

Legs: within one formation day, long the companies whose score is above the 2/3 quantile of that day's scores, short those at or
below the 1/3 quantile. A position is entered at the close of the formation day and held to the close of the next formation day;
a company that stays in its leg is rolled without cost (the lab merges it).

Primary: the gross alpha a year of that long-short portfolio (lab.long_short, default factors and minimum of positions).

Secondary: (a) the slope of the company's three-factor abnormal return over the next month (the sessions after the formation
day through the next formation day, about 21) on score_xs, clustered by company; (b) the same with the control log_revenue_q
(the value of the company's latest known open claim); (c) the same with the market-adjusted return; (d) the alpha and the slope
on the two halves of lab.early; (e) the alpha of the positions formed at the end of December, January, March, April, June,
July, September and October (held over the two months after a calendar quarter end, when most companies report) and the alpha
of the positions formed at the end of the other four months (held over March, June, September and December, when few do): if
the state pays through the news of a release, it pays in the first and not in the second.

Rule 8 applies in full. A claim is a row only if it was later resolved, so the set of open claims of a company, and whether the
company has a row in a month at all, carry later information: withdrawn and never-resolved guidance is missing from every
score, and an open claim of the search is one that will be resolved by 2024. Both legs are drawn from the same conditional set of
companies, which limits what this can do to a long-short difference but does not remove it. The positions are rolled from month
to month and hold the releases of most claims in the score. SEEN is empty because the score at a formation day is built from
the company's earlier rows (every claim it issued before and that is still open), not from the claims of one t0; a reviewer
who reads the rule on rolled positions more strictly should treat this file as related to V6b.
"""

# Why it could work. p is built from public facts (the record of the company and of its family, the kind and horizon of the
# guidance). If investors take guidance at face value, a company whose open guidance is unlikely to be met is priced too high
# until the news arrives: over the life of the claim, and most of all at the release that settles it, which the first file's
# definition of "live" mostly left out for full-year claims. Who is slow: investors who do not discount guidance by how often
# such guidance is met.

GRACE_DAYS = 31  # a claim is open while period_end + GRACE_DAYS is on or after the formation day
SEASON_FORMATION_MONTHS = (12, 1, 3, 4, 6, 7, 9, 10)  # positions held over the two months after a calendar quarter end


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

    m = state_rows(lab, k, days, "m")
    m["nextm"] = lab.cars(m, "a", "next_fday", name="nextm")
    m["nextm_mkt"] = lab.cars(m, "a", "next_fday", model="market", name="nextm_mkt")

    early = lab.early(m, t0="fday")
    season = m.fday.dt.month.isin(SEASON_FORMATION_MONTHS)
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
        "alpha_reporting_months": lab.long_short(m[season], "leg", **held),
        "alpha_other_months": lab.long_short(m[~season], "leg", **held),
    }
    return {"primary": primary, "secondary": secondary}
