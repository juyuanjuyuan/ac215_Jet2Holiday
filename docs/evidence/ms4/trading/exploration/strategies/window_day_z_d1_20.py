"""Company-day mean of the within-family z of p against the abnormal return of sessions 1 to 20 after the entry close."""
NAME = "window_day_z_d1_20"
FAMILY = "holding_window"
KIND = "slope"
SEEN = ""
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Signal: for each claim, its probability p as a z-score against the earlier claims
of its own family (strictly earlier t0, at least 50 of them: the reference line's signal); `z_day` is the mean of that z over the
claims of the company-day (claims without a z are left out of the mean; the claims are the later-resolved ones, as everywhere in
the lab, and no count is used). The unit is the company-day because the outcome is one number per company-day: the differences of
z inside a day cannot explain it, and a claim-level slope weights a day by its number of later-resolved claims.
Outcome: the three-factor abnormal return of the 20 sessions after the close of the company-day's entry day (sessions +1 to +20;
entry day = the latest entry day among its claims), realised on session +20. The resolving release of a claim falls inside this
window for about 2% of the claims; sessions +1 and +2 are, on most company-days, day +1 and +2 of the release that resolves the
company's EARLIER claims (guidance is issued with an earnings release).
Primary: the slope of that return on `z_day` (per standard deviation), no control, errors clustered by company.
Secondary: the same slope on the early and the late half (lab.early); with the size control log_revenue_q; with the size control
and the abnormal return of the entry day itself (known at the entry close: is the drift only the continuation of the reaction to
the filing?); on the market-adjusted return of the same window; the claim-level slope of the same window (from the claim's own
entry day) on the claim's z with the size control (the reference line's specification); and a long-short alpha: long the
company-days whose z_day is above the 2/3 quantile of the z_day of earlier company-days, short those at or below the 1/3 quantile
(at least 100 earlier company-days), each held from its entry close for 20 sessions (about half of the sessions are left out by
the 10-positions rule: it is the alpha of the sessions counted).
Tradable: yes, the signal is public before the entry close and the window starts after it.
"""

# Why it could work: a guidance filing tells the market the target, p says how likely the company is to meet it. If investors take
# the target at face value on the day and correct only as analysts revise their models and as intra-quarter news arrives, the
# companies with unlikely targets (low z) drift down and those with safe targets drift up in the weeks after the filing: a positive
# slope. If the market reads the same public features as the model at once, the slope is zero here (and shows on the entry day).

FIRST, LAST = 1, 20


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
            "long_short_20_sessions": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
