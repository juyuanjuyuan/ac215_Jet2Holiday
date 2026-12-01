"""The lottery held only across the release: low-p claims long, near-certain claims short, entered a week before the expected release."""
import pandas as pd

NAME = "lottery_prerelease_tails"
FAMILY = "through_the_release"
KIND = "alpha"
SEEN = ("V5/V6b of the trading test: the signal is the claim's probability only (its rank in its family and issue year) and the "
        "position holds the release; only the entry day (from the company's earlier release lags) is new")
PARENT = ""
DESCRIPTION = """
Unit: one claim of a numeric family (revenue, nongaap, gross_margin, capex, directional); non-numeric claims are left out because
the release that resolves them (an evidence filing) is not tied to the end of the target period, so no expected release day can
be set for them. Claim level as Test 2: a company with two claims in a leg is held twice.

Signal: r, the rank of the claim's p against the earlier claims of its own family and issue year (lab.pit_standardize, kind
"rank", by family and fold = the issue year, at least 30 earlier claims): the share of those claims with p at or below it.

Expected release day: the claim's nominal period_end plus the company's mean lag, in calendar days rounded to a whole day, from
period_end to day0 over its earlier released numeric claims of the same kind (target_is_fy True, or not), as public at the
claim's t0 (lab.pit_history of the lag with realized="day2", by company and kind, at least one earlier release). Entry: the
close of the fifth session before the first session on or after the expected day (lab.shift(expected, -5)); a week covers the
usual drift of a company's release date from one period to the next. Rows are kept only where that entry is after the claim's
entry_day (known at t0); the row is dated on its entry (t0= and entry= are the entry day). The position is held to day2 of the
actual release, so it carries the release and about five sessions before it; a claim released by its entry is not held
(no_holding_day), and one released later than expected is held until its release.

Legs: long the lowest fifth (r at or below 0.2), short the highest fifth (r above 0.8).
Primary: the gross alpha a year of this long-short portfolio (lab.long_short, default factors and minimum of positions). Most
sessions are left out as thin (a leg holds 10 positions mainly in the weeks of an earnings season): the alpha is that of the
sessions around releases.

Expected sign, written before the run: positive. The owner's hypothesis: the fulfilment of a near-certain claim is already in the
price, while the market underprices the right tail of an unlikely claim (its rare fulfilment is a large positive jump), so low-p
claims do better across their release than near-certain ones, whose rare misses are large drops.

Secondaries: each leg alone (long the lowest fifth; short the highest fifth); the long-short on the two halves (lab.early on the
entry day); the slope of car (day0 to day2, three-factor) on 1 - r over the same rows (dated on the entry, realized day2) with the
size control log_revenue_q, within the month (fe="M"), and with car_mkt; the slope of the return from the session after the entry
to day2 (the position's own window, model ff3b, named "pre") on 1 - r, within the month, with the market-adjusted return of that
window ("pre_mkt"), and with a control for the stock's market-adjusted return over sessions -250 to -30 before its entry_day.
The row set is conditional on later resolution (rule 8): a claim of the search is a row only if it was resolved by 2024.
"""

NUMERIC = ["revenue", "nongaap", "gross_margin", "capex", "directional"]


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["r"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    n = c[c.family.isin(NUMERIC)].copy()
    n["fy"] = n.target_is_fy.isin([True])
    n["lag"] = (n.day0 - n.period_end).dt.days
    n["lag_hist"] = lab.pit_history(n, "lag", "day2", by=["cik", "fy"], stat="mean", min_history=1)
    n["expected"] = n.period_end + n.lag_hist.round() * pd.Timedelta(days=1)
    n = n[n.expected.notna()].copy()
    n["ent"] = lab.shift(n.expected, -5)
    e = n[n.ent.notna() & (n.ent > n.entry_day)].copy()

    e["lowp"] = 1.0 - e.r
    e["leg"] = None
    e.loc[e.r <= 0.2, "leg"] = "long"
    e.loc[e.r > 0.8, "leg"] = "short"
    e["leg_low"], e["leg_high"] = None, None
    e.loc[e.leg == "long", "leg_low"] = "long"
    e.loc[e.leg == "short", "leg_high"] = "short"
    early = lab.early(e, t0="ent")

    e["a"] = lab.shift(e.ent, 1)
    e["pre"] = lab.cars(e, "a", "day2", model="ff3b", name="pre")
    e["pre_mkt"] = lab.cars(e, "a", "day2", model="market", name="pre_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["pastret"] = lab.cars(e, "pa", "pb", model="market")

    kw = {"entry": "ent", "last": "day2", "t0": "ent"}
    sk = {"realized": "day2", "t0": "ent"}
    return {
        "primary": lab.long_short(e, "leg", **kw),
        "secondary": {
            "long_low_fifth_only": lab.long_short(e, "leg_low", **kw),
            "short_high_fifth_only": lab.long_short(e, "leg_high", **kw),
            "ls_early": lab.long_short(e[early], "leg", **kw),
            "ls_late": lab.long_short(e[~early], "leg", **kw),
            "slope_car_size": lab.slope(e, "car", "lowp", controls=["log_revenue_q"], **sk),
            "slope_car_M": lab.slope(e, "car", "lowp", fe="M", **sk),
            "slope_car_mkt": lab.slope(e, "car_mkt", "lowp", **sk),
            "slope_pre": lab.slope(e, "pre", "lowp", **sk),
            "slope_pre_M": lab.slope(e, "pre", "lowp", fe="M", **sk),
            "slope_pre_mkt": lab.slope(e, "pre_mkt", "lowp", **sk),
            "slope_pre_pastret": lab.slope(e, "pre", "lowp", controls=["pastret"], **sk),
        },
    }
