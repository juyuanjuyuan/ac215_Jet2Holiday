"""Claim level: long high p, short low p within the claim's family and issue year, each held to its release."""
NAME = "fold_claim_legs_alpha"
FAMILY = "fold_aware_release"
KIND = "alpha"
SEEN = "V6b of the trading test (Test 2 within family), seen on all development rows of 2019 to 2024: the same long-short with breakpoints from the claim's own issue year"
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one claim, one position. Legs: long the claims whose probability p (M4-15's kept model) is above the 2/3 quantile of the
p of the earlier claims of its own family AND issue year (the fold: the model is refitted per issue year and the level of p
shifts with it), short those at or below the 1/3 quantile; earlier means a strictly earlier t0 date, at least 30 such claims
(lab.pit_legs(by=[family, fold], min_history=30)). The first claims of a family in a year, most of them issued in January,
hold no position. Each position is entered at the close of the claim's entry day and held to the close of day +2 of its
resolving release (a claim not yet released is held to the lab's last day). Primary: the gross alpha a year of long minus short
on the three factors plus momentum (lab.long_short, default factors and minimum of positions). Expected sign, written before
the first run: POSITIVE (the more credible claims earn more up to and over the release). Secondary: the same alpha for the
positions of the two halves of lab.early (by t0 date); the alpha on the five factors plus momentum; one position per
company-day (the mean of the family means of the fold-aware z of the day's claims, legs from the earlier company-days of the
issue year, at least 30, entered at the close of the day's last entry day and held to the first release); and the other
measure on the same sort, the slope of the release return `car` on the leg score (+1 long, 0 middle, -1 short; realised on
`day2`, size control `log_revenue_q`), plain and within the month of the outcome (fe="M"). The z-score slope of the same
signal is the primary of fold_claim_z_release. Probability columns only and the position holds the release: it relates to the
seen V6b. The row set is conditional on later resolution (a claim is a row only if it was resolved by the end of the data).
"""

# Why it should work: as in fold_claim_z_release (guidance taken at face value, credibility priced late), but the alpha also
# counts the drift between the filing and the release, where the slope sees only the three release sessions. The reference
# line sorted on breakpoints from all earlier years of the family, which in a year with a high level of p puts most claims in
# the long leg and in a low year in the short leg; breakpoints from the claim's own year keep the legs balanced within a fit.


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["leg"] = lab.pit_legs(c, "p", by=["family", "fold"], min_history=30)
    has_history = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30).notna()
    c["leg_score"] = c.leg.map({"long": 1.0, "short": -1.0}).astype(float).fillna(0.0).where(has_history)
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    early = lab.early(c)

    fams = list(lab.FAMILIES)
    wide = c.groupby(["cik", "t0_date", "family"]).z.mean().unstack("family").reindex(columns=fams)
    day = wide.mean(axis=1).rename("z_mean").reset_index()
    ev = lab.events().merge(day, on=["cik", "t0_date"], how="left")
    ev["fold"] = ev.t0_date.dt.year
    ev["leg"] = lab.pit_legs(ev, "z_mean", by="fold", min_history=30)

    pos, counts = lab.positions(c, "leg")
    daily = lab.daily(pos)
    size = ["log_revenue_q"]
    return {
        "primary": lab.long_short(c, "leg"),
        "secondary": {
            "early_half": lab.long_short(c[early], "leg"),
            "late_half": lab.long_short(c[~early], "leg"),
            "five_factors_momentum": lab.alpha_of(daily, cost_bps=0.0, factors="ff5_mom"),
            "company_day_to_first_release": lab.long_short(ev, "leg", last="first_day2"),
            "leg_score_slope": lab.slope(c, "car", "leg_score", realized="day2", controls=size),
            "leg_score_slope_within_month": lab.slope(c, "car", "leg_score", realized="day2", controls=size, fe="M"),
        },
    }

