"""Claim-level LightGBM regression of the abnormal return at the resolving release on the probabilities and a few features."""
import lightgbm as lgb

NAME = "nonlin_lgbm_claim_car"
FAMILY = "nonlinear_models"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim (claims of one company-day resolve at different releases, so the release return is a claim's outcome).
Features, all known at t0: the claim's p, m_b0, m_pool and m_fam; its family as an integer code (the order of lab.FAMILIES); the
company's log_revenue_q; the claim's horizon in days (period_end minus t0_date; missing for a claim without a target period,
which LightGBM treats as a value of its own: it is a feature of the claim, not the presence of a row); and the mean, minimum and
maximum of p over all claims of the company's t0 date. No count of claims or families is used (rule 8). Because the signal uses
size, horizon and family next to the probabilities, it is not a signal of probability columns only (SEEN is empty).
Model: LGBMRegressor(n_estimators=200, num_leaves=8, min_child_samples=100, learning_rate=0.05, random_state=0, n_jobs=1), squared
error, through lab.walk_forward with yearly blocks (the probabilities themselves come from one model per issue year): the claims
issued in a year are scored by a model fitted on the claims whose release (day +2) lay before that year began. The first scored
year is 2020; its training rows are the 2019 claims released within 2019, so short horizons are over-represented there.
Signal: the prediction as a z-score against the predictions of the claims of the 365 days before (at least 50).
Outcome: car, the three-factor abnormal return of day 0 to day +2 of the claim's resolving release, realised on day2.
Primary: the slope of car on the z-score, errors clustered by company.
Secondary: the same slope on the two halves of lab.early, with the control log_revenue_q, and on car_mkt; a long-short alpha,
long above the 2/3 quantile and short at or below the 1/3 quantile of the z-scores of the 365 days before (at least 100), each
claim held from the close of its company-day's last entry day (event_entry_day) to the close of day +2 of its release.
The rows are claims that were later resolved (rule 8 of the guide holds for the row set itself).
"""

# Why it could work: if the market takes guidance at face value, a claim the model gives a low p is a disappointment in waiting,
# and the return at the release that resolves it should be lower. The registered test found no straight-line relation; the
# relation may exist only where few people check the guidance (small companies, long horizons, families other than revenue) or
# only at the low end of p. A small tree model can find such corners. Prior: little.

FEATURES = ["p", "m_b0", "m_pool", "m_fam", "fam_code", "log_revenue_q", "horizon", "p_mean", "p_min", "p_max"]


def claims(lab):
    c = lab.claims
    c["horizon"] = (c.period_end - c.t0_date).dt.days
    codes = {f: i for i, f in enumerate(lab.FAMILIES)}
    c["fam_code"] = c.family.map(codes).astype(float)
    day_p = c.groupby(["cik", "t0_date"])["p"]
    c["p_mean"], c["p_min"], c["p_max"] = day_p.transform("mean"), day_p.transform("min"), day_p.transform("max")
    return c


def fit_predict(train, test):
    tr = train[train["car"].notna()]
    model = lgb.LGBMRegressor(n_estimators=200, num_leaves=8, min_child_samples=100, learning_rate=0.05, random_state=0,
                              n_jobs=1, verbose=-1, deterministic=True, force_row_wise=True)
    model.fit(tr[FEATURES].values.astype(float), tr["car"].values)
    return model.predict(test[FEATURES].values.astype(float))


def run(lab):
    c = claims(lab)
    c["pred"] = lab.walk_forward(c, fit_predict, realized="day2", freq="Y")
    c["z"] = lab.pit_standardize(c, "pred", kind="z", lookback_days=365)
    c["leg"] = lab.pit_legs(c, "z", lookback_days=365)
    early = lab.early(c)
    return {"primary": lab.slope(c, "car", "z", realized="day2"),
            "secondary": {"early_half": lab.slope(c[early], "car", "z", realized="day2"),
                          "late_half": lab.slope(c[~early], "car", "z", realized="day2"),
                          "size_control": lab.slope(c, "car", "z", realized="day2", controls=["log_revenue_q"]),
                          "market_adjusted": lab.slope(c, "car_mkt", "z", realized="day2"),
                          "long_short_to_release": lab.long_short(c, "leg", entry="event_entry_day")}}
