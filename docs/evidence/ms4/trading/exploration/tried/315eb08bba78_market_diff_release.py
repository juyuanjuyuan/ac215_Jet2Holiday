"""Model against the market's first reaction, second line: z of p minus z of the reaction, on the return at the first release."""
# Why it could work (who is slow to see what?). The release that resolves a claim is the day the disagreement is settled in
# public. If the model was more optimistic than the market's first reaction and the model was right, the results surprise the
# market upwards at the release (a positive slope); if the market's first reaction already held what the model lacks, nothing is
# left for the release, or the reaction's direction is confirmed there (a negative slope).
NAME = "market_diff_release"
FAMILY = "model_vs_market"
KIND = "slope"
SEEN = ""
PARENT = "market_diff_drift20"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()), dated on b = the second session after its entry day (the latest entry day of its
claims), because the signal is complete only then; t0="b" and entry="b" everywhere.
Signal: diff = zp - zr. zp = the mean over the company-day's claims of the z-score of p against the earlier claims of the same
family (strictly earlier t0 date, at least 50). zr = the z-score of the market's reaction, the three-factor abnormal return summed
over the entry day and the two sessions after it (entry day to b), against the reactions of all company-days with a strictly
earlier b (at least 50). A positive diff: the model is more optimistic about the guidance than the market's first reaction was.
Outcome: car_first, the three-day three-factor abnormal return at the earliest resolving release among the company-day's claims,
realised on first_day2. The question is meaningful only where b lies before that release. The rows are not filtered on the
release day (a filter on an outcome column would use later information): for the few company-days whose first release falls
within two sessions of the entry day (22 claims of the search rows are released that early) the reaction window overlaps the
release, which pushes the slope slightly towards negative values.
Primary: the slope of car_first on diff, errors clustered by company, no control.
Secondary: the same slope on the two halves of lab.early (rows dated by b); with the control log_revenue_q; with ranks in
place of z-scores (the share of earlier company-days at or below zp, minus the same for the reaction); the slope of car_first
on zr alone (does the first reaction say anything about the release?), on zp with zr as a control, and on the product zp * zr;
at the claim level, the slope of the claim's own market-adjusted release return car_mkt (realised on day2) on its company-day's
diff; and a long-short alpha: long the company-days whose diff is above the 2/3 quantile of the diffs of earlier company-days
(by b, at least 100), short those at or below the 1/3 quantile, entered at the close of b and held to the close of day +2 of
the first release (to the lab's last day when there is none yet).
The signal holds returns, so SEEN is empty; the secondary on zp with the reaction as a control is close to V6 of the trading
test (a probability on the release return) and is read as a decomposition only.
"""


def build(lab):
    c = lab.claims
    c["zp"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    zp = c.groupby(["cik", "t0_date"])["zp"].mean().rename("zp").reset_index()
    e = lab.events().merge(zp, on=["cik", "t0_date"], how="left")
    e["b"] = lab.shift(e["entry_day"], 2)
    e["react"] = lab.cars(e, "entry_day", "b")
    e["zr"] = lab.pit_standardize(e, "react", kind="z", min_history=50, t0="b")
    return e


def run(lab):
    e = build(lab)
    e["diff"] = e["zp"] - e["zr"]
    e["prod"] = e["zp"] * e["zr"]
    rank_p = lab.pit_standardize(e, "zp", kind="rank", min_history=50, t0="b")
    rank_r = lab.pit_standardize(e, "react", kind="rank", min_history=50, t0="b")
    e["rank_diff"] = rank_p - rank_r
    e["leg"] = lab.pit_legs(e, "diff", min_history=100, t0="b")
    early = lab.early(e, t0="b")
    c = lab.claims.merge(e[["cik", "t0_date", "b", "diff"]], on=["cik", "t0_date"], how="left")
    primary = lab.slope(e, "car_first", "diff", realized="first_day2", t0="b")
    secondary = {
        "early_half": lab.slope(e[early], "car_first", "diff", realized="first_day2", t0="b"),
        "late_half": lab.slope(e[~early], "car_first", "diff", realized="first_day2", t0="b"),
        "with_size": lab.slope(e, "car_first", "diff", realized="first_day2", t0="b", controls=["log_revenue_q"]),
        "rank_diff": lab.slope(e, "car_first", "rank_diff", realized="first_day2", t0="b"),
        "reaction_alone": lab.slope(e, "car_first", "zr", realized="first_day2", t0="b"),
        "model_given_reaction": lab.slope(e, "car_first", "zp", realized="first_day2", t0="b", controls=["zr"]),
        "product": lab.slope(e, "car_first", "prod", realized="first_day2", t0="b"),
        "claim_level_market_adjusted": lab.slope(c, "car_mkt", "diff", realized="day2", t0="b"),
        "long_short_to_release": lab.long_short(e, "leg", entry="b", last="first_day2", t0="b"),
    }
    return {"primary": primary, "secondary": secondary}
