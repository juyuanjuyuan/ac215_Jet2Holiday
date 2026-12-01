"""Walk-forward OLS of the 20-session drift on the market's reaction to a company-day, its excess probability and their product."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

NAME = "linreg_event_reaction"
FAMILY = "linear_regression"
KIND = "slope"
SEEN = ""
PARENT = "linreg_event_excess_drift20"
DESCRIPTION = """
A regression in which the probabilities of a t0 meet the market's reaction to that t0. SEEN is empty because the signal uses
returns and the outcome is a 20-session window that leaves the resolving release out (except for the few company-days
released within 20 sessions, about 2% of the claims).
Unit: one company-day of issue (lab.events()). The row is dated on its entry_day (t0="entry_day" in every helper and
measure), because the signal is complete only at the entry close.
r0: the three-factor abnormal return from the first session on or after the t0 date through the entry day (one session for a
filing before the open, two otherwise), the market's reaction to the filing, known at the entry close.
e: for each claim p - m_b0 (the base rate of its family and issue year), averaged per family and then over the families the
company-day has (no fill is needed, no count is used).
Fit: ordinary least squares with an intercept of drift20 on r0, e and r0 x e, through lab.walk_forward with yearly blocks
(freq="Y", min_train=200, realized="b", t0="entry_day"), on the training rows that have a drift20 and an r0. drift20 is the
three-factor abnormal return over the 20 sessions after the entry close (entry_day+1 to entry_day+20), public on its last day b.
Signal: the part of the fitted prediction that depends on the probabilities, coef_e x e + coef_x x r0 x e (the intercept and
the term in r0 alone are left out, so that a plain continuation or reversal of the reaction is not what is tested),
standardised against the signals of the company-days with an entry day in the 365 days before (lab.pit_standardize, kind z,
min_history 50). A company-day without an r0 has no signal.
Primary: the slope of drift20 on the standardised signal, realised on b, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with r0 as a control; with the
market-adjusted return of the same window as outcome; a long-short alpha with legs from lab.pit_legs of the standardised
signal (2/3 and 1/3 quantiles of the earlier ones, at least 100 earlier), each company-day held from its entry close for 20
sessions. With a 20-session hold many sessions between earnings seasons have fewer than 10 positions in a leg and are left
out: the alpha is the alpha of the sessions counted.
A positive coefficient on the product would mean that the reaction to guidance continues when the guidance is more likely to
be met than its family usually is, and fades when it is less likely; a positive coefficient on e alone, that credible
guidance is followed by a rise whatever the reaction was.
"""

# Why it could work: on the day, investors trade the guided numbers (and the quarter reported with them) and are slow to
# weigh how credible the guidance is. p alone has no direction for the weeks after t0: it says the claim will be met, not
# that it is good news. The reaction supplies the direction: good news that is credible should keep its gain, good news that
# is not should lose part of it. Why it may not: the reaction is mostly about the reported quarter, not about the guidance.

DAY = ["cik", "t0_date"]


def events_with_excess(lab):
    c = lab.claims
    c["e"] = c["p"] - c["m_b0"]
    fam = c.groupby(DAY + ["family"])["e"].mean().reset_index()
    return lab.events().merge(fam.groupby(DAY)["e"].mean().reset_index(), on=DAY, how="left")


def design(df):
    r0, e = np.asarray(df["r0"], dtype=float), np.asarray(df["e"], dtype=float)
    return np.column_stack([r0, e, r0 * e])


def fit_predict(train, test):
    tr = train[train["drift20"].notna() & train["r0"].notna()]
    model = LinearRegression().fit(design(tr), np.asarray(tr["drift20"], dtype=float))
    x = design(test)
    return pd.Series(model.coef_[1] * x[:, 1] + model.coef_[2] * x[:, 2], index=test.index)


def run(lab):
    ev = events_with_excess(lab)
    ev["a0"] = lab.shift(ev.t0_date, 0)
    ev["r0"] = lab.cars(ev, "a0", "entry_day")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift20"] = lab.cars(ev, "a", "b", name="drift20")
    ev["drift20_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift20_mkt")
    ev["pred"] = lab.walk_forward(ev, fit_predict, realized="b", freq="Y", min_train=200, t0="entry_day")
    ev["z"] = lab.pit_standardize(ev, "pred", kind="z", lookback_days=365, min_history=50, t0="entry_day")
    ev["leg"] = lab.pit_legs(ev, "z", t0="entry_day")
    early = lab.early(ev, t0="entry_day")
    d = "entry_day"
    return {
        "primary": lab.slope(ev, "drift20", "z", realized="b", t0=d),
        "secondary": {
            "slope_early_half": lab.slope(ev[early], "drift20", "z", realized="b", t0=d),
            "slope_late_half": lab.slope(ev[~early], "drift20", "z", realized="b", t0=d),
            "slope_size_control": lab.slope(ev, "drift20", "z", realized="b", t0=d, controls=["log_revenue_q"]),
            "slope_reaction_control": lab.slope(ev, "drift20", "z", realized="b", t0=d, controls=["r0"]),
            "slope_market_adjusted": lab.slope(ev, "drift20_mkt", "z", realized="b", t0=d),
            "long_short_20_sessions": lab.long_short(ev, "leg", entry=d, last="b", t0=d),
        },
    }
