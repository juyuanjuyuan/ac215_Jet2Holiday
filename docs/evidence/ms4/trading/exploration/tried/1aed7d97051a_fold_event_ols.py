"""Company-day: walk-forward least squares of the first release's return on the six family means of the fold-aware z of p."""
import numpy as np
from sklearn.linear_model import LinearRegression

NAME = "fold_event_ols"
FAMILY = "fold_aware_release"
KIND = "slope"
SEEN = "V6a/V6b of the trading test (the six families together, Test 1 and Test 2), seen on all development rows of 2019 to 2024: a fitted combination of the same probabilities, yearly level removed"
PARENT = "fold_claim_z_release"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Claim level first: z = the claim's p as a z-score against the earlier claims
(strictly earlier t0 date, at least 30) of its own family and issue year (the fold). Features of the company-day: for each of
the six families, the mean z of its claims of that family that day. A family the company-day does not have (or whose claims
have no z yet) is 0. This is not a presence indicator: z is centred on the earlier claims of the fold, so 0 is the average claim
of that family and year and present claims lie on both sides of it (no family indicator and no count enters). A company-day
without any z has no signal. Fit: lab.walk_forward with yearly blocks (a block is an issue year, so one fit per fold): least
squares with an intercept of `car_first` (the three-factor return of the earliest release among the day's claims) on the six
features, on the company-days with a signal whose first release was public before the block (realized="first_day2", at least
200). Prediction: the six coefficients times the features, WITHOUT the intercept (the features are centred; the intercept is
the mean past release return and would be a level per fit). Signal: the prediction as a z-score against the earlier predictions
of the same issue year (at least 30), so that company-days are compared within one fit. Predictions start in the second year
of the data. Primary: the slope of `car_first` on that signal with the size control `log_revenue_q`, realised on `first_day2`,
errors clustered by company. Expected sign, written before the first run: POSITIVE (a fit that carries over predicts the
release). Secondary: the same within the month of the outcome (fe="M"); without the control; on the market-adjusted return of
the same three sessions (lab.cars from first_day0 to first_day2, model "market"), plain and within the month; on `car_mean`
(realised on last_day2); on the two halves of lab.early; the no-fit twin (the equal-weight mean of the family means present,
as a z against the earlier company-days of the issue year) against `car_first`, plain and within the month; and the other
measure, long the company-days above the 2/3 quantile of the earlier predictions of the issue year and short those at or below
the 1/3 quantile (at least 30), entered at the close of the day's last entry day and held to the first release. Probability
columns only and the outcome is the release: it relates to the seen V6a/V6b. The row set is conditional on later resolution.
"""

# Why it should work: this is the owner's question (do the probabilities that appear together at one t0 say more than one of
# them?) asked without the yearly level of p. A company that guides several things on one day is judged by the market on the
# headline; if the credibility of the other guided items is priced slowly, a weighted sum of them goes with the release
# return, and the weights can be learned from earlier releases. Round 1's regressions on raw p mixed that with the
# recalibration level of the issue year.


def company_days(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    fams = list(lab.FAMILIES)
    wide = c.groupby(["cik", "t0_date", "family"]).z.mean().unstack("family").reindex(columns=fams)
    wide.columns = ["z_" + f for f in fams]
    cols = list(wide.columns)
    ev = lab.events().merge(wide.reset_index(), on=["cik", "t0_date"], how="left")
    ev["has_z"] = ev[cols].notna().any(axis=1)
    ev["z_mean"] = ev[cols].mean(axis=1)
    ev[cols] = ev[cols].fillna(0.0)
    ev["fold"] = ev.t0_date.dt.year
    return ev, cols


def run(lab):
    ev, cols = company_days(lab)

    def fit_predict(train, test):
        tr = train[train.has_z & train.car_first.notna()]
        out = np.full(len(test), np.nan)
        if len(tr) >= 100:
            model = LinearRegression().fit(tr[cols].to_numpy(), tr.car_first.to_numpy())
            out = test[cols].to_numpy() @ model.coef_
        return out

    ev["pred"] = lab.walk_forward(ev, fit_predict, realized="first_day2", freq="Y", min_train=200)
    ev["pred"] = ev.pred.where(ev.has_z)
    ev["s"] = lab.pit_standardize(ev, "pred", by="fold", kind="z", min_history=30)
    ev["s_mean"] = lab.pit_standardize(ev, "z_mean", by="fold", kind="z", min_history=30)
    ev["leg"] = lab.pit_legs(ev, "pred", by="fold", min_history=30)
    ev["car_first_mkt"] = lab.cars(ev, "first_day0", "first_day2", model="market", name="car_first_mkt")
    early = lab.early(ev)
    size = ["log_revenue_q"]
    first = "first_day2"
    return {
        "primary": lab.slope(ev, "car_first", "s", realized=first, controls=size),
        "secondary": {
            "within_month": lab.slope(ev, "car_first", "s", realized=first, controls=size, fe="M"),
            "no_control": lab.slope(ev, "car_first", "s", realized=first),
            "market_adjusted": lab.slope(ev, "car_first_mkt", "s", realized=first, controls=size),
            "market_adjusted_within_month": lab.slope(ev, "car_first_mkt", "s", realized=first, controls=size, fe="M"),
            "car_mean": lab.slope(ev, "car_mean", "s", realized="last_day2", controls=size),
            "early_half": lab.slope(ev[early], "car_first", "s", realized=first, controls=size),
            "late_half": lab.slope(ev[~early], "car_first", "s", realized=first, controls=size),
            "no_fit_mean_z": lab.slope(ev, "car_first", "s_mean", realized=first, controls=size),
            "no_fit_mean_z_within_month": lab.slope(ev, "car_first", "s_mean", realized=first, controls=size, fe="M"),
            "long_short_to_first_release": lab.long_short(ev, "leg", last=first),
        },
    }
