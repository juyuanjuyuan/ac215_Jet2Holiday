"""Company-day least squares with non-negative coefficients on the six family z-scores of p, for the 20 sessions after the entry."""
import numpy as np
from sklearn.linear_model import LinearRegression

NAME = "constrained_nnls_drift20"
FAMILY = "constrained_models"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Features: for each of the six families, the mean over the day's claims of that
family of the fold-aware z-score of p (the claim's p against the earlier claims of the same family and the same issue year, at
least 30 of them). A family without a claim that day, or whose claims have no z yet, is 0, the centre of a z-score (a neutral
fill, not a presence signal: z is centred, so 0 says "average", and the coefficients cannot be negative). A company-day on which
no family has a z gets no signal and is not a training row.
Fit: walk-forward by calendar quarter of t0 (lab.walk_forward, freq="Q", min_train=200, at least 100 usable training rows). For
each quarter, sklearn LinearRegression(positive=True) with an intercept, of the 20-session return on the six features, on the
company-days whose 20-session window ended strictly before the quarter's first day. The prediction is the six features times the
coefficients, WITHOUT the intercept (the intercept is the mean of earlier returns, a market-timing term that is not about p).
The prediction is then standardised over time: a z-score against the predictions of the 365 days before the row's t0 (at least
50), limited to the range -5 to 5 (after a quarter in which the fit was nearly constant, the first predictions of the next fit
are many standard deviations of that history; the limit is fixed here and was not chosen on a result). A history of predictions
that does not vary gives no signal.
Outcome: the abnormal return of sessions 1 to 20 after the close of the company-day's entry day (the latest entry day among its
claims), betas-only three-factor model (ff3b). The resolving release falls inside this window for about 2% of the claims.
Primary: the slope of that return on the standardised prediction, errors clustered by company. EXPECTED SIGN, written before the
first run: POSITIVE.
What the constraint assumes: a claim that is more likely to be fulfilled is, in every family, good news that the market takes up
too slowly, so a higher p never goes with a lower later return; the fit may only choose how much each family counts, not a sign.
What would say the assumption is wrong: (a) every coefficient is zero in every quarter, so the signal does not vary and the
measure reports not_run; (b) a negative or zero slope out of sample (the non-negative weights found on earlier rows do not carry
over); (c) a slope that is positive only without the month effect.
Secondary: the same slope on the earlier and the later half (lab.early), with the size control log_revenue_q, within the month
of the outcome (fe="M"), on the market-adjusted return of the same window, with a control for the stock's market-adjusted return
of sessions -250 to -30 before the entry day, and a long-short alpha: long the company-days whose standardised prediction is
above the 2/3 quantile of the standardised predictions of the 365 days before, short those at or below the 1/3 quantile (at least
100 earlier), each held from the entry close for 20 sessions. Between earnings seasons a leg holds fewer than 10 positions and
those sessions are left out: the alpha is the alpha of the sessions counted.
The rows are claims that were later resolved (rule 8); no count and no presence indicator is used.
"""

# Why it could work (who is slow to see what): the market reads the number in a guidance statement on the day, but how far the
# statement can be believed takes longer to judge; analysts revise over the following weeks. p is a public, point-in-time
# estimate of exactly that. If credibility is priced slowly, company-days with credible guidance drift up against company-days
# with guidance that will probably be missed. Round 1's free fits changed sign from year to year; this fit cannot.

LOOKBACK = 365


def make_fit_predict(zc):
    def fit_predict(train, test):
        tr = train.dropna(subset=["drift"])
        tr = tr[tr.has_z]
        if len(tr) < 100:
            return np.full(len(test), np.nan)
        m = LinearRegression(positive=True).fit(tr[zc].values, tr["drift"].values)
        return test[zc].values @ m.coef_
    return fit_predict


def run(lab):
    fams = list(lab.FAMILIES)
    zc = ["z_" + f for f in fams]
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    wide = c.groupby(["cik", "t0_date", "family"]).z.mean().unstack("family").reindex(columns=fams)
    wide.columns = zc

    e = lab.events().join(wide, on=["cik", "t0_date"])
    e["has_z"] = e[zc].notna().any(axis=1)
    e[zc] = e[zc].fillna(0.0)
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past_year"] = lab.cars(e, "pa", "pb", model="market")

    e["pred"] = lab.walk_forward(e, make_fit_predict(zc), realized="b", freq="Q", min_train=200)
    e.loc[~e.has_z, "pred"] = np.nan
    e["sig"] = lab.pit_standardize(e, "pred", kind="z", lookback_days=LOOKBACK).replace([np.inf, -np.inf], np.nan).clip(-5, 5)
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
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
