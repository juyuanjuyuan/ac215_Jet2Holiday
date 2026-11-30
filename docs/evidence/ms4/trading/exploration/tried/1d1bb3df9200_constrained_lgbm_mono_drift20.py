"""Company-day LightGBM, monotone increasing in the six family z-scores of p (size and horizon free), for the 20 sessions after the entry."""
import numpy as np
from lightgbm import LGBMRegressor

NAME = "constrained_lgbm_mono_drift20"
FAMILY = "constrained_models"
KIND = "slope"
SEEN = ""
PARENT = "constrained_nnls_drift20"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Features: (1) six probability features, one per family: the mean over the day's
claims of that family of the fold-aware z-score of p (the claim's p against the earlier claims of the same family and issue
year, at least 30 of them); a family without a claim that day, or without a z yet, is 0, the centre of a z-score (a neutral
fill; under a monotone constraint the model cannot single out the value 0). (2) log_revenue_q. (3) the horizon: the mean over
the day's claims of period_end minus t0_date in days (missing when no claim of the day has a period end). Missing size or
horizon is left to LightGBM's own handling.
Fit: walk-forward by calendar quarter of t0 (lab.walk_forward, freq="Q", min_train=200, at least 200 training rows with a
return). For each quarter a LightGBM regressor of the 20-session return on the eight features, on the company-days whose
20-session window ended strictly before the quarter's first day: monotone_constraints = +1 on each of the six probability
features and 0 on size and horizon; num_leaves=4, n_estimators=60, learning_rate=0.05, min_child_samples=100, no subsampling,
random_state=0, n_jobs=1, deterministic. The values were fixed by argument before the first run: the effect looked for is a
fraction of a percentage point, so the trees are small, the leaves hold at least 100 company-days and the boosting is short.
Signal (primary): the part of the prediction that comes from the probabilities: the model's prediction for the company-day minus
its prediction for the same size and horizon with the six probability features set to 0. By the constraint it never falls when
a z rises. A company-day on which no family has a z gets no signal. The signal is standardised over time: a z-score against
the signals of the 365 days before the row's t0 (at least 50), limited to -5 to 5; a history that does not vary gives no signal.
The full prediction (size and horizon included), standardised the same way, is a secondary: it shows what size and horizon add,
which is not what this family asks.
Outcome: the abnormal return of sessions 1 to 20 after the close of the company-day's entry day (the latest among its claims),
betas-only three-factor model (ff3b). The resolving release falls inside this window for about 2% of the claims.
Primary: the slope of that return on the standardised probability part, errors clustered by company. EXPECTED SIGN, written
before the first run: POSITIVE.
What the constraint assumes: given size and horizon, a higher probability of fulfilment in any family never goes with a lower
return over the next 20 sessions, but the relation need not be linear and may differ by size and horizon. What would say the
assumption is wrong: (a) the trees never split on a probability feature, so the probability part is 0 everywhere and the
measure reports not_run; (b) a zero or negative slope out of sample; (c) a slope that is there only without the month effect.
Secondary: the primary on the earlier and the later half (lab.early), with the size control, within the month of the outcome
(fe="M"), on the market-adjusted return, with a control for the stock's market-adjusted return of sessions -250 to -30 before
the entry day; the slope on the standardised full prediction; and a long-short alpha: long the company-days whose standardised
probability part is above the 2/3 quantile of those of the 365 days before, short those at or below the 1/3 quantile (at least
100 earlier), held from the entry close for 20 sessions (sessions on which a leg holds fewer than 10 positions are left out,
which is most sessions between earnings seasons).
The rows are claims that were later resolved (rule 8); no count and no presence indicator is used.
"""

# Why it could work (who is slow to see what): as in constrained_nnls_drift20, the market may price how believable a guidance
# statement is more slowly than the number in it. A linear fit forces the same effect everywhere; the believability of
# guidance may matter only at the low end (statements that will probably be missed) or only for small companies with few
# analysts. A monotone tree can find that and still cannot learn a negative sign from one bad year.

LOOKBACK = 365


def make_fit_predict(feats, n_prob, part):
    def fit_predict(train, test):
        tr = train.dropna(subset=["drift"])
        if len(tr) < 200:
            return np.full(len(test), np.nan)
        m = LGBMRegressor(num_leaves=4, n_estimators=60, learning_rate=0.05, min_child_samples=100,
                          monotone_constraints=[1] * n_prob + [0] * (len(feats) - n_prob),
                          random_state=0, n_jobs=1, verbose=-1, deterministic=True, force_row_wise=True)
        m.fit(tr[feats].values.astype(float), tr["drift"].values.astype(float))
        x = test[feats].values.astype(float)
        full = m.predict(x)
        if part == "full":
            return full
        x0 = x.copy()
        x0[:, :n_prob] = 0.0
        return full - m.predict(x0)
    return fit_predict


def run(lab):
    fams = list(lab.FAMILIES)
    zc = ["z_" + f for f in fams]
    feats = zc + ["log_revenue_q", "horizon"]
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["hz"] = (c.period_end - c.t0_date).dt.days
    wide = c.groupby(["cik", "t0_date", "family"]).z.mean().unstack("family").reindex(columns=fams)
    wide.columns = zc
    wide["horizon"] = c.groupby(["cik", "t0_date"]).hz.mean()

    e = lab.events().join(wide, on=["cik", "t0_date"])
    e["has_z"] = e[zc].notna().any(axis=1)
    e[zc] = e[zc].fillna(0.0)
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past_year"] = lab.cars(e, "pa", "pb", model="market")

    e["part"] = lab.walk_forward(e, make_fit_predict(feats, len(zc), "prob"), realized="b", freq="Q", min_train=200)
    e.loc[~e.has_z, "part"] = np.nan
    e["full"] = lab.walk_forward(e, make_fit_predict(feats, len(zc), "full"), realized="b", freq="Q", min_train=200)
    e["sig"] = lab.pit_standardize(e, "part", kind="z", lookback_days=LOOKBACK).replace([np.inf, -np.inf], np.nan).clip(-5, 5)
    e["sig_full"] = lab.pit_standardize(e, "full", kind="z", lookback_days=LOOKBACK).replace([np.inf, -np.inf], np.nan).clip(-5, 5)
    e["leg"] = lab.pit_legs(e, "sig", min_history=100, lookback_days=LOOKBACK)

    early = lab.early(e)
    return {
        "primary": lab.slope(e, "drift", "sig", realized="b"),
        "secondary": {
            "early_half": lab.slope(e[early], "drift", "sig", realized="b"),
            "late_half": lab.slope(e[~early], "drift", "sig", realized="b"),
            "size_control": lab.slope(e, "drift", "sig", realized="b", controls=["log_revenue_q"]),
            "within_month": lab.slope(e, "drift", "sig", realized="b", fe="M"),
            "market_adjusted": lab.slope(e, "drift_mkt", "sig", realized="b"),
            "past_year_control": lab.slope(e, "drift", "sig", realized="b", controls=["past_year"]),
            "full_prediction": lab.slope(e, "drift", "sig_full", realized="b"),
            "full_prediction_within_month": lab.slope(e, "drift", "sig_full", realized="b", fe="M"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
