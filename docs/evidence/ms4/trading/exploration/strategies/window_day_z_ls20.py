"""Long-short of company-days on the mean within-family z of p, each held 20 sessions from its entry close."""
NAME = "window_day_z_ls20"
FAMILY = "holding_window"
KIND = "alpha"
SEEN = ""
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one company-day of issue (lab.events()), one position per company-day. Signal: for each claim, its probability p as a
z-score against the earlier claims of its own family (strictly earlier t0, at least 50 of them: the reference line's signal);
`z_day` is the mean of that z over the claims of the company-day (claims without a z are left out of the mean; the claims are the
later-resolved ones, as everywhere in the lab, and no count is used). Legs: long the company-days whose z_day is above the 2/3
quantile of the z_day of earlier company-days (strictly earlier t0 date, at least 100 of them), short those at or below the 1/3
quantile.
Primary: the gross alpha a year (three factors plus momentum) of that long-short portfolio, each position entered at the close of
the company-day's entry day (the latest among its claims) and held for the next 20 sessions. The resolving release of a claim
falls inside the span for about 2% of the claims. About half of the sessions, those between earnings seasons, are left out by
the 10-positions rule: the alpha is the alpha of the sessions counted.
The span of 20 sessions is the primary and 5 the secondary because a week holds a quarter of the positions, so that few sessions
outside the peak of an earnings season pass the 10-positions rule, and it turns the portfolio over four times as fast.
Secondary: the same portfolio held 5 sessions; the primary on the company-days of the early and of the late half (lab.early); the
primary's daily returns on the five factors plus momentum; the claim-level portfolio of the reference line (each claim a
position, legs from the earlier p of its family, at least 100) held 20 sessions from the claim's own entry close; and the other
measure, the slope of the three-factor abnormal return of sessions +1 to +20 on z_day (the primary of window_day_z_d1_20).
Tradable: yes, the signal is public before the entry close; net of 10 bps a side is in the same record.
"""

# Why it could work: as window_day_z_d1_20. If investors take a target at face value on the day and learn only over the following
# weeks that an unlikely one (low z) will be missed, a portfolio long the safe targets and short the unlikely ones earns an alpha
# in the month after the filing, without waiting for the release.

SPAN, SHORT_SPAN = 20, 5


def day_signal(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    e = lab.events()
    e = e.join(c.groupby(["cik", "t0_date"])["z"].mean().rename("z_day"), on=["cik", "t0_date"])
    e["leg"] = lab.pit_legs(e, "z_day", min_history=100)
    return c, e


def run(lab):
    c, e = day_signal(lab)
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, SPAN)
    e["b_short"] = lab.shift(e.entry_day, SHORT_SPAN)
    e["w"] = lab.cars(e, "a", "b", name="w")
    c["leg"] = lab.pit_legs(c, "p", by="family", min_history=100)
    c["b"] = lab.shift(c.entry_day, SPAN)
    early = lab.early(e)
    pos, counts = lab.positions(e, "leg", entry="entry_day", last="b")
    daily = lab.daily(pos)
    return {
        "primary": lab.long_short(e, "leg", entry="entry_day", last="b"),
        "secondary": {
            "hold_5_sessions": lab.long_short(e, "leg", entry="entry_day", last="b_short"),
            "early_half": lab.long_short(e[early], "leg", entry="entry_day", last="b"),
            "late_half": lab.long_short(e[~early], "leg", entry="entry_day", last="b"),
            "five_factors_and_momentum": lab.alpha_of(daily, cost_bps=0.0, factors="ff5_mom"),
            "claim_level_legs_20_sessions": lab.long_short(c, "leg", entry="entry_day", last="b"),
            "slope_sessions_1_to_20": lab.slope(e, "w", "z_day", realized="b"),
        },
    }
