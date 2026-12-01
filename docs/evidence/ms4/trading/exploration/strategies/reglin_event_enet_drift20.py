"""Company-day ElasticNet (penalty chosen on a time-ordered split of the training rows); outcome: the 20 sessions after the entry close."""
import numpy as np
from sklearn.linear_model import ElasticNet

NAME = "reglin_event_enet_drift20"
FAMILY = "regularised_linear"
KIND = "slope"
SEEN = ""
PARENT = "reglin_event_ridge_drift20"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()), entered at the close of its entry day (the latest entry day of its claims).
Outcome: `drift`, the three-factor abnormal return of the 20 sessions after the entry close (sessions +1 to +20), realised on
the 20th. The resolving release of a claim falls inside such a window for about 2% of the claims.
Features, all known at t0 (15), the same as reglin_event_ridge_drift20: the six p_<family> of the company-day; p_mean, p_min,
p_max; dev = the mean over the day's claims of p minus m_b0; log_revenue_q; lhz = the mean over the day's claims of
log(1 + horizon in days), the horizon being period_end minus t0_date cut to 0 .. 3 x 365; width = the mean over the day's
numeric claims of the guided range as a share of the level guided ((high - low) / 100 for a quantity in per cent, / 10000 in
basis points, / |midpoint| otherwise, cut to 0 .. 0.5); and the interactions dev x log_revenue_q and dev x lhz of the
standardised columns. Every column is standardised with the mean and standard deviation of the rows the model is fitted on,
cut to +-5, and a missing value is set to that mean (presence of a family is not part of the signal; no count is a feature).
Model: sklearn ElasticNet with l1_ratio 0.5. The penalty is a share of the smallest penalty at which every coefficient is
zero (max |x'y| / (n x l1_ratio) on the rows fitted), chosen inside fit_predict among 0.9, 0.7, 0.5, 0.35, 0.25, 0.15, 0.1:
the training rows are ordered by the day their outcome became public, the model is fitted on the first 70% for each share and
the share with the smallest squared error on the last 30% is kept (the larger penalty on a tie); the model is then fitted
again on all training rows with that share. The share is below 1, so at least one coefficient is not zero. The training target
is the outcome cut at the 1% and 99% quantiles of the training rows (a copy). Because the spread of the predictions depends
on the penalty chosen, a block's predictions are divided by the standard deviation of the fitted values on its training rows
(after subtracting their mean). lab.walk_forward with quarterly blocks, realized = the window's last day, at least 500
training company-days.
Signal: that scaled prediction as a z-score against the scaled predictions of the company-days of the 365 days before
(pit_standardize, at least 50). Primary: the slope of `drift` on the z-score, errors clustered by company.
Secondary: the same slope on the two halves of lab.early, with the control log_revenue_q, and with the market-adjusted
outcome; and the alpha of long the company-days whose z-score is above the 2/3 quantile of the z-scores of the 365 days before
and short those at or below the 1/3 quantile (at least 100), held for the 20 sessions (about half of the sessions are dropped
because a leg holds fewer than 10 positions: the alpha is the alpha of the sessions counted).
"""

# Why it could work: as for the Ridge model (how believable a guidance is reaches prices more slowly than the guided numbers).
# The Ridge keeps all fifteen correlated features; if only one or two of them carry anything (say the probability of the
# revenue range, or the mean against the base rate), a sparse fit drops the others instead of spreading noise over them, and
# a penalty chosen on the most recent third of the training rows adapts to how much there is to find.

L1_RATIO = 0.5
SHARES = (0.9, 0.7, 0.5, 0.35, 0.25, 0.15, 0.1)
BASE = ["p_revenue", "p_gross_margin", "p_capex", "p_nongaap", "p_directional", "p_non_numeric", "p_mean", "p_min", "p_max",
        "dev", "log_revenue_q", "lhz", "width"]
INTER = [("dev", "log_revenue_q"), ("dev", "lhz")]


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


def fit_share(x, y, share):
    top = float(np.max(np.abs(x.T @ (y - y.mean())))) / (len(y) * L1_RATIO)
    model = ElasticNet(alpha=max(share * top, 1e-12), l1_ratio=L1_RATIO, max_iter=100000, tol=1e-8, random_state=0)
    model.fit(x, y)
    return model


def fit_predict(train, test):
    tr = train[train["drift"].notna()].sort_values(["b", "t0_date", "cik"], kind="mergesort")
    y = tr["drift"].to_numpy(dtype=float).copy()
    lo, hi = np.quantile(y, [0.01, 0.99])
    y = np.clip(y, lo, hi)
    k = int(0.7 * len(tr))
    xa, xb = design(tr.iloc[:k], tr.iloc[k:])
    best, best_err = SHARES[0], np.inf
    for share in SHARES:
        err = float(np.mean((y[k:] - fit_share(xa, y[:k], share).predict(xb)) ** 2))
        if err < best_err:
            best, best_err = share, err
    xtr, xte = design(tr, test)
    model = fit_share(xtr, y, best)
    fitted = model.predict(xtr)
    scale = float(fitted.std())
    scale = scale if scale > 0 else 1.0
    return (model.predict(xte) - float(fitted.mean())) / scale


def run(lab):
    e = lab.events()
    f = claim_features(lab.claims).groupby(["cik", "t0_date"])[["dev", "lhz", "width"]].mean()
    e = e.join(f, on=["cik", "t0_date"])
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pred"] = lab.walk_forward(e, fit_predict, realized="b", freq="Q", min_train=500)
    e["z"] = lab.pit_standardize(e, "pred", kind="z", min_history=50, lookback_days=365)
    e["leg"] = lab.pit_legs(e, "z", min_history=100, lookback_days=365)
    early = lab.early(e)
    secondary = {
        "slope_early": lab.slope(e[early], "drift", "z", realized="b"),
        "slope_late": lab.slope(e[~early], "drift", "z", realized="b"),
        "slope_size_control": lab.slope(e, "drift", "z", realized="b", controls=["log_revenue_q"]),
        "slope_market_adjusted": lab.slope(e, "drift_mkt", "z", realized="b"),
        "long_short_20_sessions": lab.long_short(e, "leg", entry="entry_day", last="b"),
    }
    return {"primary": lab.slope(e, "drift", "z", realized="b"), "secondary": secondary}
