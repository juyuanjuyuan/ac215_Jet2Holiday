"""Company-day mean of the within-family z of p against the abnormal return of sessions 1 to 5 after the entry close."""
NAME = "window_day_z_d1_5"
FAMILY = "holding_window"
KIND = "slope"
SEEN = ""
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Signal: for each claim, its probability p as a z-score against the earlier claims
of its own family (strictly earlier t0, at least 50 of them: the reference line's signal); `z_day` is the mean of that z over the
claims of the company-day (claims without a z are left out of the mean; the claims are the later-resolved ones, as everywhere in
the lab, and no count is used). The unit is the company-day because the outcome is one number per company-day.
Outcome: the three-factor abnormal return of the 5 sessions after the close of the company-day's entry day (sessions +1 to +5;
entry day = the latest entry day among its claims), realised on session +5. The resolving release of a claim falls inside this
window for well under 2% of the claims; sessions +1 and +2 are, on most company-days, day +1 and +2 of the release that resolves
the company's EARLIER claims (guidance is issued with an earnings release).
Primary: the slope of that return on `z_day` (per standard deviation), no control, errors clustered by company.
Secondary: the same slope on the early and the late half (lab.early); with the size control log_revenue_q; with the size control
and the abnormal return of the entry day itself (known at the entry close); on the market-adjusted return of the same window; the
claim-level slope of the same window (from the claim's own entry day) on the claim's z with the size control (the reference
line's specification); and a long-short alpha: long the company-days whose z_day is above the 2/3 quantile of the z_day of earlier
company-days, short those at or below the 1/3 quantile (at least 100 earlier company-days), each held from its entry close for 5
sessions (most sessions outside the earnings seasons are left out by the 10-positions rule: it is the alpha of the sessions
counted).
Tradable: yes, the signal is public before the entry close and the window starts after it.
"""

# Why it could work: the first week after a guidance filing is when analysts publish revised models and notes and when slower
# investors trade on the filing. If the market takes the target at face value on the day and the doubt about an unlikely target
# (low z) is priced only as those notes come out, the first five sessions carry a positive slope. If the doubt is priced on the
# day itself, nothing is left here.

FIRST, LAST = 1, 5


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
    e["w"] = lab.cars(e, "a", "b", name="w")
    e["w_mkt"] = lab.cars(e, "a", "b", model="market", name="w_mkt")
    e["ar0"] = lab.cars(e, "entry_day", "entry_day")
    c["a"], c["b"] = lab.shift(c.entry_day, FIRST), lab.shift(c.entry_day, LAST)
    c["w_claim"] = lab.cars(c, "a", "b", name="w_claim")
    early = lab.early(e)
    return {
        "primary": lab.slope(e, "w", "z_day", realized="b"),
        "secondary": {
            "early_half": lab.slope(e[early], "w", "z_day", realized="b"),
            "late_half": lab.slope(e[~early], "w", "z_day", realized="b"),
            "size_control": lab.slope(e, "w", "z_day", realized="b", controls=["log_revenue_q"]),
            "size_and_entry_day_return_controls": lab.slope(e, "w", "z_day", realized="b", controls=["log_revenue_q", "ar0"]),
            "market_adjusted": lab.slope(e, "w_mkt", "z_day", realized="b"),
            "claim_level_size_control": lab.slope(c, "w_claim", "z", realized="b", controls=["log_revenue_q"]),
            "long_short_5_sessions": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
