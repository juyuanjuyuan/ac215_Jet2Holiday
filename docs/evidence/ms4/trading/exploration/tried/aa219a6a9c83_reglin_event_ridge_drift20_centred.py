"""Company-day Ridge as reglin_event_ridge_drift20, each block's predictions centred and scaled on its own training rows."""
import numpy as np
from sklearn.linear_model import Ridge

NAME = "reglin_event_ridge_drift20_centred"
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
standardised columns. Inside fit_predict every column is standardised with the mean and standard deviation of the training
rows, cut to +-5, and a missing value is set to the training mean (presence of a family is not part of the signal; no count
is a feature).
Model: sklearn Ridge, penalty fixed by argument at (number of features) / 0.005 (a prior of half a per cent of explained
variance). The training target is the outcome cut at the 1% and 99% quantiles of the training rows (a copy). lab.walk_forward
with quarterly blocks, realized = the window's last day, at least 500 training company-days.
The one difference from the parent: a block's predictions have the mean of the fitted values on its training rows subtracted
and are divided by their standard deviation. The parent's prediction holds the intercept of its block (the mean outcome of
all earlier company-days), which moves from block to block by about as much as the shrunk coefficients spread the company-days
inside a block; a z-score over the 365 days before then ranks blocks against each other on the past mean abnormal return,
which is not what the features say. This was decided on that argument after the parent's run, not on a statistic of this file.
Signal: the centred and scaled prediction as a z-score against those of the company-days of the 365 days before
(pit_standardize, at least 50). Primary: the slope of `drift` on that z-score, errors clustered by company.
Secondary: the same slope on the two halves of lab.early, with the control log_revenue_q, and with the market-adjusted
outcome; and the alpha of long the company-days whose z-score is above the 2/3 quantile of the z-scores of the 365 days before
and short those at or below the 1/3 quantile (at least 100), held for the 20 sessions (about half of the sessions are dropped
because a leg holds fewer than 10 positions: the alpha is the alpha of the sessions counted).
"""

# Why it could work: as for the parent. How believable a guidance is (the model's p against the base rate, by family) is
# slower information than the guided numbers, and it should matter more where fewer people watch and where the claim is far
# from its resolution; a ridge penalty with a small prior R2 keeps the fit to the well-determined directions of correlated
# features. Centring a block's predictions on its training rows leaves only what the features say about the company-day.

PRIOR_R2 = 0.005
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


def fit_predict(train, test):
    tr = train[train["drift"].notna()]
    y = tr["drift"].to_numpy(dtype=float).copy()
    lo, hi = np.quantile(y, [0.01, 0.99])
    y = np.clip(y, lo, hi)
    xtr, xte = design(tr, test)
    model = Ridge(alpha=xtr.shape[1] / PRIOR_R2, random_state=0)
    model.fit(xtr, y)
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
