"""Pre-release window: the fold-aware z of p against the abnormal return of the nine sessions before the expected release."""
import pandas as pd

NAME = "prerelease_expected_day_z"
FAMILY = "pre_release"
KIND = "slope"
SEEN = ("V5/V6 of the trading test: the signal is the within-family z of p alone, and the window, placed just before the "
        "expected release, holds the release of every claim released 3 to 11 sessions earlier than expected (a share that "
        "cannot be counted without the outcome and is likely well above the 2% of a span after the entry close)")
PARENT = ""
DESCRIPTION = """
Why it might work: if the outcome of a claim leaks or is anticipated (channel checks, monthly data, pre-announcements, analysts'
revisions), the stock moves toward the verdict in the weeks before the resolving release; if p carries information the market has
not priced at t0, the stocks of claims with a high p should drift up, and those with a low p down, in that window.
Expected sign: positive (written before the first run).

Unit: one claim. Expected release day: for each claim, lag = day0 minus period_end in calendar days (an outcome, public on day2).
The company's mean lag over its earlier released claims (all families; day2 strictly before the claim's t0_date; at least 3 of
them) is lab.pit_history(c, "lag", "day2", by="cik", stat="mean", min_history=3); the claim's own lag is never used. Expected day
= period_end plus that mean lag, rounded to whole days. A claim without period_end or without three earlier released claims of
its company has no expected day and no signal.
Window: d = the session 12 sessions before the first session on or after the expected day (lab.shift(expected, -12)); the
outcome is the abnormal return of the nine sessions from lab.shift(expected, -11) to lab.shift(expected, -3), model ff3b (betas
without the intercept), named "pre", realised on its last day. The row is dated on d (t0="d"), a position is entered at the close
of d. A claim gets a signal only if d is on or after its event_entry_day (else the window would start before the claim and the
other claims of its company-day were public) and the claim is still open at d (not day2 <= d, the lab's point-in-time test;
a claim already released before d has no pre-release window).
Signal: the z-score of p against the earlier claims (strictly earlier t0_date) of the same family and issue year (fold = the
year of t0_date; at least 30 of them), lab.pit_standardize(c, "p", by=["family", "fold"], min_history=30).
Primary: lab.slope of "pre" on the signal, realized="b", t0="d", errors clustered by company. Claims of one company with the
same expected day share the window (as claims of one release share car); clustering by company covers that.
Secondary: (1) long-short alpha: long the claims whose signal is above the 2/3 quantile of the signals of rows with an earlier d
(at least 100), short at or below the 1/3 quantile, each entered at the close of d and held to the close of the window's last
day (nine sessions; positions are claims, so a company with several claims in one leg weighs more; most sessions outside the
weeks before earnings seasons are thin and dropped); (2), (3) the primary on the two halves split at lab.early on d;
(4) with log_revenue_q as a control; (5) within the calendar month of the outcome (fe="M"); (6) the same window market-adjusted
("pre_mkt"); (7) with the stock's market-adjusted return of sessions -250 to -30 before d as a control.
The release falls inside the window for claims released 3 to 11 sessions before their expected day: hence SEEN.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    # The company's typical delay from period end to the resolving release, from its earlier releases only.
    c["lag"] = (c.day0 - c.period_end).dt.days
    mean_lag = lab.pit_history(c, "lag", "day2", by="cik", stat="mean", min_history=3)
    c["expected"] = c.period_end + pd.to_timedelta(mean_lag.round(), unit="D")
    c["d"] = lab.shift(c.expected, -12)
    c["a"] = lab.shift(c.expected, -11)
    c["b"] = lab.shift(c.expected, -3)
    use = (c.d >= c.event_entry_day) & ~(c.day2 <= c.d)
    z = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["zs"] = z.where(use)
    c["pre"] = lab.cars(c, "a", "b", model="ff3b", name="pre")
    c["pre_mkt"] = lab.cars(c, "a", "b", model="market", name="pre_mkt")
    c["pa"], c["pb"] = lab.shift(c.d, -250), lab.shift(c.d, -30)
    c["past"] = lab.cars(c, "pa", "pb", model="market")
    c["leg"] = lab.pit_legs(c, "zs", min_history=100, t0="d")
    early = lab.early(c, t0="d")
    primary = lab.slope(c, "pre", "zs", realized="b", t0="d")
    secondary = {
        "alpha_window": lab.long_short(c, "leg", entry="d", last="b", t0="d"),
        "early_half": lab.slope(c[early], "pre", "zs", realized="b", t0="d"),
        "late_half": lab.slope(c[~early], "pre", "zs", realized="b", t0="d"),
        "size_control": lab.slope(c, "pre", "zs", realized="b", t0="d", controls=["log_revenue_q"]),
        "within_month": lab.slope(c, "pre", "zs", realized="b", t0="d", fe="M"),
        "market_adjusted": lab.slope(c, "pre_mkt", "zs", realized="b", t0="d"),
        "past_year_control": lab.slope(c, "pre", "zs", realized="b", t0="d", controls=["past"]),
    }
    return {"primary": primary, "secondary": secondary}
