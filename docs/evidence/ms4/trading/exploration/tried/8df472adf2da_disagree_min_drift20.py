"""The weakest link of a company-day (the lowest within-family z-score among its claims) and the 20 sessions after it."""
import pandas as pd

NAME = "disagree_min_drift20"
FAMILY = "disagreement_within_t0"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Each claim's p is turned into a z-score against the earlier claims of its own
family (strictly earlier t0, at least 50 of them). Signal: the lowest of these z-scores among the claims of the company-day (the
weakest link); it is used only on company-days with at least two claims that have a z-score. THAT RESTRICTION IS A ROW-PRESENCE
CONDITION (rule 8): a claim is a row only if it was later resolved. The minimum also falls mechanically with the number of
claims, so the signal carries that count; this is part of the hypothesis (more promises, more chances that one fails) and is
separated in a secondary. Outcome: the three-factor abnormal return of the 20 sessions after the close of the event entry day
(sessions +1 to +20 from the latest entry day among the day's claims), realised on session +20. The signal is built from
probability columns only and the outcome is a fixed span of 20 sessions, which is why SEEN is empty; the resolving release falls
inside such a span for about 2% of the claims. Primary: the slope of that return on the minimum z-score, errors clustered by
company. Expected sign: positive (a weak link, a low minimum, is followed by lower returns).
The minimum is close to the mean z-score of the day (the composite family's signal; correlation about 0.9 on the search rows'
T0 columns), so the secondary with the mean as a control is the one that says whether the weak link adds anything of its own.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; on the market-adjusted return of the
same window; with the controls mean z-score of the day and number of z-scored claims (a count, rule 8, used only as a control);
with the lowest family mean of z on company-days with at least two families as the signal (the "at least two families" version,
again a row-presence condition); and the alpha of long the top third / short the bottom third of the minimum (breakpoints from
earlier company-days, at least 100), one position per company-day held from the event entry close for 20 sessions. That alpha
is the alpha of the sessions on which both legs hold 10 positions: many sessions between earnings seasons are dropped.
"""

# Why it could work: a guidance day is read by its headline numbers and taken as one message. If one of the promises is
# unlikely to be kept, that is a pending disappointment that the first reading misses; analysts work through the smaller lines
# over the following weeks, and misses are punished more than beats are rewarded (Skinner and Sloan), so the weakest
# claim, not the average one, should set the drift.

KEYS = ["cik", "t0_date"]


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    day = c.groupby(KEYS).agg(n_z=("z", "count"), z_low=("z", "min"), z_mean=("z", "mean")).reset_index()
    day["z_min"] = day["z_low"].where(day["n_z"] >= 2)
    fz = c.groupby(KEYS + ["family"])["z"].mean().unstack("family").reindex(columns=list(lab.FAMILIES))
    fam = pd.DataFrame({"fam_min": fz.min(axis=1).where(fz.notna().sum(axis=1) >= 2)}).reset_index()
    ev = lab.events().merge(day, on=KEYS, how="left").merge(fam, on=KEYS, how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["leg"] = lab.pit_legs(ev, "z_min", min_history=100)
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift", "z_min", realized="b"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "z_min", realized="b"),
            "late_half": lab.slope(ev[~early], "drift", "z_min", realized="b"),
            "size_control": lab.slope(ev, "drift", "z_min", realized="b", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(ev, "drift_mkt", "z_min", realized="b"),
            "beyond_mean_and_count": lab.slope(ev, "drift", "z_min", realized="b", controls=["z_mean", "n_z"]),
            "two_families_min": lab.slope(ev, "drift", "fam_min", realized="b"),
            "long_short_20": lab.long_short(ev, "leg", entry="entry_day", last="b"),
        },
    }
