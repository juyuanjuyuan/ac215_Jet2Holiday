"""Walk-forward OLS of the 20-session abnormal return after a company-day's entry close on its six family probabilities."""
import numpy as np
from sklearn.linear_model import LinearRegression

NAME = "linreg_event_drift20"
FAMILY = "linear_regression"
KIND = "slope"
SEEN = ""
PARENT = "linreg_event_ols"
DESCRIPTION = """
The designated regression (linreg_event_ols) with another target: the drift after the guidance instead of the release.
Unit: one company-day of issue (lab.events()). Features: the six columns p_revenue, p_gross_margin, p_capex, p_nongaap,
p_directional, p_non_numeric (the mean p of that family's claims that day). A family the company-day does not have is filled,
inside fit_predict, with the mean of that column over the training rows used in the fit (0 if no training row has it), so that
the presence of a family is not a signal; no count and no indicator is used. Target and outcome: drift20, the three-factor
abnormal return over the 20 sessions that follow the company-day's entry close (sessions entry_day+1 to entry_day+20), public
on its last day b. The window leaves the resolving release out except for the few company-days released within 20 sessions
(about 2% of the claims), which is why SEEN is empty. Fit: ordinary least squares with an intercept through lab.walk_forward
with yearly blocks of t0 (freq="Y", min_train=200, realized="b"), training rows without a target dropped. The prediction is
standardised against the predictions of the company-days of the 365 days before (lab.pit_standardize, kind z, min_history 50).
Primary: the slope of drift20 on the standardised prediction, realised on b, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the market-adjusted return of
the same window as outcome; a long-short alpha with legs from lab.pit_legs of the standardised prediction (2/3 and 1/3
quantiles of the earlier ones, at least 100 earlier), each company-day held from its entry close for 20 sessions. With a
20-session hold many sessions between earnings seasons have fewer than 10 positions in a leg and are left out: the alpha is
the alpha of the sessions counted.
A positive coefficient of a family would mean that after guidance of that family which the model finds likely to be met, the
share keeps rising for a month: the market reads the guided number on the day and is slow to weigh how credible it is.
"""

# Why it could work: guidance mostly comes with an earnings release, when attention is on the reported quarter. How likely the
# new guidance is to be met (a conservative range, a company that keeps its word) is soft information that analysts fold into
# their estimates over the following weeks, so a drift in the direction of the probability is possible, and a regression
# learns from earlier company-days which family carries it. Why it may not: p says the claim will be met, not that it is good
# news, and six coefficients fitted on monthly returns are mostly noise.

COLS = ["p_revenue", "p_gross_margin", "p_capex", "p_nongaap", "p_directional", "p_non_numeric"]


def fit_predict(train, test):
    tr = train[train["drift20"].notna()]
    fill = tr[COLS].mean().fillna(0.0)
    model = LinearRegression().fit(np.asarray(tr[COLS].fillna(fill), dtype=float), np.asarray(tr["drift20"], dtype=float))
    return model.predict(np.asarray(test[COLS].fillna(fill), dtype=float))


def run(lab):
    ev = lab.events()
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift20"] = lab.cars(ev, "a", "b", name="drift20")
    ev["drift20_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift20_mkt")
    ev["pred"] = lab.walk_forward(ev, fit_predict, realized="b", freq="Y", min_train=200)
    ev["z"] = lab.pit_standardize(ev, "pred", kind="z", lookback_days=365, min_history=50)
    ev["leg"] = lab.pit_legs(ev, "z")
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift20", "z", realized="b"),
        "secondary": {
            "slope_early_half": lab.slope(ev[early], "drift20", "z", realized="b"),
            "slope_late_half": lab.slope(ev[~early], "drift20", "z", realized="b"),
            "slope_size_control": lab.slope(ev, "drift20", "z", realized="b", controls=["log_revenue_q"]),
            "slope_market_adjusted": lab.slope(ev, "drift20_mkt", "z", realized="b"),
            "long_short_20_sessions": lab.long_short(ev, "leg", entry="entry_day", last="b"),
        },
    }
