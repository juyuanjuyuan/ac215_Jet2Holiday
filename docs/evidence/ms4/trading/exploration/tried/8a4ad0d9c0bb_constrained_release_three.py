"""The three constrained predictors of this family for the release return: non-negative least squares (primary), monotone LightGBM, bins."""
import numpy as np
from lightgbm import LGBMRegressor
from sklearn.linear_model import LinearRegression

NAME = "constrained_release_three"
FAMILY = "constrained_models"
KIND = "slope"
SEEN = "V6a/V6b of the trading test (the six families' probabilities against the abnormal return at the release, seen on all development rows of 2019 to 2024 before the exploration): the primary is a sign-constrained weighting of the same probabilities against the same kind of outcome"
PARENT = "constrained_nnls_drift20"
DESCRIPTION = """
The three predictors of constrained_nnls_drift20, constrained_lgbm_mono_drift20 and constrained_bins_drift20, with the
abnormal return at the resolving release as the target instead of the 20 sessions after the entry. Fits are walk-forward by
calendar quarter of t0 (lab.walk_forward, freq="Q", min_train=200); a training row is one whose release (its day +2) was
strictly before the quarter's first day. Every prediction is standardised over time (a z-score against the predictions of the
365 days before the row's t0, at least 50, limited to -5 to 5; a history that does not vary gives no signal).
Probability features of a company-day (lab.events()): for each of the six families, the mean over the day's claims of that
family of the fold-aware z-score of p (against the earlier claims of the same family and issue year, at least 30); a family
without a claim or without a z is 0, the centre of a z-score (a neutral fill, no presence indicator). A company-day on which no
family has a z gets no signal from the first two predictors.
PRIMARY (non-negative least squares): unit one company-day; sklearn LinearRegression(positive=True) with an intercept of
car_first (the three-day three-factor abnormal return at the earliest release among the day's claims, realised on first_day2) on
the six features, at least 100 usable training rows; the prediction is the features times the coefficients, without the
intercept. Primary statistic: the slope of car_first on the standardised prediction, errors clustered by company. EXPECTED
SIGN, written before the first run: POSITIVE. The signal is probabilities only and the outcome is the release: it relates to a
seen result (SEEN).
What the constraint assumes: a claim more likely to be fulfilled is, in every family, followed by a better surprise at the
release (the market does not fully expect the fulfilment), so a higher p never goes with a lower release return. What would say
it is wrong: every coefficient zero in every quarter (the signal does not vary, the measure reports not_run), or a zero or
negative slope out of sample; round 1's unconstrained slopes on the release were negative, so this is the likely reading.
Secondaries of the primary: the earlier and the later half (lab.early), the size control log_revenue_q, within the month of the
release (fe="M"); at claim level, the slope of each claim's own release return on its company-day's signal, three-factor (car)
and market-adjusted (car_mkt); a long-short alpha: long the company-days whose signal is above the 2/3 quantile of the signals
of the 365 days before, short those at or below the 1/3 quantile (at least 100 earlier), held from the close of the
company-day's entry day to day +2 of its first release.
SECOND predictor (monotone LightGBM, company-day): LightGBM regressor of car_first on the six probability features
(monotone_constraints +1 each), log_revenue_q and the horizon (the mean over the day's claims of period_end minus t0_date in
days), both unconstrained; num_leaves=4, n_estimators=60, learning_rate=0.05, min_child_samples=100, random_state=0, n_jobs=1,
deterministic; at least 200 training rows. Signal: the prediction minus the prediction with the six probability features set
to 0 (the part that comes from the probabilities). Secondaries: its slope on car_first, plain and within the month.
THIRD predictor (bins, claim level): the mean release return (car, realised on day2) of the earlier claims in the claim's family
and quintile of its fold-aware rank of p (at least 30 earlier claims of the family and issue year), minus the family's mean,
times n / (n + 300) with n the distinct company-days in the bin (the standard deviation of a release return is about 9 pp and a
real difference between bins at most about 0.5 pp: (9 / 0.5) squared is 324); an unseen bin predicts 0; at least 200 training
claims. Secondaries: its slope on car, plain and within the month, and on car_mkt.
The rows are claims that were later resolved (rule 8); no count and no presence indicator is used.
"""

# Why it could work (who is slow to see what): if the market does not fully expect that believable guidance will be met, the
# release that confirms it is a positive surprise, and the release of guidance that p called unlikely a negative one. The
# constraint lets the fit weight the families but not turn the sign, which is what round 1's free fits did between years.

LOOKBACK = 365
SHRINK = 300


def nnls_fit_predict(zc):
    def fit_predict(train, test):
        tr = train.dropna(subset=["car_first"])
        tr = tr[tr.has_z]
        if len(tr) < 100:
            return np.full(len(test), np.nan)
        m = LinearRegression(positive=True).fit(tr[zc].values, tr["car_first"].values)
        return test[zc].values @ m.coef_
    return fit_predict


def lgbm_fit_predict(feats, n_prob):
    def fit_predict(train, test):
        tr = train.dropna(subset=["car_first"])
        if len(tr) < 200:
            return np.full(len(test), np.nan)
        m = LGBMRegressor(num_leaves=4, n_estimators=60, learning_rate=0.05, min_child_samples=100,
                          monotone_constraints=[1] * n_prob + [0] * (len(feats) - n_prob),
                          random_state=0, n_jobs=1, verbose=-1, deterministic=True, force_row_wise=True)
        m.fit(tr[feats].values.astype(float), tr["car_first"].values.astype(float))
        x = test[feats].values.astype(float)
        x0 = x.copy()
        x0[:, :n_prob] = 0.0
        return m.predict(x) - m.predict(x0)
    return fit_predict


def bins_fit_predict(train, test):
    out = np.full(len(test), np.nan)
    tr = train.dropna(subset=["car", "q"])
    if len(tr) < 200:
        return out
    cell = tr.groupby(["family", "q"]).agg(m=("car", "mean"), n=("ev", "nunique"))
    base = tr.groupby("family").car.mean().reindex(cell.index.get_level_values("family")).values
    table = dict(zip(cell.index, ((cell.m - base) * cell.n / (cell.n + SHRINK)).values))
    has_bin = test.q.notna().values
    out[has_bin] = [table.get((f, q), 0.0) for f, q in zip(test.family.values[has_bin], test.q.values[has_bin])]
    return out


def over_time(lab, df, col):
    return lab.pit_standardize(df, col, kind="z", lookback_days=LOOKBACK).replace([np.inf, -np.inf], np.nan).clip(-5, 5)


def run(lab):
    fams = list(lab.FAMILIES)
    zc = ["z_" + f for f in fams]
    feats = zc + ["log_revenue_q", "horizon"]
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["rank"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    c["q"] = np.minimum(np.floor(c["rank"] * 5), 4)
    c["ev"] = c.groupby(["cik", "t0_date"]).ngroup()
    c["hz"] = (c.period_end - c.t0_date).dt.days
    wide = c.groupby(["cik", "t0_date", "family"]).z.mean().unstack("family").reindex(columns=fams)
    wide.columns = zc
    wide["horizon"] = c.groupby(["cik", "t0_date"]).hz.mean()

    e = lab.events().join(wide, on=["cik", "t0_date"])
    e["has_z"] = e[zc].notna().any(axis=1)
    e[zc] = e[zc].fillna(0.0)
    e["pred"] = lab.walk_forward(e, nnls_fit_predict(zc), realized="first_day2", freq="Q", min_train=200)
    e.loc[~e.has_z, "pred"] = np.nan
    e["sig"] = over_time(lab, e, "pred")
    e["leg"] = lab.pit_legs(e, "sig", min_history=100, lookback_days=LOOKBACK)
    e["part"] = lab.walk_forward(e, lgbm_fit_predict(feats, len(zc)), realized="first_day2", freq="Q", min_train=200)
    e.loc[~e.has_z, "part"] = np.nan
    e["sig_lgbm"] = over_time(lab, e, "part")

    c = c.join(e.set_index(["cik", "t0_date"]).sig.rename("sig_day"), on=["cik", "t0_date"])
    c["pred_bin"] = lab.walk_forward(c, bins_fit_predict, realized="day2", freq="Q", min_train=200)
    c["sig_bin"] = over_time(lab, c, "pred_bin")

    early = lab.early(e)
    return {
        "primary": lab.slope(e, "car_first", "sig", realized="first_day2"),
        "secondary": {
            "early_half": lab.slope(e[early], "car_first", "sig", realized="first_day2"),
            "late_half": lab.slope(e[~early], "car_first", "sig", realized="first_day2"),
            "size_control": lab.slope(e, "car_first", "sig", realized="first_day2", controls=["log_revenue_q"]),
            "within_month": lab.slope(e, "car_first", "sig", realized="first_day2", fe="M"),
            "claims_car": lab.slope(c, "car", "sig_day", realized="day2"),
            "claims_car_mkt": lab.slope(c, "car_mkt", "sig_day", realized="day2"),
            "long_short_to_first_release": lab.long_short(e, "leg", entry="entry_day", last="first_day2"),
            "lgbm_monotone": lab.slope(e, "car_first", "sig_lgbm", realized="first_day2"),
            "lgbm_monotone_within_month": lab.slope(e, "car_first", "sig_lgbm", realized="first_day2", fe="M"),
            "bins": lab.slope(c, "car", "sig_bin", realized="day2"),
            "bins_within_month": lab.slope(c, "car", "sig_bin", realized="day2", fe="M"),
            "bins_car_mkt": lab.slope(c, "car_mkt", "sig_bin", realized="day2"),
        },
    }
