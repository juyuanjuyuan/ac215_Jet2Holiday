"""Model times the market's first reaction: z of p times z of the three-session reaction, on the 20 sessions after it."""
# Why it could work (who is slow to see what?). The model's p says how credible the guidance is; the reaction says which way the
# market took the filing. A reaction to a claim the model believes is well founded and, if investors under-react, continues; a
# reaction to a claim the model doubts was a reaction to a promise unlikely to be kept, and fades or reverses. The product of the
# two z-scores is positive where the model's view and the reaction have the same sign, so a positive slope says "a reaction the
# model backs is followed by a rise, one it contradicts by a fall". The weak corner, said in advance: a negative reaction to a
# claim the model doubts has a positive product, and there is no good reason why that price should recover.
NAME = "market_product_drift20"
FAMILY = "model_vs_market"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()), dated on b = the second session after its entry day (the latest entry day of its
claims), because the signal is complete only then; t0="b" and entry="b" everywhere and every outcome starts after b.
Signal: prod = zp * zr. zp = the mean over the company-day's claims of the z-score of p against the earlier claims of the same
family (strictly earlier t0 date, at least 50). zr = the z-score of the market's reaction, the three-factor abnormal return summed
over the entry day and the two sessions after it (entry day to b), against the reactions of all company-days with a strictly
earlier b (at least 50). The product is positive where the model and the market's first reaction agree in sign.
Outcome: drift20, the three-factor abnormal return of the 20 sessions after b (b+1 to b+20), realised on b+20. It leaves the
resolving release out by construction of the window; a few releases (about 2% of the claims) still fall inside it.
Primary: the slope of drift20 on prod, errors clustered by company, no control.
Secondary: the same slope on the two halves of lab.early (rows dated by b); with the control log_revenue_q; on the
market-adjusted return of the same window; with zp and zr themselves as controls (the interaction net of the two main effects);
with ranks in place of z-scores (the share of earlier company-days at or below zp, minus one half, times the same for the
reaction), to see whether the tails of the reaction carry the result; and a long-short alpha: long the company-days whose prod
is above the 2/3 quantile of the prods of earlier company-days (by b, at least 100), short those at or below the 1/3 quantile,
entered at the close of b and held 20 sessions. With a 20-session hold many sessions between earnings seasons hold fewer than
10 positions a leg and are left out: the alpha is the alpha of the sessions counted.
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
    e["prod"] = e["zp"] * e["zr"]
    rank_p = lab.pit_standardize(e, "zp", kind="rank", min_history=50, t0="b")
    rank_r = lab.pit_standardize(e, "react", kind="rank", min_history=50, t0="b")
    e["rank_prod"] = (rank_p - 0.5) * (rank_r - 0.5)
    e["leg"] = lab.pit_legs(e, "prod", min_history=100, t0="b")
    early = lab.early(e, t0="b")
    primary = lab.slope(e, "drift20", "prod", realized="o2", t0="b")
    secondary = {
        "early_half": lab.slope(e[early], "drift20", "prod", realized="o2", t0="b"),
        "late_half": lab.slope(e[~early], "drift20", "prod", realized="o2", t0="b"),
        "with_size": lab.slope(e, "drift20", "prod", realized="o2", t0="b", controls=["log_revenue_q"]),
        "market_adjusted": lab.slope(e, "drift20_mkt", "prod", realized="o2", t0="b"),
        "net_of_main_effects": lab.slope(e, "drift20", "prod", realized="o2", t0="b", controls=["zp", "zr"]),
        "rank_product": lab.slope(e, "drift20", "rank_prod", realized="o2", t0="b"),
        "long_short_20": lab.long_short(e, "leg", entry="b", last="o2", t0="b"),
    }
    return {"primary": primary, "secondary": secondary}
