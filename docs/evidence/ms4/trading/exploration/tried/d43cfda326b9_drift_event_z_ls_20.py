"""Long the company-days with a high mean fold-aware z of p, short those with a low one, each held for the 20 sessions after the entry close."""
NAME = "drift_event_z_ls_20"
FAMILY = "drift_clean"
KIND = "alpha"
SEEN = ""
PARENT = "drift_event_z_s1_20"
DESCRIPTION = """
Expected sign, written before the first run: POSITIVE (credible guidance is absorbed slowly). The same signal and the same legs
as the long-short secondary of drift_event_z_s1_20, here as the primary with its own stability checks; that secondary was
already seen when this file was written (+5.4% a year, t 0.6), so the primary of this file is a repetition, not a new look.

Unit: the company-day of issue (one row of lab.events() per company and t0 date; entry at the close of the latest entry day
among the day's claims). Signal: for each claim, p as a z-score against the earlier claims (strictly earlier t0 date) of the
same family and the same issue year, at least 30 of them; the company-day's signal is the mean of that z over its claims that
have one. Legs: long when the signal is above the 2/3 quantile of the signals of all earlier company-days (strictly earlier
t0 date, at least 100 of them), short when it is at or below their 1/3 quantile, no position otherwise. Nothing is fitted; the
signal is built from probability columns only and no count or presence of rows enters it.

Position: entered at the entry close, held through session 20 after it (it earns sessions 1 to 20), one position per
company-day. The resolving release of a claim falls inside these 20 sessions for about 2% of the claims (the guide's figure),
so the position leaves the release out and SEEN is "". A session counts only when each leg holds at least 10 positions: about
half of the sessions (the weeks between earnings seasons) are left out, and the alpha is the alpha of the sessions counted.

Primary: the gross alpha a year of long minus short on the three factors plus momentum (lab.long_short, default factors and
minimum of positions). Secondaries (the same calls whatever the data): the alpha of the same positions on the five factors plus
momentum; the primary on the company-days of the earlier and of the later half (lab.early); the legs taken from the variant
signal (the mean over the day's claims of the z of p against the claims of the same family of the last 90 days, at least 30);
the same legs entered at the close of session 5 and held through session 20 (sessions 6 to 20: without the tail of the
reaction to the same earnings release); and the other measure, the slope of the betas-only (ff3b) abnormal return of sessions
1 to 20 on the signal, plain and within the calendar month of the outcome (both repeat statistics of drift_event_z_s1_20).
"""

# Why it should work: as in drift_event_z_s1_20. If investors weigh reliable and unreliable guidance alike on the day, the
# price of a credible guider moves too little and corrects over the following weeks; a portfolio that buys the credible
# company-days and sells the others at the entry close earns that correction.


def company_days(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["z90"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=30, lookback_days=90)
    per_day = c.groupby(["cik", "t0_date"])[["z", "z90"]].mean()
    return lab.events().join(per_day, on=["cik", "t0_date"])


def run(lab):
    e = company_days(lab)
    e["a"], e["s5"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 5), lab.shift(e.entry_day, 20)
    e["drift20"] = lab.cars(e, "a", "b", model="ff3b", name="drift20")
    e["leg"] = lab.pit_legs(e, "z", min_history=100)
    e["leg90"] = lab.pit_legs(e, "z90", min_history=100)
    early = lab.early(e)
    primary = lab.long_short(e, "leg", entry="entry_day", last="b")
    pos = lab.positions(e, "leg", entry="entry_day", last="b")[0]  # the counts of positions are in the primary's record
    daily = lab.daily(pos)
    secondary = {
        "five_factors_mom": lab.alpha_of(daily, cost_bps=0.0, factors="ff5_mom"),
        "early_half": lab.long_short(e[early], "leg", entry="entry_day", last="b"),
        "late_half": lab.long_short(e[~early], "leg", entry="entry_day", last="b"),
        "legs_z_last_90_days": lab.long_short(e, "leg90", entry="entry_day", last="b"),
        "sessions_6_20": lab.long_short(e, "leg", entry="s5", last="b"),
        "slope_sessions_1_20": lab.slope(e, "drift20", "z", realized="b"),
        "slope_within_month": lab.slope(e, "drift20", "z", realized="b", fe="M"),
    }
    return {"primary": primary, "secondary": secondary}
