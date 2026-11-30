"""Company-day mean of the within-family z of p against the abnormal return of sessions 6 to 20 after the entry close."""
NAME = "window_day_z_d6_20"
FAMILY = "holding_window"
KIND = "slope"
SEEN = ""
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Signal: for each claim, its probability p as a z-score against the earlier claims
of its own family (strictly earlier t0, at least 50 of them: the reference line's signal); `z_day` is the mean of that z over the
claims of the company-day (claims without a z are left out of the mean; the claims are the later-resolved ones, as everywhere in
the lab, and no count is used). The unit is the company-day because the outcome is one number per company-day.
Outcome: the three-factor abnormal return of sessions +6 to +20 after the company-day's entry day (entry day = the latest entry
day among its claims): a position entered at the close of session +5 and held 15 sessions, realised on session +20. The window
leaves out the first week, and with it the days of the earnings release the guidance came with; the resolving release of a claim
falls inside it for about 2% of the claims.
Primary: the slope of that return on `z_day` (per standard deviation), no control, errors clustered by company.
Secondary: the same slope on the early and the late half (lab.early); with the size control log_revenue_q; with the size control
and the two returns known at the close of session +5 (the abnormal return of the entry day and that of sessions +1 to +5); on the
market-adjusted return of the same window; the claim-level slope of the same window (from the claim's own entry day) on the
claim's z with the size control (the reference line's specification); and a long-short alpha: long the company-days whose z_day
is above the 2/3 quantile of the z_day of earlier company-days, short those at or below the 1/3 quantile (at least 100 earlier
company-days), each entered at the close of session +5 and held to session +20 (many sessions are left out by the 10-positions
rule: it is the alpha of the sessions counted).
Tradable: yes, the signal is public a week before the entry of this window.
"""

# Why it could work: this is the slow part of a drift. The first week holds the reaction to the earnings release the guidance came
# with; what is left afterwards is the gradual learning (analyst revisions, channel checks, peers' reports) that an unlikely target
# (low z) will be missed. If that learning is slow, the slope is positive here; if the market needs no more than a week, it is zero.

FIRST, LAST, WAIT = 6, 20, 5


def day_signal(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    e = lab.events()
    e = e.join(c.groupby(["cik", "t0_date"])["z"].mean().rename("z_day"), on=["cik", "t0_date"])
    e["leg"] = lab.pit_legs(e, "z_day", min_history=100)
    return c, e


def run(lab):
    c, e = day_signal(lab)
    e["a"], e["b"] = lab.shift(e.entry_day, FIRST), lab.shift(e.entry_day, LAST)
    e["d1"], e["d5"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, WAIT)
    e["w"] = lab.cars(e, "a", "b", name="w")
    e["w_mkt"] = lab.cars(e, "a", "b", model="market", name="w_mkt")
    e["ar0"] = lab.cars(e, "entry_day", "entry_day")
    e["ar_first_week"] = lab.cars(e, "d1", "d5")
    c["a"], c["b"] = lab.shift(c.entry_day, FIRST), lab.shift(c.entry_day, LAST)
    c["w_claim"] = lab.cars(c, "a", "b", name="w_claim")
    early = lab.early(e)
    known = ["log_revenue_q", "ar0", "ar_first_week"]
    return {
        "primary": lab.slope(e, "w", "z_day", realized="b"),
        "secondary": {
            "early_half": lab.slope(e[early], "w", "z_day", realized="b"),
            "late_half": lab.slope(e[~early], "w", "z_day", realized="b"),
            "size_control": lab.slope(e, "w", "z_day", realized="b", controls=["log_revenue_q"]),
            "size_and_earlier_return_controls": lab.slope(e, "w", "z_day", realized="b", controls=known),
            "market_adjusted": lab.slope(e, "w_mkt", "z_day", realized="b"),
            "claim_level_size_control": lab.slope(c, "w_claim", "z", realized="b", controls=["log_revenue_q"]),
            "long_short_sessions_6_to_20": lab.long_short(e, "leg", entry="d5", last="b"),
        },
    }
