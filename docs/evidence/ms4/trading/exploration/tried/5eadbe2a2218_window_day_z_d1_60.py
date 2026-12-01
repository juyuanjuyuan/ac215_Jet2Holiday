"""Company-day mean of the within-family z of p against the abnormal return of sessions 1 to 60 after the entry close (SEEN)."""
NAME = "window_day_z_d1_60"
FAMILY = "holding_window"
KIND = "slope"
SEEN = (
    "V6b of the trading test (Test 1 and Test 2 within family): a probability-only signal with a 60-session span after the "
    "entry close, which holds the resolving release of many claims and most of Test 2's holding period"
)
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
The one longer window of the holding_window family, run for comparison with the windows of at most 20 sessions; it relates to a
seen result and is not a candidate for the corrected family.
Unit: one company-day of issue (lab.events()). Signal: for each claim, its probability p as a z-score against the earlier claims
of its own family (strictly earlier t0, at least 50 of them: the reference line's signal); `z_day` is the mean of that z over the
claims of the company-day (claims without a z are left out of the mean; the claims are the later-resolved ones, as everywhere in
the lab, and no count is used).
Outcome: the three-factor abnormal return of the 60 sessions after the close of the company-day's entry day (sessions +1 to +60,
about one quarter; entry day = the latest among its claims), realised on session +60. A span of 60 sessions and not a hold to
period_end, so that the window is on the same clock as the shorter ones and is one number per company-day. The company's next
quarterly release comes about 63 sessions after an earnings-day filing, so the span ends just before it for many company-days
and holds it for others (and it holds the resolving release of claims with a shorter horizon).
Primary: the slope of that return on `z_day` (per standard deviation), no control, errors clustered by company.
Secondary: the same slope on the early and the late half (lab.early); with the size control log_revenue_q; with the size control
and the abnormal return of the entry day (known at the entry close); on the market-adjusted return of the same window; the slope
of the abnormal return of sessions +21 to +60 alone (what comes after the first month); the claim-level slope of the 60-session
window (from the claim's own entry day) on the claim's z with the size control (the reference line's specification); and a
long-short alpha: long the company-days whose z_day is above the 2/3 quantile of the z_day of earlier company-days, short those
at or below the 1/3 quantile (at least 100 earlier company-days), each held from its entry close for 60 sessions.
Tradable: yes, the signal is public before the entry close and the window starts after it.
"""

# Why it could work: as window_day_z_d1_20, over a quarter: if the doubt about an unlikely target (low z) reaches the price only
# as the quarter's news arrives (analyst revisions, pre-announcements, peers' results), the drift runs up to the next release and
# the slope is positive. It is the bridge between the short windows and the seen hold to the release.

FIRST, LAST, MONTH = 1, 60, 21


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
    e["a_late"] = lab.shift(e.entry_day, MONTH)
    e["w"] = lab.cars(e, "a", "b", name="w")
    e["w_mkt"] = lab.cars(e, "a", "b", model="market", name="w_mkt")
    e["w_late"] = lab.cars(e, "a_late", "b", name="w_late")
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
            "sessions_21_to_60": lab.slope(e, "w_late", "z_day", realized="b"),
            "claim_level_size_control": lab.slope(c, "w_claim", "z", realized="b", controls=["log_revenue_q"]),
            "long_short_60_sessions": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
