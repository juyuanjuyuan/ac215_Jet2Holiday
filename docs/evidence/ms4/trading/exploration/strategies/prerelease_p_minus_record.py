"""Pre-release window: p minus the company's own fulfilment record in the family, against the nine sessions before the expected release."""
import pandas as pd

NAME = "prerelease_p_minus_record"
FAMILY = "pre_release"
KIND = "slope"
SEEN = ""
PARENT = "prerelease_expected_day_z"
DESCRIPTION = """
Why it might work: investors tend to expect a company to deliver on guidance as it did before (its track record), while p also
weighs the claim's own features; where p is above the record, the market under-expects fulfilment, and as information about the
period arrives in the weeks before the release (channel checks, monthly data, pre-announcements), the stock should drift up,
and down where p is below the record. Expected sign: positive (written before the first run).
Not SEEN: the signal uses the company's earlier verdicts (a verdict history), so it is not built from probability columns
alone; the window, placed just before the expected release, holds the release of claims released 3 to 11 sessions earlier
than expected.

Unit: one claim. Record: the company's fulfilment rate over its earlier claims of the same family whose verdict was public
(y_known strictly before the claim's t0_date; at least 3 of them), lab.pit_history(c, "y", "y_known", by=["cik", "family"],
stat="mean", min_history=3). Gap = p minus record. Signal: the z-score of the gap against the earlier claims (strictly earlier
t0_date) of the same family and issue year (fold = the year of t0_date; at least 30 of them with a gap), which removes the
level of p that moves with the yearly refit.
Expected release day, window and dating exactly as in prerelease_expected_day_z: lag = day0 minus period_end in days (an
outcome, public on day2); the company's mean lag over its earlier released claims (day2 strictly before t0_date, at least 3);
expected day = period_end plus that mean, rounded to days; d = lab.shift(expected, -12); outcome "pre" = the ff3b abnormal
return (betas without the intercept) of the nine sessions lab.shift(expected, -11) to lab.shift(expected, -3), realised on the
last day; the row is dated on d; a claim gets a signal only if d is on or after its event_entry_day and the claim is still open
at d (not day2 <= d).
Primary: lab.slope of "pre" on the signal, realized="b", t0="d", errors clustered by company.
Secondary: (1) long-short alpha: long above the 2/3 quantile of the signals of rows with an earlier d (at least 100), short at
or below the 1/3 quantile, entered at the close of d and held to the window's last day (positions are claims; thin sessions
outside the weeks before earnings seasons are dropped); (2), (3) the two halves split at lab.early on d; (4) with log_revenue_q
as a control; (5) within the calendar month of the outcome (fe="M"); (6) the same window market-adjusted ("pre_mkt"); (7) with
the stock's market-adjusted return of sessions -250 to -30 before d as a control.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["record"] = lab.pit_history(c, "y", "y_known", by=["cik", "family"], stat="mean", min_history=3)
    c["gap"] = c.p - c.record
    c["lag"] = (c.day0 - c.period_end).dt.days
    mean_lag = lab.pit_history(c, "lag", "day2", by="cik", stat="mean", min_history=3)
    c["expected"] = c.period_end + pd.to_timedelta(mean_lag.round(), unit="D")
    c["d"] = lab.shift(c.expected, -12)
    c["a"] = lab.shift(c.expected, -11)
    c["b"] = lab.shift(c.expected, -3)
    use = (c.d >= c.event_entry_day) & ~(c.day2 <= c.d)
    z = lab.pit_standardize(c, "gap", by=["family", "fold"], kind="z", min_history=30)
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
