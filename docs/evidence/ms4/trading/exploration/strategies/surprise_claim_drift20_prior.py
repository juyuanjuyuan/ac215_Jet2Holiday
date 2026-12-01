"""The verdict surprise against the 20 sessions after the verdict, net of the stock's own return over the year before."""
NAME = "surprise_claim_drift20_prior"
FAMILY = "verdict_surprise"
KIND = "slope"
SEEN = ""
PARENT = "surprise_claim_drift20"
DESCRIPTION = """
A check of surprise_claim_drift20, written after its search run (slope -0.79 pp per standard deviation, t -3.52, against -0.29 pp,
t -1.23, with the market-adjusted return of the same window and alphas near zero). Same unit, dating, signal and outcome: one
claim dated on y_known, s = y - p, the three-factor abnormal return of sessions 1 to 20 after y_known (`drift`, realised on its
last session b). New: `prior`, the market-adjusted return of the stock over sessions -249 to -29 before y_known (the sessions the
three-factor betas of the window are fitted on, public long before y_known). Companies that miss guidance have usually had a bad
year; if the three-factor abnormal return of a 20-session window turns a bad year into a positive abnormal return (through the
intercept or the betas of that fit), the parent's slope is a property of the return model and not of the verdict.
Primary: the slope of drift on s with the controls prior, the release reaction (three-factor abnormal return of day 0 to day +2,
from lab.cars) and log_revenue_q; t0 = y_known, errors clustered by company. Every claim is passed.
Secondaries: (1) drift on prior alone and (2) the market-adjusted return of the same window on prior alone: if (1) is strongly
negative and (2) is not, the three-factor window reverses the prior year by construction. (3) s with prior as the only control.
(4) The market-adjusted window on s with the three controls. (5, 6) The primary on the two halves by y_known (lab.early).
(7) The parent's long-short alpha of claims (legs from the earlier s, 20 sessions), unchanged, for the record.
"""

# Why: the parent found a reversal where drift was expected, only with the three-factor return and mostly in the earlier half.
# Before a reversal after guidance misses is believed, it must survive the plainest other reading: past losers bounce in this
# return measure whatever their verdict.


def run(lab):
    c = lab.claims
    c["s"] = c["y"] - c["p"]
    c["e"] = lab.shift(c.y_known, 0)
    c["a"] = lab.shift(c.y_known, 1)
    c["b"] = lab.shift(c.y_known, 20)
    c["w0"] = lab.shift(c.y_known, -249)
    c["w1"] = lab.shift(c.y_known, -29)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    c["prior"] = lab.cars(c, "w0", "w1", model="market")
    c["reaction"] = lab.cars(c, "day0", "day2")
    c["leg"] = lab.pit_legs(c, "s", t0="y_known", min_history=100)
    early = lab.early(c, t0="y_known")

    kw = {"realized": "b", "t0": "y_known"}
    full = ["prior", "reaction", "log_revenue_q"]
    primary = lab.slope(c, "drift", "s", controls=full, **kw)
    secondary = {
        "prior_alone_three_factor": lab.slope(c, "drift", "prior", **kw),
        "prior_alone_market_adjusted": lab.slope(c, "drift_mkt", "prior", **kw),
        "s_given_prior": lab.slope(c, "drift", "s", controls=["prior"], **kw),
        "s_given_controls_market_adjusted": lab.slope(c, "drift_mkt", "s", controls=full, **kw),
        "early_half": lab.slope(c[early], "drift", "s", controls=full, **kw),
        "late_half": lab.slope(c[~early], "drift", "s", controls=full, **kw),
        "long_short_claims": lab.long_short(c, "leg", entry="e", last="b", t0="y_known"),
    }
    return {"primary": primary, "secondary": secondary}
