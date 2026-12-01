"""Claim: the fold-aware z of p times the market's volatility over the 20 sessions before its issue, against the release return."""
import numpy as np
import pandas as pd

NAME = "regime_vol_p_release"
FAMILY = "market_state"
KIND = "slope"
SEEN = ""
PARENT = "regime_vol_p_drift20"
DESCRIPTION = """
Hypothesis, written with the drift files of this family, before any of them was run: in a volatile market investors discount
all guidance alike and are slow to tell credible guidance from the rest, so a high p is under-priced at t0; if the price does
not catch up before, the correction comes when the claim resolves. Expected sign of the primary: POSITIVE (the slope of the
release return on p is higher for claims issued in a volatile market). The design was fixed before the drift files ran;
nothing was changed after their results were seen.

Unit: one claim. Probability side: `zp`, the claim's p as a z-score against the earlier claims of its own family and issue
year (pit_standardize, by family and fold, at least 30 earlier claims). State side: the standard deviation of the market's
excess return (lab.F mktrf) over the 20 sessions that end on the session before the claim's entry day, as its percentile rank
among the same figure on the 750 sessions before that session (three years; a rank so that one crash cannot carry the
estimate); `state` = that rank minus 0.5, so high = issued in a volatile market, between -0.5 and 0.5. It uses returns only up
to the day before the entry day. Signal: x = zp * state.

Outcome: `car`, the three-day abnormal return at the claim's resolving release, realised on day2. SEEN is empty because the
signal uses market returns next to the probability (the guide's rule); the main effect of zp alone, which is close to the seen
V6b slope, is only a control here.

Primary: the slope of car on x with both main effects (zp, state) as controls, WITHIN THE MONTH of the release (fe="M"),
clustered by company. Chosen before the run: releases bunch in earnings seasons, and a season's common shock times that
season's mean x is a time series that company clustering does not cover; within the month only the comparison of claims
released together is left.

Secondaries: the same slope without the month effect; on the two halves (lab.early); with log_revenue_q; with the
market-adjusted return car_mkt; the slope of car on zp alone among the claims issued in a volatile market (state > 0: all of
them in some years) and among the others, each within the month; and two alphas of positions held from the entry close to the
release (long the top third of the earlier zp, short the bottom third): claims issued in a volatile market only, and every
claim with the legs swapped when state <= 0.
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
    c["state"] = market_state(lab, c.entry_day)
    c["x"] = c.zp * c.state
    main = ["zp", "state"]
    bad = c.state > 0
    leg = lab.pit_legs(c, "zp", min_history=100)
    c["leg_bad"] = pd.Series([v if s else None for v, s in zip(leg, bad)], index=c.index, dtype=object)
    c["leg_signed"] = pd.Series([v if s else SWAP.get(v) for v, s in zip(leg, bad)], index=c.index, dtype=object)
    early = lab.early(c)
    primary = lab.slope(c, "car", "x", realized="day2", controls=main, fe="M")
    secondary = {
        "no_month_effect": lab.slope(c, "car", "x", realized="day2", controls=main),
        "early_half": lab.slope(c[early], "car", "x", realized="day2", controls=main, fe="M"),
        "late_half": lab.slope(c[~early], "car", "x", realized="day2", controls=main, fe="M"),
        "with_size": lab.slope(c, "car", "x", realized="day2", controls=[*main, "log_revenue_q"], fe="M"),
        "market_adjusted": lab.slope(c, "car_mkt", "x", realized="day2", controls=main, fe="M"),
        "zp_when_volatile": lab.slope(c[bad], "car", "zp", realized="day2", fe="M"),
        "zp_otherwise": lab.slope(c[~bad], "car", "zp", realized="day2", fe="M"),
        "long_short_when_volatile": lab.long_short(c, "leg_bad"),
        "long_short_signed_by_state": lab.long_short(c, "leg_signed"),
    }
    return {"primary": primary, "secondary": secondary}
