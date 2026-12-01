"""Company-day mean of the within-family z of p against the abnormal return of the entry day itself (the market's reaction)."""
NAME = "window_day_z_entry_day"
FAMILY = "holding_window"
KIND = "slope"
SEEN = (
    "V5/V6 of the trading test (Test 1), in doubt: the entry day of guidance issued with an earnings release is day 0 of the "
    "release that resolves the company's earlier claims, so this outcome is a part of their `car`, seen against their own p"
)
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Signal: for each claim, its probability p as a z-score against the earlier claims
of its own family (strictly earlier t0, at least 50 of them: the reference line's signal); `z_day` is the mean of that z over the
claims of the company-day (claims without a z are left out of the mean; the claims are the later-resolved ones, as everywhere in
the lab, and no count is used). The signal is dated at the filing's acceptance time t0_at, before the entry day opens.
Outcome: the three-factor abnormal return of the company-day's entry day (the first session that opens after the acceptance; the
latest one among the claims of the day), close of the session before it to its own close, realised on the entry day. It is the
market's reaction to the filing and to whatever was released with it. It does not hold the resolving release of the claim (22
claims of the search rows aside), but it is day 0 of the release that resolves the company's earlier claims: hence SEEN.
Primary: the slope of that return on `z_day` (per standard deviation), no control, errors clustered by company.
NOT TRADABLE as a whole: 35% of the claims are accepted before the open of their t0 date and 56% after its close, and for both the
return starts at a close that precedes the filing; capturing it needs a trade in extended hours at the moment of the filing. It
is tradable at closing prices only for the 9% accepted during regular hours (the session before the entry day is the t0 date and
the acceptance is before 16:00 Eastern; the three half-day sessions a year are not treated apart), where it is the first session
after a reaction that began inside the t0 date. The primary answers "is what p says priced on the day", not "can it be traded".
Secondary: the same slope on the early and the late half (lab.early); with the size control log_revenue_q; on the market-adjusted
return; the claim-level slope (the claim's own entry day, the claim's z, the size control: the reference line's specification);
the slope on the company-days whose claims were all accepted during regular hours (485 in the search rows: the tradable part)
and on the other company-days (the reaction proper). No long-short alpha: for nine claims in ten the position would be entered
before the filing is public, and the regular-hours company-days are too few for the 10-positions rule with a one-session hold.
"""

# Why it could show something: the model's inputs are public at t0, and the filing carries news (results, a raised or lowered
# target) that the same inputs partly describe. If the market discounts an unlikely target at once, a low z comes with a low
# return on the day and nothing is left for later windows; that is a statement about pricing, not a strategy.


def day_signal(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    hour = c.t0_at.dt.hour + c.t0_at.dt.minute / 60.0
    c["in_session"] = ((lab.shift(c.entry_day, -1) == c.t0_date) & (hour < 16.0)).astype(float)
    e = lab.events()
    by_day = c.groupby(["cik", "t0_date"])
    e = e.join(by_day["z"].mean().rename("z_day"), on=["cik", "t0_date"])
    e = e.join(by_day["in_session"].min().rename("in_session"), on=["cik", "t0_date"])
    return c, e


def run(lab):
    c, e = day_signal(lab)
    e["w"] = lab.cars(e, "entry_day", "entry_day", name="w")
    e["w_mkt"] = lab.cars(e, "entry_day", "entry_day", model="market", name="w_mkt")
    c["w_claim"] = lab.cars(c, "entry_day", "entry_day", name="w_claim")
    early = lab.early(e)
    inside = e.in_session == 1.0
    return {
        "primary": lab.slope(e, "w", "z_day", realized="entry_day"),
        "secondary": {
            "early_half": lab.slope(e[early], "w", "z_day", realized="entry_day"),
            "late_half": lab.slope(e[~early], "w", "z_day", realized="entry_day"),
            "size_control": lab.slope(e, "w", "z_day", realized="entry_day", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(e, "w_mkt", "z_day", realized="entry_day"),
            "claim_level_size_control": lab.slope(c, "w_claim", "z", realized="entry_day", controls=["log_revenue_q"]),
            "accepted_in_regular_hours_tradable": lab.slope(e[inside], "w", "z_day", realized="entry_day"),
            "accepted_outside_regular_hours": lab.slope(e[~inside], "w", "z_day", realized="entry_day"),
        },
    }
