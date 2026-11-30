"""The fold-aware z of p against the release return, on the claims that are the company's first for their target period."""
import numpy as np

# Why it could work. On a first guide for a period the market has no earlier company guide for that target and no record of how it
# was walked; if it takes the guide at face value, how likely the company is to deliver (p) is least priced there, and the release
# that resolves the claim is better after a high p than after a low one. Repeats are left out because the market has by then seen
# the earlier guide, its own reaction to it and one or more reports. Written before the first run: the slope is POSITIVE (the plain
# within-family slope of round 1 was negative and not different from zero; the hypothesis is about the sign under underreaction,
# not about that estimate).

NAME = "init_z_initrows_car"
FAMILY = "initiation_and_horizon"
KIND = "slope"
SEEN = ("V6b of the trading test (Test 1 and Test 2 within family): the within-family z of p against the release return, here "
        "against the claims of the same issue year and on the rows that are the company's first claim for their target period")
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one claim; rows: the initiations only, selected on a T0 fact. Initiation: no claim of the same company, family, target_fy,
target_fq and target_is_fy has a strictly earlier t0 date (claims of the same day for the same target are all initiations; claims
without a target period, 18% of the rows and all non-numeric, are neither initiations nor repeats and are left out). Signal: the
fold-aware z, the claim's probability p as a z-score against the earlier claims (strictly earlier t0, initiations and repeats
alike) of its own family and issue year (lab.pit_standardize, by family and fold, at least 30 of them; the first 30 claims of a
family in a year have no z, which leaves out much of January). Primary: the slope of the three-day abnormal return at the claim's
resolving release (car, realised on day2) on that z over the initiation rows, clustered by company. Expected sign, written before
the first run: positive. SEEN names V6b: the signal is a probability column standardised against earlier claims, on a subset of
the rows, and the outcome is the release.
Rule 8: the selection uses the presence of earlier rows, and it is essential here (initiation is the subject). A claim is a row
only if it was later resolved, so an earlier guide for the same target that was withdrawn or never resolved is not a row and its
repeat counts as an initiation; claims issued before 2019 are not in the lab, so some repeats of early 2019 count as initiations
too (the later half is free of that).
Season: initiations of annual guidance cluster in the first quarter and their resolving releases a year later in the same
months. The within-month slope (fe="M") compares only claims whose release fell in the same calendar month, so a shock common to
a month of releases (the spring of 2020) cannot produce it.
Secondary: the same slope on the earlier and the later half (lab.early), within the month of the release, with log_revenue_q as a
control, on the market-adjusted release return (car_mkt), and on the repeat rows (the comparison); a long-short alpha on the
initiation rows (long above the 2/3 quantile of the earlier initiations' z, short at or below the 1/3 quantile, at least 100
earlier initiations, one position per claim from the close of its entry day to the close of day +2 of its release); and, on the
initiation rows, the slope on the same z of the abnormal return of sessions 1 to 20 after the close of the entry day (model ff3b,
betas without the intercept, realised on the window's last day; the release falls inside it for about 2% of the claims): plain,
within the month the window ended, market-adjusted, and with the stock's market-adjusted return of sessions -250 to -30 before
the entry day as a control (all expected positive).
"""


def prepare(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zf"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["isfy"] = c.target_is_fy.map({True: 1.0, False: 0.0})
    key = ["cik", "family", "target_fy", "target_fq", "isfy"]
    known = c[key].notna().all(axis=1) & c.period_end.notna()
    first = c[known].groupby(key).t0_date.transform("min")
    c["init"] = np.nan
    c.loc[known, "init"] = (c.loc[known, "t0_date"] == first).astype(float)
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    c["pa"], c["pb"] = lab.shift(c.entry_day, -250), lab.shift(c.entry_day, -30)
    c["past"] = lab.cars(c, "pa", "pb", model="market")
    return c


def run(lab):
    c = prepare(lab)
    i = c[c["init"] == 1].copy()
    r = c[c["init"] == 0].copy()
    early = lab.early(i)
    i["leg"] = lab.pit_legs(i, "zf", min_history=100)
    return {
        "primary": lab.slope(i, "car", "zf", realized="day2"),
        "secondary": {
            "early_half": lab.slope(i[early], "car", "zf", realized="day2"),
            "late_half": lab.slope(i[~early], "car", "zf", realized="day2"),
            "within_month": lab.slope(i, "car", "zf", realized="day2", fe="M"),
            "size_control": lab.slope(i, "car", "zf", realized="day2", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(i, "car_mkt", "zf", realized="day2"),
            "repeat_rows": lab.slope(r, "car", "zf", realized="day2"),
            "long_short_to_release": lab.long_short(i, "leg"),
            "drift20": lab.slope(i, "drift", "zf", realized="b"),
            "drift20_within_month": lab.slope(i, "drift", "zf", realized="b", fe="M"),
            "drift20_market_adjusted": lab.slope(i, "drift_mkt", "zf", realized="b"),
            "drift20_past_year_control": lab.slope(i, "drift", "zf", realized="b", controls=["past"]),
        },
    }
