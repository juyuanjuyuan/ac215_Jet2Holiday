"""Company-day LightGBM classifier of the sign of the 20-session abnormal return after the entry close."""
import lightgbm as lgb
import pandas as pd

NAME = "nonlin_lgbmclf_event_drift20_sign"
FAMILY = "nonlinear_models"
KIND = "slope"
SEEN = ""
PARENT = "nonlin_lgbm_event_drift20"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). The 20-session drift is one number per company-day, so the model is fitted on
company-days and not on claims (a day with ten claims would count ten times).
Features, all known at t0: p_mean, p_min, p_max of the day (the lab's event columns); the means over the day's claims of m_b0,
m_pool and m_fam (the mean base rate carries the family mix); log_revenue_q; the mean horizon in days (period_end minus t0_date)
over the day's claims that have a target period. No count of claims or families and no per-family column is used (rule 8). A
missing feature (no revenue yet, no dated claim) is filled with the median of the training rows, so presence is not meant to be
part of the signal.
Model: LGBMClassifier(n_estimators=100, num_leaves=4, min_child_samples=50, learning_rate=0.05, random_state=0, n_jobs=1) of the
label "the 20-session abnormal return is above zero" (log loss; the sign, because twenty-session returns have fat tails and a
squared error chases a few of them), through lab.walk_forward with quarterly blocks and min_train=500: the block of a quarter is scored by a model fitted on
the company-days whose 20-session window had ended before the quarter began. Quarterly, not yearly, because the target is public
a month after t0 and yearly blocks would throw away 2019 as a scored year.
Signal: the predicted probability of a positive return, as a z-score against the predictions of the company-days of the 365
days before (at least 50).
Outcome: the three-factor abnormal return over the 20 sessions after the close of the entry day (sessions +1 to +20; the latest
entry day among the day's claims), realised on its last day. The resolving release falls inside that window for about 2% of the
claims; otherwise the window leaves the release out.
Primary: the slope of that return on the z-score, errors clustered by company.
Secondary: the same slope on the two halves of lab.early, with the control log_revenue_q, and on the market-adjusted return of
the same window; a long-short alpha, long above the 2/3 quantile and short at or below the 1/3 quantile of the z-scores of the
365 days before (at least 100), one position per company-day held from the entry close for 20 sessions (about half of the
sessions, between earnings seasons, are left out as too thin).
The rows are company-days whose claims were later resolved (rule 8 of the guide holds for the row set itself).
"""

# Why it could work: analysts and investors revise slowly after a guidance filing. If p measures how believable the day's
# guidance is, a day with a stretched claim (a low p_min) that the market first took at face value could drift down over the
# next weeks, and more so for small companies with long horizons that few people follow. That is a threshold and an interaction,
# which a small tree model can find and a straight line cannot. Prior: little; twenty-session returns are mostly noise.
# The sign is the robust version of the same question: which company-days go up, not by how much.

FEATURES = ["p_mean", "p_min", "p_max", "b0_mean", "pool_mean", "fam_mean", "log_revenue_q", "horizon_mean"]


def company_days(lab):
    c = lab.claims
    c["horizon"] = (c.period_end - c.t0_date).dt.days
    means = c.groupby(["cik", "t0_date"])[["m_b0", "m_pool", "m_fam", "horizon"]].mean()
    e = lab.events()
    key = pd.MultiIndex.from_frame(e[["cik", "t0_date"]])
    e["b0_mean"] = means["m_b0"].reindex(key).values
    e["pool_mean"] = means["m_pool"].reindex(key).values
    e["fam_mean"] = means["m_fam"].reindex(key).values
    e["horizon_mean"] = means["horizon"].reindex(key).values
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    return e


def fit_predict(train, test):
    tr = train[train["drift"].notna()]
    med = tr[FEATURES].median()
    model = lgb.LGBMClassifier(n_estimators=100, num_leaves=4, min_child_samples=50, learning_rate=0.05, random_state=0,
                               n_jobs=1, verbose=-1, deterministic=True, force_row_wise=True)
    model.fit(tr[FEATURES].fillna(med).values, (tr["drift"].values > 0).astype(int))
    return model.predict_proba(test[FEATURES].fillna(med).values)[:, 1]


def run(lab):
    e = company_days(lab)
    e["pred"] = lab.walk_forward(e, fit_predict, realized="b", freq="Q", min_train=500)
    e["z"] = lab.pit_standardize(e, "pred", kind="z", lookback_days=365)
    e["leg"] = lab.pit_legs(e, "z", lookback_days=365)
    early = lab.early(e)
    return {"primary": lab.slope(e, "drift", "z", realized="b"),
            "secondary": {"early_half": lab.slope(e[early], "drift", "z", realized="b"),
                          "late_half": lab.slope(e[~early], "drift", "z", realized="b"),
                          "size_control": lab.slope(e, "drift", "z", realized="b", controls=["log_revenue_q"]),
                          "market_adjusted": lab.slope(e, "drift_mkt", "z", realized="b"),
                          "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b")}}
