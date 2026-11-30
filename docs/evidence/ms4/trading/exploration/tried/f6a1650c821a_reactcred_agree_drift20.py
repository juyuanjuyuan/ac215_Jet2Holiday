"""The three-session reaction times a credibility counted only where three models agree about the claim: continue or fade?"""
import numpy as np

# Why it should work (written before the first run). As in reactcred_product_drift20: the headline of guidance is priced in
# three sessions, its believability more slowly. One model's p is a noisy view of believability. Where the kept model, the
# pooled LightGBM model and the per-family LightGBM model put a claim on the same side of its family's base rate, the view is
# less likely to be one model's noise; where they do not, credibility is unknown and should count as neutral, not as a signal.
# Hypothesis, sign fixed here: POSITIVE interaction (a reaction to guidance the models agree is credible continues, a reaction
# to guidance they agree to doubt fades).
NAME = "reactcred_agree_drift20"
FAMILY = "reaction_credibility"
KIND = "slope"
SEEN = ""
PARENT = "reactcred_product_drift20"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Dated on b = the second session after the day's entry day (the latest entry day
among its claims); nothing is measured before the close of b.
Reaction: the three-factor abnormal return (model ff3) summed over the entry day and the two sessions after it (a to b), as a
z-score against the reactions of the company-days of all companies whose b is strictly earlier and within the last 365 days (at
least 100 of them), clipped to plus and minus 3.
Agreement-weighted credibility: each claim's p as a z-score against the earlier claims of its own family and issue year
(strictly earlier t0, at least 30 of them). The z counts only where p, m_pool and m_fam all lie strictly on the same side of
the claim's base rate m_b0 AND the z has the sign of that side (a claim is credible only when all three models put it above
the base rate and the kept model puts it above its fold's earlier claims; doubtful only when all are below). Every other claim
with a z counts as 0: models that disagree say that credibility is unknown, which is neutral, so a day on which few claims are
agreed on has a credibility near zero instead of the full z of the one agreed claim. The company-day's credibility is the mean
of these values over its claims that have a z. About 58% of the claims count with their z. No count of claims and no presence
indicator is a signal (rule 8 applies to the mean as to every company-day mean).
Signal: reaction z times agreement-weighted credibility. Expected sign of the slope: POSITIVE.
Outcome: the abnormal return of sessions 1 to 20 after b (entry day +3 to +22), betas without the intercept (ff3b), realised on
its last day. The window leaves the release out: a resolving release falls inside it for about 2% of the claims.
Primary: the slope of that return on the signal, with both main effects (reaction z, agreement-weighted credibility) as
controls, clustered by company. Secondaries: the same slope on the two halves (lab.early on b), with log_revenue_q, within the
month of the outcome (fe M), on the market-adjusted return of the same window, with the stock's market-adjusted return of
sessions -250 to -30 before the entry day as a control; the slope on the agreement-weighted credibility alone; a long-short on
the signal (long above the 2/3 quantile of the earlier signals, short at or below the 1/3, at least 100 earlier company-days),
entered at the close of b and held 20 sessions, and the same legs held to the day's first resolving release. The 20-session
alpha counts only sessions on which each leg holds 10 positions: about half of the sessions between earnings seasons are left
out. Nothing is fitted.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["zp"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    side = np.sign(c.p - c.m_b0)
    agree = (side != 0) & (np.sign(c.m_pool - c.m_b0) == side) & (np.sign(c.m_fam - c.m_b0) == side) & (np.sign(c.zp) == side)
    c["za"] = c.zp.where(agree | c.zp.isna(), 0.0)
    day = c.groupby(["cik", "t0_date"], as_index=False).agg(cred=("za", "mean"))
    e = lab.events().merge(day, on=["cik", "t0_date"], how="left")

    e["a"], e["b"] = e.entry_day, lab.shift(e.entry_day, 2)
    e["o1"], e["o2"] = lab.shift(e.entry_day, 3), lab.shift(e.entry_day, 22)
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["react"] = lab.cars(e, "a", "b", model="ff3")
    e["zr"] = lab.pit_standardize(e, "react", kind="z", min_history=100, lookback_days=365, t0="b").clip(-3, 3)
    e["past"] = lab.cars(e, "pa", "pb", model="market")
    e["drift"] = lab.cars(e, "o1", "o2", model="ff3b", name="drift")
    e["drift_mkt"] = lab.cars(e, "o1", "o2", model="market", name="drift_mkt")

    e["x"] = e.zr * e.cred
    e["leg"] = lab.pit_legs(e, "x", min_history=100, t0="b")
    main = ["zr", "cred"]
    early = lab.early(e, t0="b")
    kw = dict(realized="o2", t0="b")
    return {
        "primary": lab.slope(e, "drift", "x", controls=main, **kw),
        "secondary": {
            "early_half": lab.slope(e[early], "drift", "x", controls=main, **kw),
            "late_half": lab.slope(e[~early], "drift", "x", controls=main, **kw),
            "with_size": lab.slope(e, "drift", "x", controls=main + ["log_revenue_q"], **kw),
            "within_month": lab.slope(e, "drift", "x", controls=main, fe="M", **kw),
            "market_adjusted": lab.slope(e, "drift_mkt", "x", controls=main, **kw),
            "past_year_control": lab.slope(e, "drift", "x", controls=main + ["past"], **kw),
            "credibility_alone": lab.slope(e, "drift", "cred", **kw),
            "long_short_20": lab.long_short(e, "leg", entry="b", last="o2", t0="b"),
            "long_short_to_first_release": lab.long_short(e, "leg", entry="b", last="first_day2", t0="b"),
        },
    }
