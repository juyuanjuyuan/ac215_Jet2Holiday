"""A named conflict on one company-day: the z-score of its full-year claims minus that of its quarter claims, at the first release."""
import pandas as pd

NAME = "disagree_horizon_release"
FAMILY = "disagreement_within_t0"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Each claim's p is turned into a z-score against the earlier claims of its own
family (strictly earlier t0, at least 50 of them). Signal: the mean z-score of the day's full-year claims (target_is_fy True)
minus the mean z-score of its quarter claims (target_is_fy False); claims without a target period type are not used. It exists
only on company-days that have a z-scored claim of both kinds (about 1,100 of the search company-days, 280 a year). THAT
RESTRICTION IS A ROW-PRESENCE CONDITION (rule 8): a claim is a row only if it was later resolved, so "has both kinds" carries
later information; it is essential because a conflict needs both. Nothing is fitted.
Outcome: car_first, the three-day abnormal return at the earliest release among the day's claims (the release that reports the
guided quarter), realised on first_day2. Primary: the slope of car_first on the conflict, errors clustered by company. Expected
sign: positive (the year's promise less credible than the quarter's: a lower return when the quarter is reported).
SEEN is empty because the signal is not built from probability columns alone: it sorts the day's probabilities by a feature of
the claim, the length of its target period (the guide's rule names the horizon), and V5/V6 never split a day by horizon. The
outcome does hold the release; a reviewer who reads the rule more strictly should move the file to the seen kind.
A difference of two z-scores cannot be told from two different slopes on the two levels: the secondary with the mean of the two
z-scores as a control shows the conflict at a given level, and a slope on the quarter claims alone would explain it as well.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the mean of the two z-scores as a
control; with the conflict taken inside a family only (the mean, over the day's families that have both kinds, of full-year z
minus quarter z); the slope of the three-factor abnormal return of the 20 sessions after the event entry close (realised on
session +20; the release falls inside that span for about 2% of the claims) on the conflict; and the alpha of long the top
third / short the bottom third of the conflict (breakpoints from earlier company-days, at least 100), one position per
company-day held from the event entry close to the close of day +2 of its first release. There is no market-adjusted car_first
in the lab, so that secondary is absent.
"""

# Why it could work: a company that guides a quarter it can meet and keeps a full-year number it probably cannot is promising
# a ramp in the back half of the year. Analysts anchor on the year's number as long as management repeats it; the gap shows
# when the next quarter is reported and the year's guidance is confirmed or cut, so a year's promise that is weak next to the
# quarter's should be followed by a lower abnormal return at that release.

KEYS = ["cik", "t0_date"]
KINDS = ["year", "quarter"]


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    c["span"] = c["target_is_fy"].map({True: "year", False: "quarter"})
    hz = c.groupby(KEYS + ["span"])["z"].mean().unstack("span").reindex(columns=KINDS)
    day = pd.DataFrame({"conflict": hz["year"] - hz["quarter"], "level": (hz["year"] + hz["quarter"]) / 2}).reset_index()
    fz = c.groupby(KEYS + ["family", "span"])["z"].mean().unstack("span").reindex(columns=KINDS)
    same = (fz["year"] - fz["quarter"]).groupby(level=KEYS).mean().rename("same_family").reset_index()
    ev = lab.events().merge(day, on=KEYS, how="left").merge(same, on=KEYS, how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    ev["leg"] = lab.pit_legs(ev, "conflict", min_history=100)
    early = lab.early(ev)
    out, done = "car_first", "first_day2"
    return {
        "primary": lab.slope(ev, out, "conflict", realized=done),
        "secondary": {
            "early_half": lab.slope(ev[early], out, "conflict", realized=done),
            "late_half": lab.slope(ev[~early], out, "conflict", realized=done),
            "size_control": lab.slope(ev, out, "conflict", realized=done, controls=["log_revenue_q"]),
            "beyond_level": lab.slope(ev, out, "conflict", realized=done, controls=["level"]),
            "same_family_pairs": lab.slope(ev, out, "same_family", realized=done),
            "drift_20": lab.slope(ev, "drift", "conflict", realized="b"),
            "long_short_to_first_release": lab.long_short(ev, "leg", entry="entry_day", last="first_day2"),
        },
    }
