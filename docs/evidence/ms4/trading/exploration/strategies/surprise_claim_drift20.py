"""A claim's verdict surprise (y minus p) against the abnormal return of the 20 sessions after the verdict became public."""
NAME = "surprise_claim_drift20"
FAMILY = "verdict_surprise"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim, dated on y_known, the day its verdict was public (the later of day +2 of its resolving release and the day the
project's resolver could first set the verdict). Signal: the surprise s = y - p (1 or 0 minus the probability the claim had at
its own t0), not standardised against anything; empty until the verdict is public. Outcome: the three-factor abnormal return of
sessions 1 to 20 after y_known (`drift`, realised on its last session b). The window starts after the claim's own release, so it
holds no part of that release. Primary: the slope of drift on s, t0 = y_known, errors clustered by company. Every claim is passed;
claims without a public verdict have no signal.
Secondaries, all with the same dating. (1) The verdict alone, centred on the base rate of its family and issue year (y - m_b0):
the same news without the model. (2) p alone. (3) The market's own reaction at the release alone (the three-factor abnormal
return of day 0 to day +2, computed with lab.cars and public at y_known): continuation or reversal of the release return.
(4) s with that reaction and log_revenue_q as controls: what the verdict adds to what the price already did. (5) s against
sessions 2 to 20 (the first session left out): if the resolver's day is a filing day, session 1 can be the market's first
reaction to that filing and not drift. (6) s for the claims whose verdict was public at the release (y_known equal to day2) and
(7) for those whose verdict came later (the resolver waited for a later filing; the market knew the reported figure since the
release). (8, 9) The two halves by y_known (lab.early). (10) With log_revenue_q. (11) The market-adjusted return of the same
window. (12) Long the claims whose s is above the 2/3 quantile of the s of claims with an earlier y_known, short those at or
below the 1/3 quantile (at least 100 earlier), each entered at the close of the first session on or after y_known and held 20
sessions. (13) The same with one position per company and verdict day (the mean s of the claims whose verdict was public that
day; breakpoints from earlier company-days). With a 20-session hold many sessions between earnings seasons hold fewer than 10
positions a leg and are left out: the alpha is that of the sessions counted.
A filing accepted after the close of y_known is not excluded: secondary (5) is the check for it.
"""

# Why it could work. A fulfilled claim that the model thought unlikely (or a miss it thought safe) is news about the company's
# ability to deliver what it says. The price reacts at the release to the headline figures against the analysts' consensus;
# whether guidance on quantities outside the headline (capex, margins, commitments in words) was met takes reading, and
# investors with limited attention are slow at it. Then the return keeps the sign of the surprise for some weeks, as it does
# after earnings surprises. If instead the release return overshoots, the sign is negative; if all of it sits in session 1 of
# the delayed verdicts, it is the resolver's timing.


def run(lab):
    c = lab.claims
    c["s"] = c["y"] - c["p"]
    c["s_base"] = c["y"] - c["m_b0"]
    c["e"] = lab.shift(c.y_known, 0)
    c["a"] = lab.shift(c.y_known, 1)
    c["a2"] = lab.shift(c.y_known, 2)
    c["b"] = lab.shift(c.y_known, 20)
    c["drift"] = lab.cars(c, "a", "b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    c["drift_skip1"] = lab.cars(c, "a2", "b", name="drift_skip1")
    c["reaction"] = lab.cars(c, "day0", "day2")
    c["s_at_release"] = c["s"].where(c.y_known == c.day2)
    c["s_after_release"] = c["s"].where(c.y_known > c.day2)
    c["leg"] = lab.pit_legs(c, "s", t0="y_known", min_history=100)
    early = lab.early(c, t0="y_known")

    ev = c.groupby(["cik", "y_known"], dropna=False, as_index=False).agg(s_mean=("s", "mean"))
    ev["ev_id"] = ev["cik"].astype(str) + "_" + ev["y_known"].dt.strftime("%Y%m%d").fillna("open")
    ev["e"] = lab.shift(ev.y_known, 0)
    ev["b"] = lab.shift(ev.y_known, 20)
    ev["leg"] = lab.pit_legs(ev, "s_mean", t0="y_known", min_history=100)

    kw = {"realized": "b", "t0": "y_known"}
    primary = lab.slope(c, "drift", "s", **kw)
    secondary = {
        "verdict_minus_base_rate": lab.slope(c, "drift", "s_base", **kw),
        "p_alone": lab.slope(c, "drift", "p", **kw),
        "release_reaction_alone": lab.slope(c, "drift", "reaction", **kw),
        "s_given_reaction_and_size": lab.slope(c, "drift", "s", controls=["reaction", "log_revenue_q"], **kw),
        "s_sessions_2_to_20": lab.slope(c, "drift_skip1", "s", **kw),
        "s_verdict_at_release": lab.slope(c, "drift", "s_at_release", **kw),
        "s_verdict_after_release": lab.slope(c, "drift", "s_after_release", **kw),
        "early_half": lab.slope(c[early], "drift", "s", **kw),
        "late_half": lab.slope(c[~early], "drift", "s", **kw),
        "with_size": lab.slope(c, "drift", "s", controls=["log_revenue_q"], **kw),
        "market_adjusted": lab.slope(c, "drift_mkt", "s", **kw),
        "long_short_claims": lab.long_short(c, "leg", entry="e", last="b", t0="y_known"),
        "long_short_company_days": lab.long_short(ev, "leg", entry="e", last="b", id="ev_id", t0="y_known"),
    }
    return {"primary": primary, "secondary": secondary}
