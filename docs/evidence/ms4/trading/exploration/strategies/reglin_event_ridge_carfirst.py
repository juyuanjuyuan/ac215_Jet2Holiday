"""Company-day Ridge on the probabilities of one t0 with size, horizon and width; outcome: the return at the first release."""
import numpy as np
from sklearn.linear_model import Ridge

NAME = "reglin_event_ridge_carfirst"
FAMILY = "regularised_linear"
KIND = "slope"
SEEN = ("V6a and V6b of the trading test (Test 1 and Test 2 on the probabilities of the six families, seen on all development "
        "rows): the outcome is a release return and most features are probability columns of the company-day; size, horizon "
        "and width are features too, so the rule would allow an empty SEEN, and it is written out of caution")
PARENT = "reglin_event_ridge_drift20"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()), entered at the close of its entry day (the latest entry day of its claims).
Outcome: `car_first`, the three-factor abnormal return of day 0 to day +2 of the earliest release among the day's claims that
the lab holds, realised on first_day2.
Features, all known at t0 (15), the same as reglin_event_ridge_drift20: the six p_<family> of the company-day; p_mean, p_min,
p_max; dev = the mean over the day's claims of p minus m_b0; log_revenue_q; lhz = the mean over the day's claims of
log(1 + horizon in days), the horizon being period_end minus t0_date cut to 0 .. 3 x 365; width = the mean over the day's
numeric claims of the guided range as a share of the level guided ((high - low) / 100 for a quantity in per cent, / 10000 in
basis points, / |midpoint| otherwise, cut to 0 .. 0.5); and the interactions dev x log_revenue_q and dev x lhz of the
standardised columns. Inside fit_predict every column is standardised with the mean and standard deviation of the training
rows, cut to +-5, and a missing value is set to the training mean (presence of a family is not part of the signal; no count
is a feature).
Model: sklearn Ridge, penalty fixed by argument at (number of features) / 0.005, the penalty of a prior under which the
features together explain half a per cent of the variance of the outcome. The training target is the outcome cut at the 1%
and 99% quantiles of the training rows (a copy). lab.walk_forward with quarterly blocks, realized = first_day2, at least 300
training company-days.
Signal: the prediction as a z-score against the predictions of the company-days of the 365 days before (pit_standardize, at
least 50). Primary: the slope of `car_first` on that z-score, errors clustered by company.
Secondary: the same slope on the two halves of lab.early, with the control log_revenue_q, and on `car_mean` (the mean over
the day's distinct releases, realised on last_day2); the alpha of long the company-days whose z-score is above the 2/3
quantile of the z-scores of the 365 days before and short those at or below the 1/3 quantile (at least 100), each held from
the entry close to the close of day +2 of its first release; and the slope of `car_first` on each of four single features
(dev, log_revenue_q, lhz, width) on each half, to show which carry anything and whether they are stable (they describe; they
are not strategies).
"""

# Why it could work: the return at a release is the surprise against what the market expected. If expectations are anchored on
# the guided numbers whatever the issuer's record, a company-day whose claims are unlikely to be fulfilled is followed by a
# disappointment at the next release, and a believable one by relief; the families need not weigh alike, and the effect
# should be larger for small companies and differ with the horizon. A ridge penalty with a small prior R2 keeps the fit to the
# well-determined directions of fifteen strongly correlated features.

PRIOR_R2 = 0.005
BASE = ["p_revenue", "p_gross_margin", "p_capex", "p_nongaap", "p_directional", "p_non_numeric", "p_mean", "p_min", "p_max",
        "dev", "log_revenue_q", "lhz", "width"]
INTER = [("dev", "log_revenue_q"), ("dev", "lhz")]
SINGLE = ["dev", "log_revenue_q", "lhz", "width"]


def claim_features(c):
    out = c[["cik", "t0_date"]].copy()
    out["dev"] = c["p"] - c["m_b0"]
    days = (c["period_end"] - c["t0_date"]).dt.days.astype(float)
    out["lhz"] = np.log1p(days.clip(lower=0.0, upper=3.0 * 365.0))
    q = c["quantity"].fillna("").astype(str)
    span = (c["guided_high"] - c["guided_low"]).abs()
    mid = ((c["guided_high"] + c["guided_low"]) / 2.0).abs()
    rel = span / mid.where(mid > 0)
    width = rel.where(~q.str.contains("pct"), span / 100.0)
    width = width.where(~q.str.contains("bps"), span / 10000.0)
    out["width"] = width.clip(lower=0.0, upper=0.5)
    return out


def design(tr, te):
    mu = tr[BASE].mean()
    sd = tr[BASE].std(ddof=0)
    sd = sd.where(sd > 0, 1.0)
    ztr = ((tr[BASE] - mu) / sd).clip(lower=-5.0, upper=5.0).fillna(0.0)
    zte = ((te[BASE] - mu) / sd).clip(lower=-5.0, upper=5.0).fillna(0.0)
    for a, b in INTER:
        name = a + "_x_" + b
        prod = ztr[a] * ztr[b]
        m, s = float(prod.mean()), float(prod.std(ddof=0))
        s = s if s > 0 else 1.0
        ztr[name] = ((prod - m) / s).clip(lower=-5.0, upper=5.0)
        zte[name] = ((zte[a] * zte[b] - m) / s).clip(lower=-5.0, upper=5.0)
    return ztr.to_numpy(dtype=float), zte.to_numpy(dtype=float)


def fit_predict(train, test):
    tr = train[train["car_first"].notna()]
    y = tr["car_first"].to_numpy(dtype=float).copy()
    lo, hi = np.quantile(y, [0.01, 0.99])
    y = np.clip(y, lo, hi)
    xtr, xte = design(tr, test)
    model = Ridge(alpha=xtr.shape[1] / PRIOR_R2, random_state=0)
    model.fit(xtr, y)
    return model.predict(xte)


def run(lab):
    e = lab.events()
    f = claim_features(lab.claims).groupby(["cik", "t0_date"])[["dev", "lhz", "width"]].mean()
    e = e.join(f, on=["cik", "t0_date"])
    e["pred"] = lab.walk_forward(e, fit_predict, realized="first_day2", freq="Q", min_train=300)
    e["z"] = lab.pit_standardize(e, "pred", kind="z", min_history=50, lookback_days=365)
    e["leg"] = lab.pit_legs(e, "z", min_history=100, lookback_days=365)
    early = lab.early(e)
    first, second = e[early], e[~early]
    secondary = {
        "slope_early": lab.slope(first, "car_first", "z", realized="first_day2"),
        "slope_late": lab.slope(second, "car_first", "z", realized="first_day2"),
        "slope_size_control": lab.slope(e, "car_first", "z", realized="first_day2", controls=["log_revenue_q"]),
        "slope_car_mean": lab.slope(e, "car_mean", "z", realized="last_day2"),
        "long_short_to_first_release": lab.long_short(e, "leg", entry="entry_day", last="first_day2"),
    }
    for col in SINGLE:
        secondary["feature_" + col + "_early"] = lab.slope(first, "car_first", col, realized="first_day2")
        secondary["feature_" + col + "_late"] = lab.slope(second, "car_first", col, realized="first_day2")
    return {"primary": lab.slope(e, "car_first", "z", realized="first_day2"), "secondary": secondary}
