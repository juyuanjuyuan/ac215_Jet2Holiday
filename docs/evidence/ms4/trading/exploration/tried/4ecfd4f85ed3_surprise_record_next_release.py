"""The company's running record of verdict surprises (y minus p), as public at t0, against the release return of its later claims."""
NAME = "surprise_record_next_release"
FAMILY = "verdict_surprise"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim, dated on its t0. Signal: `rec`, the mean of the surprise s = y - p over the same company's claims whose verdict
was public (y_known) strictly before the claim's t0 date (lab.pit_history, by company; at least 5 such verdicts, so the signal
exists only for a company with a verdict history: that count is public at t0), as a z-score against the rec of all claims issued
in the 365 days before (lab.pit_standardize, at least 50), so that a year in which every company missed does not move the
signal and one standard deviation stays one unit as histories grow. The signal uses verdict history, not only probabilities.
Outcome and primary: the slope of the market-adjusted abnormal return of day 0 to day +2 of the claim's own resolving release
(`car_mkt`, realised on day2) on that z-score, errors clustered by company. The market-adjusted return is the primary and not
the three-factor one because surprise_claim_drift20_prior showed that the three-factor abnormal return falls with the stock's
return over the year before (the fitted intercept is taken out), and a company's record surely goes with that return; the
three-factor slope is a secondary. Every claim is passed.
Secondaries: (1) the same with `car`. (2, 3) The two halves by t0 (lab.early). (4) With log_revenue_q. (5) With the controls p,
log_revenue_q and `prior` (the market-adjusted return of sessions -249 to -29 before the entry day): the record beyond the
probability and beyond past returns. (6) The record of verdicts alone (the company's fulfilment rate public at t0, same z-score).
(7) The market-adjusted return of sessions 1 to 20 after the entry day on the z-score (the release of the claim itself falls
inside that window for about 2% of the claims). (8) Long the claims whose rec is above the 2/3 quantile of the rec of the claims
of the 365 days before, short those at or below the 1/3 quantile (at least 100), each held from its entry close to the close of
day +2 of its release. (9, 10) A check of the return measure, not a strategy: `car` and `car_mkt` on `prior` alone.
"""

# Why it could work. How a company guides is a habit: one that keeps delivering more than the model expected of it (cautious
# guidance, good execution) tends to do it again. If investors, like the model, do not fully price that habit, the results of
# its later claims still surprise them and the release return is higher after a good record. The other reading, that the
# market knows its sandbaggers, gives zero.


def run(lab):
    c = lab.claims
    c["s"] = c["y"] - c["p"]
    c["rec"] = lab.pit_history(c, "s", "y_known", by="cik", stat="mean", min_history=5)
    c["rec_y"] = lab.pit_history(c, "y", "y_known", by="cik", stat="mean", min_history=5)
    c["z"] = lab.pit_standardize(c, "rec", kind="z", min_history=50, lookback_days=365)
    c["z_y"] = lab.pit_standardize(c, "rec_y", kind="z", min_history=50, lookback_days=365)
    c["leg"] = lab.pit_legs(c, "rec", min_history=100, lookback_days=365)
    c["a"] = lab.shift(c.entry_day, 1)
    c["b"] = lab.shift(c.entry_day, 20)
    c["post20_mkt"] = lab.cars(c, "a", "b", model="market", name="post20_mkt")
    c["w0"] = lab.shift(c.entry_day, -249)
    c["w1"] = lab.shift(c.entry_day, -29)
    c["prior"] = lab.cars(c, "w0", "w1", model="market")
    early = lab.early(c)

    primary = lab.slope(c, "car_mkt", "z", realized="day2")
    secondary = {
        "three_factor": lab.slope(c, "car", "z", realized="day2"),
        "early_half": lab.slope(c[early], "car_mkt", "z", realized="day2"),
        "late_half": lab.slope(c[~early], "car_mkt", "z", realized="day2"),
        "with_size": lab.slope(c, "car_mkt", "z", realized="day2", controls=["log_revenue_q"]),
        "with_p_prior_size": lab.slope(c, "car_mkt", "z", realized="day2", controls=["p", "prior", "log_revenue_q"]),
        "fulfilment_rate_record": lab.slope(c, "car_mkt", "z_y", realized="day2"),
        "next_20_sessions": lab.slope(c, "post20_mkt", "z", realized="b"),
        "long_short_to_release": lab.long_short(c, "leg"),
        "measure_check_three_factor_on_prior": lab.slope(c, "car", "prior", realized="day2"),
        "measure_check_market_adjusted_on_prior": lab.slope(c, "car_mkt", "prior", realized="day2"),
    }
    return {"primary": primary, "secondary": secondary}
