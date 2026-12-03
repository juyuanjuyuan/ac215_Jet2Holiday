"""Comparison line of the family: the market's three-session reaction to the guidance alone, on the 20 sessions after it."""
# Why it could work (who is slow to see what?). No model here. If investors under-react to what a guidance filing says, as they
# do after earnings, the abnormal return of the first three sessions continues over the following weeks (a positive slope); if
# they over-react to the headline, it reverses (a negative slope). This is the post-guidance drift against which the two
# strategies that add the model (market_diff_drift20, market_product_drift20) are read.
NAME = "market_reaction_drift20"
FAMILY = "model_vs_market"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()), dated on b = the second session after its entry day (the latest entry day of its
claims), because the signal is complete only then; t0="b" and entry="b" everywhere and every outcome starts after b.
Signal: zr = the z-score of the market's reaction, the three-factor abnormal return summed over the entry day and the two
sessions after it (entry day to b), against the reactions of all company-days with a strictly earlier b (at least 50). No
probability enters the primary signal.
Outcome: drift20, the three-factor abnormal return of the 20 sessions after b (b+1 to b+20), realised on b+20. It leaves the
resolving release out by construction of the window; a few releases (about 2% of the claims) still fall inside it.
Primary: the slope of drift20 on zr, errors clustered by company, no control.
Secondary: the same slope on the two halves of lab.early (rows dated by b); with the control log_revenue_q; on the
market-adjusted return of the same window; with the rank of the reaction among earlier company-days in place of its z-score;
the slope on zr with zp as a control (zp = the mean over the company-day's claims of the z-score of p against the earlier claims
of the same family, at least 50); and a long-short alpha: long the company-days whose zr is above the 2/3 quantile of the zr of
earlier company-days (by b, at least 100), short those at or below the 1/3 quantile, entered at the close of b and held 20
sessions. With a 20-session hold many sessions between earnings seasons hold fewer than 10 positions a leg and are left out:
the alpha is the alpha of the sessions counted.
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
    e["rank_r"] = lab.pit_standardize(e, "react", kind="rank", min_history=50, t0="b")
    e["leg"] = lab.pit_legs(e, "zr", min_history=100, t0="b")
    early = lab.early(e, t0="b")
    primary = lab.slope(e, "drift20", "zr", realized="o2", t0="b")
    secondary = {
        "early_half": lab.slope(e[early], "drift20", "zr", realized="o2", t0="b"),
        "late_half": lab.slope(e[~early], "drift20", "zr", realized="o2", t0="b"),
        "with_size": lab.slope(e, "drift20", "zr", realized="o2", t0="b", controls=["log_revenue_q"]),
        "market_adjusted": lab.slope(e, "drift20_mkt", "zr", realized="o2", t0="b"),
        "rank_reaction": lab.slope(e, "drift20", "rank_r", realized="o2", t0="b"),
        "reaction_given_model": lab.slope(e, "drift20", "zr", realized="o2", t0="b", controls=["zp"]),
        "long_short_20": lab.long_short(e, "leg", entry="b", last="o2", t0="b"),
    }
    return {"primary": primary, "secondary": secondary}
