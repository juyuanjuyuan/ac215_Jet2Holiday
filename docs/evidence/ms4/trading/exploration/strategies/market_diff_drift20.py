"""Model against the market's first reaction: z of p minus z of the three-session reaction, on the 20 sessions after it."""
# Why it could work (who is slow to see what?). The abnormal return of the entry day and the two sessions after it is the
# market's first verdict on the filing that carried the guidance. The model's p is a slower, structural view: how often a claim
# of this kind, from a company of this kind, is met. If investors anchor on the headline and neglect that base rate, then where
# the model is more optimistic than the reaction was, the price drifts up over the next weeks (and down in the opposite case):
# a positive slope, "the model is right later". If the market sees what the model lacks and under-reacts as it does after
# earnings, the first reaction continues and the slope is negative: "the market is right later". The sign is the answer.
NAME = "market_diff_drift20"
FAMILY = "model_vs_market"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()), dated on b = the second session after its entry day (the latest entry day of its
claims), because the signal is complete only then; t0="b" and entry="b" everywhere and every outcome starts after b.
Signal: diff = zp - zr. zp = the mean over the company-day's claims of the z-score of p against the earlier claims of the same
family (strictly earlier t0 date, at least 50). zr = the z-score of the market's reaction, the three-factor abnormal return summed
over the entry day and the two sessions after it (entry day to b), against the reactions of all company-days with a strictly
earlier b (at least 50). A positive diff: the model is more optimistic about the guidance than the market's first reaction was.
Outcome: drift20, the three-factor abnormal return of the 20 sessions after b (b+1 to b+20), realised on b+20. It leaves the
resolving release out by construction of the window; a few releases (about 2% of the claims) still fall inside it.
Primary: the slope of drift20 on diff, errors clustered by company, no control.
Secondary: the same slope on the two halves of lab.early (rows dated by b); with the control log_revenue_q; on the
market-adjusted return of the same window; with ranks in place of z-scores (the share of earlier company-days at or below zp,
minus the same for the reaction), to see whether the tails of the reaction carry the result; the slope on zp with zr as a control
(what the model adds once the reaction is known); and a long-short alpha: long the company-days whose diff is above the 2/3
quantile of the diffs of earlier company-days (by b, at least 100), short those at or below the 1/3 quantile, entered at the
close of b and held 20 sessions. With a 20-session hold many sessions between earnings seasons hold fewer than 10 positions a
leg and are left out: the alpha is the alpha of the sessions counted.
"""


def build(lab):
    c = lab.claims
    c["zp"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    zp = c.groupby(["cik", "t0_date"])["zp"].mean().rename("zp").reset_index()
    e = lab.events().merge(zp, on=["cik", "t0_date"], how="left")
    e["b"] = lab.shift(e["entry_day"], 2)
    e["react"] = lab.cars(e, "entry_day", "b")
    e["zr"] = lab.pit_standardize(e, "react", kind="z", min_history=50, t0="b")
    e["o1"], e["o2"] = lab.shift(e["b"], 1), lab.shift(e["b"], 20)
    e["drift20"] = lab.cars(e, "o1", "o2", name="drift20")
    e["drift20_mkt"] = lab.cars(e, "o1", "o2", model="market", name="drift20_mkt")
    return e


def run(lab):
    e = build(lab)
    e["diff"] = e["zp"] - e["zr"]
    rank_p = lab.pit_standardize(e, "zp", kind="rank", min_history=50, t0="b")
    rank_r = lab.pit_standardize(e, "react", kind="rank", min_history=50, t0="b")
    e["rank_diff"] = rank_p - rank_r
    e["leg"] = lab.pit_legs(e, "diff", min_history=100, t0="b")
    early = lab.early(e, t0="b")
    primary = lab.slope(e, "drift20", "diff", realized="o2", t0="b")
    secondary = {
        "early_half": lab.slope(e[early], "drift20", "diff", realized="o2", t0="b"),
        "late_half": lab.slope(e[~early], "drift20", "diff", realized="o2", t0="b"),
        "with_size": lab.slope(e, "drift20", "diff", realized="o2", t0="b", controls=["log_revenue_q"]),
        "market_adjusted": lab.slope(e, "drift20_mkt", "diff", realized="o2", t0="b"),
        "rank_diff": lab.slope(e, "drift20", "rank_diff", realized="o2", t0="b"),
        "model_given_reaction": lab.slope(e, "drift20", "zp", realized="o2", t0="b", controls=["zr"]),
        "long_short_20": lab.long_short(e, "leg", entry="b", last="o2", t0="b"),
    }
    return {"primary": primary, "secondary": secondary}
