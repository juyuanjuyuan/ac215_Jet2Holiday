"""A named conflict on one company-day: the revenue z-score minus the non-GAAP z-score, and the 20 sessions after it."""
import pandas as pd

NAME = "disagree_conflict_drift20"
FAMILY = "disagreement_within_t0"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Each claim's p is turned into a z-score against the earlier claims of its own
family (strictly earlier t0, at least 50 of them). Signal: the mean z-score of the day's revenue claims minus the mean z-score
of its non-GAAP claims; it exists only on company-days that have a z-scored claim of both families. THAT RESTRICTION IS A
ROW-PRESENCE CONDITION (rule 8): a claim is a row only if it was later resolved, so "has both families" carries later
information; it is essential because a conflict needs both. Outcome: the three-factor abnormal return of the 20 sessions after
the close of the event entry day (sessions +1 to +20 from the latest entry day among the day's claims), realised on session +20.
The signal is built from probability columns only and the outcome is a fixed span of 20 sessions, which is why SEEN is empty;
the resolving release falls inside such a span for about 2% of the claims. Primary: the slope of that return on the conflict,
errors clustered by company. Expected sign: negative (revenue promise credible, earnings promise not: lower returns), held with
little confidence, see the comment.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; on the market-adjusted return of the
same window; with the mean of the two z-scores as a control; the slope on the absolute value of the conflict (unsigned
disagreement of the two headline families; expected negative); and the alpha of long the top third / short the bottom third of
the conflict (breakpoints from earlier company-days, at least 100), one position per company-day held from the event entry close
for 20 sessions. That alpha is the alpha of the sessions on which both legs hold 10 positions; with about 200 such company-days a
year most sessions are dropped.
"""

# Why it could work: the two headline lines of a guidance day are revenue and non-GAAP earnings. When the model finds the
# revenue promise credible and the earnings promise not, the gap is a margin that is unlikely to be delivered; the bottom line
# is what the consensus tracks, so a pending earnings shortfall should weigh more than a pending revenue shortfall with
# earnings intact, and analysts cut estimates in the weeks after. The opposite reading (revenue matters more for growth
# companies, Ertimur, Livnat and Martikainen) is defensible too, so the sign is a weak prior and the unsigned version is a secondary.

KEYS = ["cik", "t0_date"]


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    fz = c.groupby(KEYS + ["family"])["z"].mean().unstack("family").reindex(columns=list(lab.FAMILIES))
    fam = pd.DataFrame({"conflict": fz["revenue"] - fz["nongaap"], "level": (fz["revenue"] + fz["nongaap"]) / 2}).reset_index()
    fam["abs_conflict"] = fam["conflict"].abs()
    ev = lab.events().merge(fam, on=KEYS, how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["leg"] = lab.pit_legs(ev, "conflict", min_history=100)
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift", "conflict", realized="b"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "conflict", realized="b"),
            "late_half": lab.slope(ev[~early], "drift", "conflict", realized="b"),
            "size_control": lab.slope(ev, "drift", "conflict", realized="b", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(ev, "drift_mkt", "conflict", realized="b"),
            "beyond_level": lab.slope(ev, "drift", "conflict", realized="b", controls=["level"]),
            "unsigned": lab.slope(ev, "drift", "abs_conflict", realized="b"),
            "long_short_20": lab.long_short(ev, "leg", entry="entry_day", last="b"),
        },
    }
