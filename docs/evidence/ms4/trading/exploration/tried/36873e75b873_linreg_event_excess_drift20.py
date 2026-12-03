"""Walk-forward OLS of the 20-session abnormal return after a company-day on its probabilities minus the family base rates, pooled."""
import numpy as np
from sklearn.linear_model import LinearRegression

NAME = "linreg_event_excess_drift20"
FAMILY = "linear_regression"
KIND = "slope"
SEEN = ""
PARENT = "linreg_event_drift20"
DESCRIPTION = """
A regression whose coefficients are on p minus the base rate, with fewer coefficients than linreg_event_drift20.
Unit: one company-day of issue (lab.events()). For each claim e = p - m_b0 (m_b0: the base rate of its family and issue
year, a T0 column). Per company-day the mean of e is taken per family, and then two features: e_num, the mean of those family
means over the numeric families the day has (revenue, gross_margin, capex, nongaap), and e_txt, the same over the worded
families (directional, non_numeric). A group the company-day does not have is filled, inside fit_predict, with the mean of
that column over the training rows used in the fit (0 if there is none), so that the presence of a group is not a signal; no
count and no indicator is used, and claims are averaged per family first so that the number of claims does not weigh.
Why pooled: with one coefficient per family and an intercept, subtracting the base rate only re-parameterises the designated
regression. It matters when families share a coefficient (capex has p near 0.34, the others near 0.70 to 0.75), and two
coefficients instead of six are less noise on returns.
Target and outcome: drift20, the three-factor abnormal return over the 20 sessions that follow the company-day's entry close
(entry_day+1 to entry_day+20), public on its last day b. The window leaves the resolving release out except for the few
company-days released within 20 sessions (about 2% of the claims), which is why SEEN is empty. Fit: ordinary least squares with
an intercept through lab.walk_forward with yearly blocks of t0 (freq="Y", min_train=200, realized="b"), training rows without
a target dropped. The prediction is standardised against the predictions of the company-days of the 365 days before
(lab.pit_standardize, kind z, min_history 50).
Primary: the slope of drift20 on the standardised prediction, realised on b, errors clustered by company.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the market-adjusted return of
the same window as outcome; a long-short alpha with legs from lab.pit_legs of the standardised prediction (2/3 and 1/3
quantiles of the earlier ones, at least 100 earlier), each company-day held from its entry close for 20 sessions. With a
20-session hold many sessions between earnings seasons have fewer than 10 positions in a leg and are left out: the alpha is
the alpha of the sessions counted.
A positive coefficient on e_num would mean that after numeric guidance that is more likely to be met than its family usually
is, the share keeps rising for a month; on e_txt the same for worded guidance. The market would know the base rate of a kind
of guidance and be slow to see what is specific to the claim.
"""

# Why it could work: the base rate of a family is common knowledge (most guidance is met; capex guidance as recorded here is
# not), so if anything is priced slowly it is the part of p that is specific to the claim and the company. Numeric and worded
# guidance are kept apart because a guided number is checked against the next report and a worded statement is not.

NUM = ["revenue", "gross_margin", "capex", "nongaap"]
TXT = ["directional", "non_numeric"]
DAY = ["cik", "t0_date"]
COLS = ["e_num", "e_txt"]


def events_with_excess(lab):
    c = lab.claims
    c["e"] = c["p"] - c["m_b0"]
    fam = c.groupby(DAY + ["family"])["e"].mean().reset_index()
    num = fam[fam["family"].isin(NUM)].groupby(DAY)["e"].mean().rename("e_num").reset_index()
    txt = fam[fam["family"].isin(TXT)].groupby(DAY)["e"].mean().rename("e_txt").reset_index()
    return lab.events().merge(num, on=DAY, how="left").merge(txt, on=DAY, how="left")


def fit_predict(train, test):
    tr = train[train["drift20"].notna()]
    fill = tr[COLS].mean().fillna(0.0)
    model = LinearRegression().fit(np.asarray(tr[COLS].fillna(fill), dtype=float), np.asarray(tr["drift20"], dtype=float))
    return model.predict(np.asarray(test[COLS].fillna(fill), dtype=float))


def run(lab):
    ev = events_with_excess(lab)
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift20"] = lab.cars(ev, "a", "b", name="drift20")
    ev["drift20_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift20_mkt")
    ev["pred"] = lab.walk_forward(ev, fit_predict, realized="b", freq="Y", min_train=200)
    ev["z"] = lab.pit_standardize(ev, "pred", kind="z", lookback_days=365, min_history=50)
    ev["leg"] = lab.pit_legs(ev, "z")
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift20", "z", realized="b"),
        "secondary": {
            "slope_early_half": lab.slope(ev[early], "drift20", "z", realized="b"),
            "slope_late_half": lab.slope(ev[~early], "drift20", "z", realized="b"),
            "slope_size_control": lab.slope(ev, "drift20", "z", realized="b", controls=["log_revenue_q"]),
            "slope_market_adjusted": lab.slope(ev, "drift20_mkt", "z", realized="b"),
            "long_short_20_sessions": lab.long_short(ev, "leg", entry="entry_day", last="b"),
        },
    }
