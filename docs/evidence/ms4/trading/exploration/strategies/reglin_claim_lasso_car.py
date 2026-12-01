"""Claim-level Lasso (penalty chosen on a time-ordered split of the training rows); outcome: the abnormal return at the release."""
import numpy as np
from sklearn.linear_model import Lasso

NAME = "reglin_claim_lasso_car"
FAMILY = "regularised_linear"
KIND = "slope"
SEEN = ("V6a and V6b of the trading test (Test 1 and Test 2 on the probabilities of the six families, seen on all development "
        "rows): the outcome is the release return and a sparse fit can keep probability columns only; size, horizon and width "
        "are features too, so the rule would allow an empty SEEN, and it is written out of caution")
PARENT = "reglin_claim_ridge_drift20"
DESCRIPTION = """
Unit: one claim. Outcome: `car`, the three-factor abnormal return of day 0 to day +2 of the release that resolves the claim,
realised on day2 (all claims of one release have the same `car`; errors are clustered by company).
Features, all known at t0 (15), the same as reglin_claim_ridge_drift20: of the claim itself dev = p minus m_b0, lhz =
log(1 + horizon in days) with the horizon period_end minus t0_date cut to 0 .. 3 x 365, and width = the guided range as a
share of the level guided ((high - low) / 100 for a quantity in per cent, / 10000 in basis points, / |midpoint| otherwise, cut
to 0 .. 0.5); of its company-day the six p_<family>, p_mean, p_min, p_max (lab.events()); log_revenue_q; and the interactions
dev x log_revenue_q and dev x lhz of the standardised columns. Every column is standardised with the mean and standard
deviation of the rows the model is fitted on, cut to +-5, and a missing value is set to that mean (presence of a family is
not part of the signal; no count is a feature; a company-day with more claims has more rows in the fit).
Model: sklearn Lasso. The penalty is a share of the smallest penalty at which every coefficient is zero (max |x'y| / n on the
rows fitted), chosen inside fit_predict among 0.9, 0.7, 0.5, 0.35, 0.25, 0.15, 0.1: the training rows are split at the day2
below which 70% of them lie (a release is never on both sides), the model is fitted on the earlier part for each share and
the share with the smallest squared error on the later part is kept (the larger penalty on a tie); the model is then fitted
again on all training rows with that share. The training target is the outcome cut at the 1% and 99% quantiles of the
training rows (a copy). A block's predictions are divided by the standard deviation of the fitted values on its training rows
(after subtracting their mean), because their spread depends on the penalty chosen. lab.walk_forward with quarterly blocks,
realized = day2, at least 1000 training claims.
Signal: the scaled prediction as a z-score against the scaled predictions of the claims of the 365 days before
(pit_standardize, at least 50). Primary: the slope of `car` on the z-score, errors clustered by company.
Secondary: the same slope on the two halves of lab.early, with the control log_revenue_q, and with the market-adjusted
release return `car_mkt`; and the alpha of long the claims whose z-score is above the 2/3 quantile of the z-scores of the 365
days before and short those at or below the 1/3 quantile (at least 100), each held from the close of event_entry_day (the
features use the other claims of the day) to the close of day +2 of its release.
"""

# Why it could work: the return at a release is the surprise against what the market expected. If expectations are anchored on
# the guided numbers whatever the issuer's record, a claim that is unlikely to be fulfilled (p below its base rate) is followed
# by a disappointment at the release that resolves it, and a likely one by relief. That should be stronger for a short horizon
# (less time for the market to learn before the release), for small companies (fewer people watching) and for the families that
# are about cash flows; a sparse fit keeps the few columns for which this holds and drops the rest.

SHARES = (0.9, 0.7, 0.5, 0.35, 0.25, 0.15, 0.1)
DAY = ["p_revenue", "p_gross_margin", "p_capex", "p_nongaap", "p_directional", "p_non_numeric", "p_mean", "p_min", "p_max"]
BASE = DAY + ["dev", "log_revenue_q", "lhz", "width"]
INTER = [("dev", "log_revenue_q"), ("dev", "lhz")]


def add_claim_features(c):
    c["dev"] = c["p"] - c["m_b0"]
    days = (c["period_end"] - c["t0_date"]).dt.days.astype(float)
    c["lhz"] = np.log1p(days.clip(lower=0.0, upper=3.0 * 365.0))
    q = c["quantity"].fillna("").astype(str)
    span = (c["guided_high"] - c["guided_low"]).abs()
    mid = ((c["guided_high"] + c["guided_low"]) / 2.0).abs()
    rel = span / mid.where(mid > 0)
    width = rel.where(~q.str.contains("pct"), span / 100.0)
    width = width.where(~q.str.contains("bps"), span / 10000.0)
    c["width"] = width.clip(lower=0.0, upper=0.5)
    return c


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
    top = float(np.max(np.abs(x.T @ (y - y.mean())))) / len(y)
    model = Lasso(alpha=max(share * top, 1e-12), max_iter=100000, tol=1e-8, random_state=0)
    model.fit(x, y)
    return model


def fit_predict(train, test):
    tr = train[train["car"].notna()].sort_values(["day2", "t0_date", "claim_id"], kind="mergesort")
    y = tr["car"].to_numpy(dtype=float).copy()
    lo, hi = np.quantile(y, [0.01, 0.99])
    y = np.clip(y, lo, hi)
    cut = tr["day2"].iloc[int(0.7 * len(tr))]
    first = (tr["day2"] < cut).to_numpy()
    xa, xb = design(tr[first], tr[~first])
    best, best_err = SHARES[0], np.inf
    for share in SHARES:
        err = float(np.mean((y[~first] - fit_share(xa, y[first], share).predict(xb)) ** 2))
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
    c = add_claim_features(lab.claims)
    c = c.join(e.set_index(["cik", "t0_date"])[DAY], on=["cik", "t0_date"])
    c["pred"] = lab.walk_forward(c, fit_predict, realized="day2", freq="Q", min_train=1000)
    c["z"] = lab.pit_standardize(c, "pred", kind="z", min_history=50, lookback_days=365)
    c["leg"] = lab.pit_legs(c, "z", min_history=100, lookback_days=365)
    early = lab.early(c)
    secondary = {
        "slope_early": lab.slope(c[early], "car", "z", realized="day2"),
        "slope_late": lab.slope(c[~early], "car", "z", realized="day2"),
        "slope_size_control": lab.slope(c, "car", "z", realized="day2", controls=["log_revenue_q"]),
        "slope_market_adjusted": lab.slope(c, "car_mkt", "z", realized="day2"),
        "long_short_to_release": lab.long_short(c, "leg", entry="event_entry_day"),
    }
    return {"primary": lab.slope(c, "car", "z", realized="day2"), "secondary": secondary}
