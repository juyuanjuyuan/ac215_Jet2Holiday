"""The verdict surprise of claims outside the headline figures against the market-adjusted return of the 20 sessions after it."""
NAME = "surprise_nonheadline_drift20"
FAMILY = "verdict_surprise"
KIND = "slope"
SEEN = ""
PARENT = "surprise_claim_drift20"
DESCRIPTION = """
The mechanism written in surprise_claim_drift20 before its run (investors are slow to read whether guidance outside the headline
figures was met) tested where it should hold. Written after the parent's run (pooled slope negative, significant only with the
three-factor return) and after surprise_claim_drift20_prior (the three-factor return of a 20-session window falls with the
stock's return over the year before); the sign expected here was fixed before: positive.
Unit: one claim, dated on y_known. Signal: s = y - p for the claims of the families capex, gross_margin, directional and
non_numeric (quantities and commitments that are not in the headline of an earnings release or in the analysts' consensus);
no signal for revenue and nongaap claims. Outcome: the market-adjusted abnormal return of sessions 1 to 20 after y_known
(`drift_mkt`, realised on its last session b); market-adjusted because of what the prior check showed. The window starts after
the claim's own release. Primary: the slope of drift_mkt on that signal, t0 = y_known, errors clustered by company. Every claim
is passed.
Secondaries: (1) the same slope for the headline families (revenue, nongaap). (2, 3) The two halves by y_known (lab.early).
(4) With log_revenue_q. (5) With the controls `prior` (market-adjusted return of sessions -249 to -29 before y_known), the
release reaction (three-factor abnormal return of day 0 to day +2, from lab.cars) and log_revenue_q. (6) The three-factor return
of the same window with those controls. (7) Long the non-headline claims whose s is above the 2/3 quantile of the s of
non-headline claims with an earlier y_known, short those at or below the 1/3 quantile (at least 100), entered at the close of
the first session on or after y_known and held 20 sessions; sessions with fewer than 10 positions in a leg are left out.
"""

# Why it could work: a revenue or earnings figure against guidance is in every headline on the release day; whether a capex
# plan, a margin target or a commitment made in words was kept is not, and somebody has to read for it. If attention is the
# limit, drift after the verdict should show for these claims and not for the headline ones.


def run(lab):
    c = lab.claims
    c["s"] = c["y"] - c["p"]
    quiet = c["family"].isin(["capex", "gross_margin", "directional", "non_numeric"])
    c["s_quiet"] = c["s"].where(quiet)
    c["s_headline"] = c["s"].where(~quiet)
    c["e"] = lab.shift(c.y_known, 0)
    c["a"] = lab.shift(c.y_known, 1)
    c["b"] = lab.shift(c.y_known, 20)
    c["w0"] = lab.shift(c.y_known, -249)
    c["w1"] = lab.shift(c.y_known, -29)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    c["prior"] = lab.cars(c, "w0", "w1", model="market")
    c["reaction"] = lab.cars(c, "day0", "day2")
    c["leg"] = lab.pit_legs(c, "s_quiet", t0="y_known", min_history=100)
    early = lab.early(c, t0="y_known")

    kw = {"realized": "b", "t0": "y_known"}
    full = ["prior", "reaction", "log_revenue_q"]
    primary = lab.slope(c, "drift_mkt", "s_quiet", **kw)
    secondary = {
        "headline_families": lab.slope(c, "drift_mkt", "s_headline", **kw),
        "early_half": lab.slope(c[early], "drift_mkt", "s_quiet", **kw),
        "late_half": lab.slope(c[~early], "drift_mkt", "s_quiet", **kw),
        "with_size": lab.slope(c, "drift_mkt", "s_quiet", controls=["log_revenue_q"], **kw),
        "with_prior_reaction_size": lab.slope(c, "drift_mkt", "s_quiet", controls=full, **kw),
        "three_factor_with_controls": lab.slope(c, "drift", "s_quiet", controls=full, **kw),
        "long_short_claims": lab.long_short(c, "leg", entry="e", last="b", t0="y_known"),
    }
    return {"primary": primary, "secondary": secondary}
