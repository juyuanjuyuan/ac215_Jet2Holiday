"""Claim-level Ridge on the claim's own probability, horizon and width and the probabilities of its company-day; outcome: 20 sessions."""
import numpy as np
from sklearn.linear_model import Ridge

NAME = "reglin_claim_ridge_drift20"
FAMILY = "regularised_linear"
KIND = "slope"
SEEN = ""
PARENT = "reglin_event_ridge_drift20"
DESCRIPTION = """
Unit: one claim, entered at the close of event_entry_day (the latest entry day among its company's claims of the same t0
date, because the features use the other claims of the day). Outcome: `drift`, the three-factor abnormal return of the 20
sessions after that close (sessions +1 to +20), realised on the 20th; all claims of one company-day have the same outcome, and
errors are clustered by company. The resolving release of a claim falls inside such a window for about 2% of the claims.
Features, all known at t0 (15): of the claim itself dev = p minus m_b0, lhz = log(1 + horizon in days) with the horizon
period_end minus t0_date cut to 0 .. 3 x 365, and width = the guided range as a share of the level guided ((high - low) / 100
for a quantity in per cent, / 10000 in basis points, / |midpoint| otherwise, cut to 0 .. 0.5); of its company-day the six
p_<family>, p_mean, p_min, p_max (lab.events()); log_revenue_q; and two interactions of the standardised columns, dev x
log_revenue_q and dev x lhz. Inside fit_predict every column is standardised with the mean and standard deviation of the
training rows, cut to +-5, and a missing value (a family the day does not have, no period, not numeric, no revenue) is set to
the training mean: presence is not part of the signal and no count is a feature. A company-day with more claims has more rows
in the fit, which is the only way the number of (later resolved) claims enters.
Model: sklearn Ridge, penalty fixed by argument at (number of features) / 0.005 times the mean number of training claims per
training company-day (the outcome repeats within a company-day, so the prior of half a per cent of explained variance is
counted per company-day). The training target is the outcome cut at the 1% and 99% quantiles of the training rows (a copy).
lab.walk_forward with quarterly blocks, realized = the window's last day, at least 1500 training claims.
Signal: the prediction as a z-score against the predictions of the claims of the 365 days before (pit_standardize, at least
50). Primary: the slope of `drift` on that z-score, errors clustered by company.
Secondary: the same slope on the two halves of lab.early, with the control log_revenue_q, and with the market-adjusted
outcome; and the claim-level model brought to the company-day (the mean z-score of the day's claims): its slope on the same
window, and the alpha of long the company-days above the 2/3 quantile of the day scores of the 365 days before and short
those at or below the 1/3 quantile (at least 100), held for the 20 sessions (about half of the sessions are dropped because a
leg holds fewer than 10 positions: the alpha is the alpha of the sessions counted).
"""

# Why it could work: as for the company-day model (how believable a guidance is reaches prices more slowly than the guided
# numbers do). The claim-level fit lets the model learn from the claim's own probability against its base rate, its own horizon
# and its own range, where the company-day model sees only their means: a company-day may hold one believable long-horizon
# revenue range and five routine statements, and the mean hides which is which.

PRIOR_R2 = 0.005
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


def fit_predict(train, test):
    tr = train[train["drift"].notna()]
    y = tr["drift"].to_numpy(dtype=float).copy()
    lo, hi = np.quantile(y, [0.01, 0.99])
    y = np.clip(y, lo, hi)
    xtr, xte = design(tr, test)
    per_day = len(tr) / max(1, len(tr[["cik", "t0_date"]].drop_duplicates()))
    model = Ridge(alpha=per_day * xtr.shape[1] / PRIOR_R2, random_state=0)
    model.fit(xtr, y)
    return model.predict(xte)


def run(lab):
    e = lab.events()
    c = add_claim_features(lab.claims)
    c = c.join(e.set_index(["cik", "t0_date"])[DAY], on=["cik", "t0_date"])
    c["a"], c["b"] = lab.shift(c.event_entry_day, 1), lab.shift(c.event_entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    c["pred"] = lab.walk_forward(c, fit_predict, realized="b", freq="Q", min_train=1500)
    c["z"] = lab.pit_standardize(c, "pred", kind="z", min_history=50, lookback_days=365)
    early = lab.early(c)

    e = e.join(c.groupby(["cik", "t0_date"])["z"].mean().rename("z_day"), on=["cik", "t0_date"])
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift_day"] = lab.cars(e, "a", "b", name="drift_day")
    e["leg"] = lab.pit_legs(e, "z_day", min_history=100, lookback_days=365)
    secondary = {
        "slope_early": lab.slope(c[early], "drift", "z", realized="b"),
        "slope_late": lab.slope(c[~early], "drift", "z", realized="b"),
        "slope_size_control": lab.slope(c, "drift", "z", realized="b", controls=["log_revenue_q"]),
        "slope_market_adjusted": lab.slope(c, "drift_mkt", "z", realized="b"),
        "company_day_slope": lab.slope(e, "drift_day", "z_day", realized="b"),
        "company_day_long_short_20_sessions": lab.long_short(e, "leg", entry="entry_day", last="b"),
    }
    return {"primary": lab.slope(c, "drift", "z", realized="b"), "secondary": secondary}
