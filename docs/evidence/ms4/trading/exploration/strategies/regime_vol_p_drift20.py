"""Company-day: the fold-aware z of p times the market's volatility over the previous 20 sessions, against the next 20 sessions."""
import numpy as np
import pandas as pd

NAME = "regime_vol_p_drift20"
FAMILY = "market_state"
KIND = "slope"
SEEN = ""
PARENT = "regime_fall_p_drift20"
DESCRIPTION = """
Hypothesis, written with the fall-state file of this family, before either was run: in a volatile market investors are busy
with the market and discount all guidance alike, so they are slow to tell credible guidance from the rest; a high p is then
under-priced at t0 and the stock drifts up over the next weeks. Expected sign of the primary: POSITIVE (the slope of the drift
on p is higher in a volatile market). The same design as regime_fall_p_drift20 with the other of the two states; nothing else
was changed after that file's result was seen.

Unit: one company-day of issue (lab.events()). Probability side: each claim's p as a z-score against the earlier claims of its
own family and issue year (pit_standardize, by family and fold, at least 30 earlier claims); `zbar` is the mean of these z over
the claims of the company-day (claims without a z are left out; a company-day with none has no signal). State side: the
standard deviation of the market's excess return (lab.F mktrf) over the 20 sessions that end on the session before the
company-day's entry day, as its percentile rank among the same figure on the 750 sessions before that session (three years:
long enough to hold calm and stressed markets, and a rank so that one crash cannot carry the estimate); `state` = that rank
minus 0.5, so high = volatile, between -0.5 and 0.5. It uses returns only up to the day before the entry day. Signal:
x = zbar * state.

Outcome: the abnormal return of sessions 1 to 20 after the entry close, three-factor betas without the intercept (ff3b),
realised on session 20. The release falls inside that span for about 2% of the claims. SEEN is empty because the signal uses
market returns and the window leaves the release out.

Primary: the slope of that return on x with both main effects (zbar, state) as controls, WITHIN THE MONTH of the outcome
(fe="M"), clustered by company. Chosen before the run: the state is the same for every company on a day, so without the month
effect the product also carries (mean zbar of the month) x (state of the month), a pure time series of about 48 points that
company clustering does not cover; within the month only the cross-section of p under that month's state is left, which is
what the hypothesis is about.

Secondaries: the same slope without the month effect; on the two halves (lab.early); with log_revenue_q; with the
market-adjusted return; with the stock's market-adjusted return of sessions -250 to -30 as a control; the slope of the drift
on zbar alone among the company-days of a volatile market (state > 0: all of them in some years) and among the others, each
within the month; and two alphas of positions held for the 20 sessions (long the top third of the earlier zbar, short the
bottom third): in the volatile state only, and in every state with the legs swapped when state <= 0. With a 20-session hold
many sessions are left out as thin.
"""

SPAN = 20        # sessions of market return that make the state
HISTORY = 750    # sessions of its own history the state is ranked against
SWAP = {"long": "short", "short": "long"}


def market_state(lab, entry):
    raw = lab.F["mktrf"].rolling(SPAN).std()
    rank = raw.rolling(HISTORY + 1).apply(lambda w: np.mean(w[:-1] <= w[-1]), raw=True)
    before = pd.DatetimeIndex(lab.shift(entry, -1))
    return pd.Series(rank.reindex(before).values - 0.5, index=entry.index)


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zp"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    zbar = c.groupby(["cik", "t0_date"])["zp"].mean().rename("zbar")
    e = lab.events().join(zbar, on=["cik", "t0_date"])
    e["state"] = market_state(lab, e.entry_day)
    e["x"] = e.zbar * e.state
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "a", "b", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past"] = lab.cars(e, "pa", "pb", model="market")
    main = ["zbar", "state"]
    bad = e.state > 0
    leg = lab.pit_legs(e, "zbar", min_history=100)
    e["leg_bad"] = pd.Series([v if s else None for v, s in zip(leg, bad)], index=e.index, dtype=object)
    e["leg_signed"] = pd.Series([v if s else SWAP.get(v) for v, s in zip(leg, bad)], index=e.index, dtype=object)
    early = lab.early(e)
    primary = lab.slope(e, "drift", "x", realized="b", controls=main, fe="M")
    secondary = {
        "no_month_effect": lab.slope(e, "drift", "x", realized="b", controls=main),
        "early_half": lab.slope(e[early], "drift", "x", realized="b", controls=main, fe="M"),
        "late_half": lab.slope(e[~early], "drift", "x", realized="b", controls=main, fe="M"),
        "with_size": lab.slope(e, "drift", "x", realized="b", controls=[*main, "log_revenue_q"], fe="M"),
        "market_adjusted": lab.slope(e, "drift_mkt", "x", realized="b", controls=main, fe="M"),
        "with_past_year_return": lab.slope(e, "drift", "x", realized="b", controls=[*main, "past"], fe="M"),
        "zbar_when_volatile": lab.slope(e[bad], "drift", "zbar", realized="b", fe="M"),
        "zbar_otherwise": lab.slope(e[~bad], "drift", "zbar", realized="b", fe="M"),
        "long_short_when_volatile": lab.long_short(e, "leg_bad", last="b"),
        "long_short_signed_by_state": lab.long_short(e, "leg_signed", last="b"),
    }
    return {"primary": primary, "secondary": secondary}
