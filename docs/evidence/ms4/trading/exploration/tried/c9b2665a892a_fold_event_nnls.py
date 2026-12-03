"""Company-day: the walk-forward regression of fold_event_ols with non-negative coefficients on the six fold-aware z means."""
import numpy as np
from sklearn.linear_model import LinearRegression

NAME = "fold_event_nnls"
FAMILY = "fold_aware_release"
KIND = "slope"
SEEN = "V6a/V6b of the trading test (the six families together, Test 1 and Test 2), seen on all development rows of 2019 to 2024: a non-negative combination of the same probabilities, yearly level removed"
PARENT = "fold_event_ols"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Features exactly as in fold_event_ols: z = the claim's p as a z-score against
the earlier claims (strictly earlier t0 date, at least 30) of its own family and issue year; per family the mean z of the
day's claims of that family; a family the company-day does not have (or without z yet) is 0, the fold's mean, which is not a
presence indicator because z is centred and no count or indicator enters; a company-day without any z has no signal. Fit:
lab.walk_forward with yearly blocks (one fit per issue year), least squares with an intercept of `car_first` on the six
features with every coefficient constrained to be NON-NEGATIVE (sklearn LinearRegression(positive=True), no penalty to choose),
on the company-days with a signal whose first release was public before the block (realized="first_day2", at least 200). The
regression is only allowed to say that a more credible claim is followed by a better release. Prediction: the coefficients
times the features, without the intercept. If a fit sets all six coefficients to zero, no company-day of that block has a
signal. A company-day whose families all have a zero coefficient is predicted at 0, the average. Signal: the prediction as a
z-score against the earlier predictions of the same issue year (at least 30; no signal while those are all equal). Primary:
the slope of `car_first` on that signal with the size control `log_revenue_q`, realised on `first_day2`, errors clustered by
company. Expected sign, written before the first run: POSITIVE. Secondary: the same within the month of the outcome (fe="M");
without the control; on the market-adjusted return of the same three sessions (lab.cars from first_day0 to first_day2, model
"market"), plain and within the month; on the two halves of lab.early; and the other measure, long the company-days above the
2/3 quantile of the earlier predictions of the issue year and short those at or below the 1/3 quantile (at least 30), entered
at the close of the day's last entry day and held to the first release (predictions tie at 0, so the legs can be uneven).
Probability columns only and the outcome is the release: it relates to the seen V6a/V6b. The row set is conditional on later
resolution.
"""

# Why it should work: the unconstrained regressions (round 1, and fold_event_ols) may fit noise of either sign on six
# correlated features, two of them rare. The only story with a reason behind it is one-sided: guidance that is more likely to
# be met is followed by a better release when the market did not discount the less credible claims. Restricting the fit to
# that story takes the wrong-signed noise out; if nothing of that sign is in the earlier releases, the fit says so with zeros.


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
    ev[cols] = ev[cols].fillna(0.0)
    ev["fold"] = ev.t0_date.dt.year
    return ev, cols


def run(lab):
    ev, cols = company_days(lab)

    def fit_predict(train, test):
        tr = train[train.has_z & train.car_first.notna()]
        out = np.full(len(test), np.nan)
        if len(tr) >= 100:
            model = LinearRegression(positive=True).fit(tr[cols].to_numpy(), tr.car_first.to_numpy())
            if (model.coef_ > 0).any():
                out = test[cols].to_numpy() @ model.coef_
        return out

    ev["pred"] = lab.walk_forward(ev, fit_predict, realized="first_day2", freq="Y", min_train=200)
    ev["pred"] = ev.pred.where(ev.has_z)
    ev["s"] = lab.pit_standardize(ev, "pred", by="fold", kind="z", min_history=30).replace([np.inf, -np.inf], np.nan)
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
            "early_half": lab.slope(ev[early], "car_first", "s", realized=first, controls=size),
            "late_half": lab.slope(ev[~early], "car_first", "s", realized=first, controls=size),
            "long_short_to_first_release": lab.long_short(ev, "leg", last=first),
        },
    }
