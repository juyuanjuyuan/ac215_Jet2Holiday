"""Dispersion of the probabilities issued on one company-day (SD of their within-family z-scores) and the 20 sessions after it."""
import pandas as pd

NAME = "disagree_sd_drift20"
FAMILY = "disagreement_within_t0"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Each claim's p is turned into a z-score against the earlier claims of its own
family (strictly earlier t0, at least 50 of them). Signal: the sample standard deviation (ddof 1) of these z-scores over the
claims of the company-day; it exists only on company-days with at least two claims that have a z-score. THAT RESTRICTION IS A
ROW-PRESENCE CONDITION (rule 8): a claim is a row only if it was later resolved, so "two or more claims" carries later
information, and it is essential here because disagreement needs two probabilities. The SD was chosen over the range (max minus
min) as the primary because the range grows mechanically with the number of claims and the SD does not in expectation.
Outcome: the three-factor abnormal return of the 20 sessions after the close of the event entry day (sessions +1 to +20 from the
latest entry day among the day's claims), realised on session +20. The signal is built from probability columns only and the
outcome is a fixed span of 20 sessions, which is why SEEN is empty; the resolving release falls inside such a span for about 2%
of the claims. Primary: the slope of that return on the SD, errors clustered by company. Expected sign: negative.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; on the market-adjusted return of the
same window; with the controls mean z-score of the day and number of z-scored claims (a count, rule 8, used only as a control);
with the range (max minus min) as the signal; with the range of the family means of z on company-days with at least two families
(the "at least two families" version, again a row-presence condition); and the alpha of long the top third / short the bottom
third of the SD (breakpoints from earlier company-days, at least 100), one position per company-day held from the event entry
close for 20 sessions. That alpha is the alpha of the sessions on which both legs hold 10 positions: many sessions between
earnings seasons are dropped.
"""

# Why it could work: guidance whose parts disagree (one claim likely, another unlikely) is a mixed message. Readers anchor on
# the headline claim and take the day's guidance at face value; the weak part is worked out slowly by analysts in the weeks
# after (limited attention), and with differing readings the optimists set the price (Miller; Diether, Malloy and Scherbina for
# analyst dispersion). Both say: more dispersion, lower abnormal return in the following weeks.

KEYS = ["cik", "t0_date"]


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    day = c.groupby(KEYS).agg(n_z=("z", "count"), z_min=("z", "min"), z_max=("z", "max"), z_mean=("z", "mean"),
                              z_sd=("z", "std")).reset_index()
    day["z_range"] = (day["z_max"] - day["z_min"]).where(day["n_z"] >= 2)
    fz = c.groupby(KEYS + ["family"])["z"].mean().unstack("family").reindex(columns=list(lab.FAMILIES))
    fam = pd.DataFrame({"fam_range": (fz.max(axis=1) - fz.min(axis=1)).where(fz.notna().sum(axis=1) >= 2)}).reset_index()
    ev = lab.events().merge(day, on=KEYS, how="left").merge(fam, on=KEYS, how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["leg"] = lab.pit_legs(ev, "z_sd", min_history=100)
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift", "z_sd", realized="b"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "z_sd", realized="b"),
            "late_half": lab.slope(ev[~early], "drift", "z_sd", realized="b"),
            "size_control": lab.slope(ev, "drift", "z_sd", realized="b", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(ev, "drift_mkt", "z_sd", realized="b"),
            "beyond_mean_and_count": lab.slope(ev, "drift", "z_sd", realized="b", controls=["z_mean", "n_z"]),
            "range": lab.slope(ev, "drift", "z_range", realized="b"),
            "two_families_range": lab.slope(ev, "drift", "fam_range", realized="b"),
            "long_short_20": lab.long_short(ev, "leg", entry="entry_day", last="b"),
        },
    }
