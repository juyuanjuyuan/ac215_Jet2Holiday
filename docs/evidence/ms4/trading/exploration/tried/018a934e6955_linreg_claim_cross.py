"""Claim-level walk-forward OLS of the release's abnormal return on the claim's own z of p, the other families' z and their product."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

NAME = "linreg_claim_cross"
FAMILY = "linear_regression"
KIND = "slope"
SEEN = "V6b of the trading test (Test 1 and Test 2 within family): probability columns of the claim and of its company-day only, the release as outcome"
PARENT = "linreg_event_ols"
DESCRIPTION = """
Unit: one claim. Three features, all from probability columns known at t0.
(1) z: the claim's p as a z-score against the earlier claims of its own family (lab.pit_standardize by family, strictly
earlier t0, at least 50). (2) z_other: for the claim's company-day (same cik and t0_date), the mean z of each family's claims
is taken, and z_other is the mean of those family means over the families OTHER than the claim's own. (3) z times z_other.
A claim whose company-day has no other family (or none with a z) gets, inside fit_predict, the mean of z_other over the
training rows used in the fit (0 if there is none) before the product is formed, so that having a second family is not a
signal; the number of other families enters only as the divisor of that mean, and no count or indicator is a feature.
Target and outcome: car, the three-day three-factor abnormal return at the claim's own resolving release, public on day2.
Fit: ordinary least squares with an intercept through lab.walk_forward with yearly blocks of t0 (freq="Y", min_train=200,
realized="day2"), on the training claims that have a car and a z. A claim without a z has no prediction. The prediction is
standardised against the predictions of the claims with a t0 in the 365 days before (lab.pit_standardize, kind z, min_history 50).
Primary: the slope of car on the standardised prediction, realised on day2, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the market-adjusted car_mkt as
outcome; a long-short alpha with legs from lab.pit_legs of the standardised prediction (2/3 and 1/3 quantiles of the earlier
ones, at least 100 earlier), each claim entered at the close of its event_entry_day (the signal uses the other claims of the
day) and held to day2 of its release.
Positive coefficients would mean: on z, that the market does not fully price how likely this claim is to be met; on z_other,
that the credibility of the rest of the day's guidance spills over to the release that resolves this claim; on the product,
that a likely claim counts for more when the rest of the package is likely too (agreement across families is not priced).
"""

# Why it could work: a company-day's claims mostly resolve at the same later release, and an investor who checks one guided
# number at a time misses what the package says jointly: revenue guidance that is likely to be met next to margin and non-GAAP
# guidance that is also likely is a stronger statement than either alone. The product term is where that would show. Why it
# may not: within-family z of p alone (the reference line) is weak, and two more coefficients on three-day returns add noise.

DAY = ["cik", "t0_date"]


def design(df, fill):
    z = np.asarray(df["z"], dtype=float)
    zo = np.asarray(df["z_other"].fillna(fill), dtype=float)
    return np.column_stack([z, zo, z * zo])


def fit_predict(train, test):
    tr = train[train["car"].notna() & train["z"].notna()]
    fill = tr["z_other"].mean()
    fill = 0.0 if np.isnan(fill) else float(fill)
    model = LinearRegression().fit(design(tr, fill), np.asarray(tr["car"], dtype=float))
    out = pd.Series(np.nan, index=test.index)
    has = test["z"].notna()
    out[has] = model.predict(design(test[has], fill))
    return out


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    c["z_fam"] = c.groupby(DAY + ["family"])["z"].transform("mean")
    fam = c.drop_duplicates(DAY + ["family"])[DAY + ["z_fam"]]
    day = fam.groupby(DAY)["z_fam"].agg(z_sum="sum", k="count").reset_index()
    c = c.merge(day, on=DAY, how="left")
    others = (c["k"] - 1).where(c["z_fam"].notna() & (c["k"] > 1))
    c["z_other"] = (c["z_sum"] - c["z_fam"]) / others
    c["pred"] = lab.walk_forward(c, fit_predict, realized="day2", freq="Y", min_train=200)
    c["zp"] = lab.pit_standardize(c, "pred", kind="z", lookback_days=365, min_history=50)
    c["leg"] = lab.pit_legs(c, "zp")
    early = lab.early(c)
    return {
        "primary": lab.slope(c, "car", "zp", realized="day2"),
        "secondary": {
            "slope_early_half": lab.slope(c[early], "car", "zp", realized="day2"),
            "slope_late_half": lab.slope(c[~early], "car", "zp", realized="day2"),
            "slope_size_control": lab.slope(c, "car", "zp", realized="day2", controls=["log_revenue_q"]),
            "slope_market_adjusted": lab.slope(c, "car_mkt", "zp", realized="day2"),
            "long_short_to_release": lab.long_short(c, "leg", entry="event_entry_day"),
        },
    }
