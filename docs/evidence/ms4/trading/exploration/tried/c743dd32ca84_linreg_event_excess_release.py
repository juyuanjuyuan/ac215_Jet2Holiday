"""Walk-forward OLS of the first release's abnormal return on a company-day's probabilities minus the family base rates, pooled."""
import numpy as np
from sklearn.linear_model import LinearRegression

NAME = "linreg_event_excess_release"
FAMILY = "linear_regression"
KIND = "slope"
SEEN = "V6a/V6b of the trading test (Test 1 and Test 2, six families together): probability columns only, the release as outcome"
PARENT = "linreg_event_ols"
DESCRIPTION = """
The designated regression (linreg_event_ols) with coefficients on p minus the base rate and two coefficients instead of six.
Unit: one company-day of issue (lab.events()). For each claim e = p - m_b0 (m_b0: the base rate of its family and issue
year, a T0 column). Per company-day the mean of e is taken per family, and then two features: e_num, the mean of those family
means over the numeric families the day has (revenue, gross_margin, capex, nongaap), and e_txt, the same over the worded
families (directional, non_numeric). A group the company-day does not have is filled, inside fit_predict, with the mean of
that column over the training rows used in the fit (0 if there is none), so that the presence of a group is not a signal; no
count and no indicator is used, and claims are averaged per family first so that the number of claims does not weigh.
Why pooled: with one coefficient per family and an intercept, subtracting the base rate only re-parameterises the designated
regression. It matters when families share a coefficient (capex has p near 0.34, the others near 0.70 to 0.75), and two
coefficients instead of six are less noise on returns.
Target and outcome: car_first, the three-day abnormal return of the first resolving release among the day's claims, public on
first_day2. Fit: ordinary least squares with an intercept through lab.walk_forward with yearly blocks of t0 (freq="Y",
min_train=200, realized="first_day2"), training rows without a target dropped. The prediction is standardised against the
predictions of the company-days of the 365 days before (lab.pit_standardize, kind z, min_history 50).
Primary: the slope of car_first on the standardised prediction, realised on first_day2, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; a long-short alpha with legs from
lab.pit_legs of the standardised prediction (2/3 and 1/3 quantiles of the earlier ones, at least 100 earlier), each company-day
held from the close of its entry_day to first_day2.
A positive coefficient on e_num would mean that the market prices the base rate of numeric guidance and not what makes this
company's numbers more likely to be met than usual, and is surprised at the release; on e_txt the same for worded guidance.
"""

# Why it could work: the base rate of a family is common knowledge, so if the release holds a surprise that p foresees, it is
# in the part of p that is specific to the claim and the company. Numeric and worded guidance are kept apart because a guided
# number is checked against the report at the release and a worded statement is not. Why it may not: the designated
# regression with six coefficients showed nothing, and the within-family line of the registered test is weak.

NUM = ["revenue", "gross_margin", "capex", "nongaap"]
TXT = ["directional", "non_numeric"]
DAY = ["cik", "t0_date"]
COLS = ["e_num", "e_txt"]


def events_with_excess(lab):
    c = lab.claims
    c["e"] = c["p"] - c["m_b0"]
    fam = c.groupby(DAY + ["family"])["e"].mean().reset_index()
    num = fam[fam["family"].isin(NUM)].groupby(DAY)["e"].mean().rename("e_num").reset_index()
    txt = fam[fam["family"].isin(TXT)].groupby(DAY)["e"].mean().rename("e_txt").reset_index()
    return lab.events().merge(num, on=DAY, how="left").merge(txt, on=DAY, how="left")


def fit_predict(train, test):
    tr = train[train["car_first"].notna()]
    fill = tr[COLS].mean().fillna(0.0)
    model = LinearRegression().fit(np.asarray(tr[COLS].fillna(fill), dtype=float), np.asarray(tr["car_first"], dtype=float))
    return model.predict(np.asarray(test[COLS].fillna(fill), dtype=float))


def run(lab):
    ev = events_with_excess(lab)
    ev["pred"] = lab.walk_forward(ev, fit_predict, realized="first_day2", freq="Y", min_train=200)
    ev["z"] = lab.pit_standardize(ev, "pred", kind="z", lookback_days=365, min_history=50)
    ev["leg"] = lab.pit_legs(ev, "z")
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "car_first", "z", realized="first_day2"),
        "secondary": {
            "slope_early_half": lab.slope(ev[early], "car_first", "z", realized="first_day2"),
            "slope_late_half": lab.slope(ev[~early], "car_first", "z", realized="first_day2"),
            "slope_size_control": lab.slope(ev, "car_first", "z", realized="first_day2", controls=["log_revenue_q"]),
            "long_short_to_first_release": lab.long_short(ev, "leg", entry="entry_day", last="first_day2"),
        },
    }
