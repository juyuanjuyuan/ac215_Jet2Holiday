"""The surprise of the company's latest verdicts (y minus p), known a month after a claim is issued, against that claim's release."""
import pandas as pd

NAME = "surprise_latest_next_quarter"
FAMILY = "verdict_surprise"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim, dated on d, the 20th session after its entry day. Guidance is mostly issued with an earnings release, and the
verdicts of the claims that release resolves become public (y_known) two sessions to a few weeks after it, so they are not yet
in a record taken at t0 (surprise_record_next_release). Signal: `latest`, the mean of s = y - p over the same company's claims
whose y_known lies in the 90 days that end on h, the 18th session after the entry day (h itself excluded): the difference of two
lab.pit_history sums of s by company (t0 = h, and t0 = h minus 90 days) over the difference of the two counts; empty without
such a verdict. It is the surprise of the latest quarter's verdicts only, in probability units, not standardised. The signal is
given to the claims that are (i) still open at d (not released by d: ~(day2 <= d)) and (ii) of a short horizon: period_end at
most 100 days after the t0 date, so that the claim's resolving release is the company's next quarterly release (about a third
of the claims). h is two sessions before d so that the release of a claim open at d starts after every verdict in the signal.
Outcome and primary: the slope of the three-factor abnormal return of day 0 to day +2 of the claim's resolving release (`car`,
realised on day2) on `latest`, t0 = d, errors clustered by company. Every claim is passed.
Secondaries: (1) `car_mkt`. (2, 3) The two halves by d (lab.early). (4) With log_revenue_q. (5) With the controls p,
log_revenue_q and `since` (the market-adjusted return of the stock from the entry day to h, which holds the market's reaction to
the release that gave the verdicts). (6) The claims of a longer horizon, open at d. (7) All claims open at d. (8) The latest
verdicts alone, each centred on the base rate of its family and issue year (y - m_b0), short-horizon claims. (9) Long the
short-horizon claims whose `latest` is above the 2/3 quantile of the `latest` of the claims dated in the 365 days before, short
those at or below the 1/3 quantile (at least 100), each entered at the close of d and held to the close of day +2 of its release.
"""

# Why it could work. Surprises come in runs: a company that has just delivered more than expected is more likely to do so
# again next quarter, and prices have long been found to behave as if investors did not see that (part of the drift after an
# earnings surprise arrives at the next announcement: Bernard and Thomas). If the same holds for guidance verdicts, the latest
# surprise predicts the return at the next release with a positive sign. A month after the release everybody has had time to
# read it, so whatever is left is not a reading delay.


def run(lab):
    c = lab.claims
    c["s"] = c["y"] - c["p"]
    c["s_base"] = c["y"] - c["m_b0"]
    c["h"] = lab.shift(c.entry_day, 18)
    c["d"] = lab.shift(c.entry_day, 20)
    c["h0"] = c["h"] - pd.Timedelta(days=90)
    c["since"] = lab.cars(c, "entry_day", "h", model="market")

    def latest(col):
        hist = {(stat, t0): lab.pit_history(c, col, "y_known", by="cik", stat=stat, t0=t0)
                for stat in ("sum", "count") for t0 in ("h", "h0")}
        n = hist["count", "h"].fillna(0) - hist["count", "h0"].fillna(0)
        total = hist["sum", "h"].fillna(0) - hist["sum", "h0"].fillna(0)
        return (total / n.where(n >= 1)).where(n >= 1)

    unreleased = ~(c["day2"] <= c["d"])
    short = (c["period_end"] - c["t0_date"]) <= pd.Timedelta(days=100)
    c["latest_all"] = latest("s").where(unreleased)
    c["x"] = c["latest_all"].where(short)
    c["x_long"] = c["latest_all"].where(~short)
    c["x_base"] = latest("s_base").where(unreleased & short)
    c["leg"] = lab.pit_legs(c, "x", t0="d", min_history=100, lookback_days=365)
    early = lab.early(c, t0="d")

    kw = {"realized": "day2", "t0": "d"}
    primary = lab.slope(c, "car", "x", **kw)
    secondary = {
        "market_adjusted": lab.slope(c, "car_mkt", "x", **kw),
        "early_half": lab.slope(c[early], "car", "x", **kw),
        "late_half": lab.slope(c[~early], "car", "x", **kw),
        "with_size": lab.slope(c, "car", "x", controls=["log_revenue_q"], **kw),
        "with_p_since_size": lab.slope(c, "car", "x", controls=["p", "since", "log_revenue_q"], **kw),
        "long_horizon": lab.slope(c, "car", "x_long", **kw),
        "all_horizons": lab.slope(c, "car", "latest_all", **kw),
        "verdict_minus_base_rate": lab.slope(c, "car", "x_base", **kw),
        "long_short_to_release": lab.long_short(c, "leg", entry="d", last="day2", t0="d"),
    }
    return {"primary": primary, "secondary": secondary}
