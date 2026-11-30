"""Designated: walk-forward OLS of the first release's abnormal return on the six family probabilities of a company-day."""
import numpy as np
from sklearn.linear_model import LinearRegression

NAME = "linreg_event_ols"
FAMILY = "linear_regression"
KIND = "slope"
SEEN = "V6a/V6b of the trading test (Test 1 and Test 2, six families together): probability columns only, the release as outcome"
PARENT = ""
DESCRIPTION = """
The owner's question, as designated before the search: when a company issues several claims at one t0, does a linear regression
on the several probabilities predict the abnormal return?
Unit: one company-day of issue (lab.events()). Features: the six columns p_revenue, p_gross_margin, p_capex, p_nongaap,
p_directional, p_non_numeric (the mean p of that family's claims that day). A family the company-day does not have is filled,
inside fit_predict, with the mean of that column over the training rows used in the fit (0 if no training row has it), so that
the presence of a family is not a signal; no count and no indicator is used. Target: car_first, the three-day abnormal return
of the first resolving release among the day's claims, public on first_day2. Fit: ordinary least squares with an intercept,
through lab.walk_forward with yearly blocks of t0 (freq="Y", min_train=200, realized="first_day2"): the fit that scores a year
uses the company-days whose first release was public before that year began, without those that have no car_first. The
prediction is standardised against the predictions of the company-days of the 365 days before (lab.pit_standardize, kind z,
min_history 50), because each yearly fit has its own scale.
Primary: the slope of car_first on the standardised prediction, realised on first_day2, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; the same slope with the control log_revenue_q; a long-short alpha with
legs from lab.pit_legs of the standardised prediction (long above the 2/3 quantile of the earlier ones, short at or below the 1/3
quantile, at least 100 earlier), each company-day held from the close of its entry_day to first_day2.
A positive coefficient of a family would mean that the market, at t0, does not fully price how likely that family's guidance is
to be met, and corrects at the release; the primary is positive if the coefficients learned on earlier releases carry over.
"""

# Why it could work: analysts and investors read each guided number on its own and are slow to weigh how often guidance of
# that kind, from a company in that state, is met. If so, the predictable part of fulfilment arrives as a surprise at the first
# resolving release, and which family's probability is under-weighed can be learned from earlier releases. Why it may not:
# six coefficients fitted on three-day returns with a standard deviation of 9% are mostly noise.

COLS = ["p_revenue", "p_gross_margin", "p_capex", "p_nongaap", "p_directional", "p_non_numeric"]


def fit_predict(train, test):
    tr = train[train["car_first"].notna()]
    fill = tr[COLS].mean().fillna(0.0)
    model = LinearRegression().fit(np.asarray(tr[COLS].fillna(fill), dtype=float), np.asarray(tr["car_first"], dtype=float))
    return model.predict(np.asarray(test[COLS].fillna(fill), dtype=float))


def run(lab):
    ev = lab.events()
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
