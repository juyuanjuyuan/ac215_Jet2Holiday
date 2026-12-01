"""Revision of p against the company's previous guidance on the same target; the 20-session drift after the entry close."""
import pandas as pd

NAME = "revision_same_target_drift20"
FAMILY = "revision"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Signal dp: the claim's probability p minus the mean p of the same company's claims of the same family and the
same target period (target_fy, target_fq, target_is_fy) on the most recent strictly earlier t0_date that has such a claim. A
claim without a target period, or without such an earlier claim, has no signal and is left out by the slope (about 36% of the
search claims have one). The existence of the earlier claim is the presence of a row (rule 8: a claim is a row only if it was
later resolved); it decides which rows have a signal and is never a value of the signal. About one revision in seven compares
probabilities of two issue years (two folds of the model). Nothing is fitted.
Outcome: the three-factor abnormal return of the 20 sessions after the close of event_entry_day (sessions +1 to +20). The
window leaves the release out for most claims (the guide: the release falls inside it for about 2% of all claims; a revision
issued shortly before its release holds it more often, not measured). Primary: the slope of that return on dp, per standard
deviation, errors clustered by company, realised on the window's last day. All claims of a company-day share the outcome, so
the slope weights a company-day by its number of revised claims.
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; with the control p (the revision
next to the level); on the market-adjusted return of the same window; and a long-short alpha with one position per company-day:
the mean dp of the day's revised claims, long above the 2/3 quantile and short at or below the 1/3 quantile of the values of
earlier company-days (at least 100), held from the close of the event's entry day for 20 sessions. Sessions on which a leg
holds fewer than 10 positions (most sessions between earnings seasons) are left out of that alpha.
"""

# Why it could work: between two guidances on one target, p moves only when what the model sees moved (the guided range against
# the trailing actuals, the horizon left, the company's record). Investors read new guidance against the old one's level
# (raised or cut) and may be slow to price how much more or less achievable the target became: under-reaction gives a positive
# drift after an upward revision. If the change is in the price at the entry close, the slope is zero. A negative slope would
# say that p rises when the bar is lowered (a cut), followed by the usual drift after bad news.


def revision(c):
    """dp per claim, from T0 columns only: p minus the mean p of the previous company-day with the same target."""
    c["tkey"] = (c.cik.astype(str) + "|" + c.family.astype(str) + "|" + c.target_fy.astype(str) + "|"
                 + c.target_fq.astype(str) + "|" + c.target_is_fy.astype(str))
    day = c[c.target_fy.notna()].groupby(["tkey", "t0_date"]).p.mean()      # sorted by target key, then by t0_date
    prev = day.groupby(level="tkey").shift(1)
    c["dp"] = c.p - prev.reindex(pd.MultiIndex.from_arrays([c.tkey, c.t0_date])).values
    return c


def run(lab):
    c = revision(lab.claims)
    c["a"], c["b"] = lab.shift(c.event_entry_day, 1), lab.shift(c.event_entry_day, 20)
    c["drift20"] = lab.cars(c, "a", "b", name="drift20")
    c["drift20_mkt"] = lab.cars(c, "a", "b", model="market", name="drift20_mkt")
    early = lab.early(c)
    e = lab.events()
    e["dp_day"] = c.groupby(["cik", "t0_date"]).dp.mean().reindex(pd.MultiIndex.from_arrays([e.cik, e.t0_date])).values
    e["b"] = lab.shift(e.entry_day, 20)
    e["leg"] = lab.pit_legs(e, "dp_day", min_history=100)
    return {
        "primary": lab.slope(c, "drift20", "dp", realized="b"),
        "secondary": {
            "early_half": lab.slope(c[early], "drift20", "dp", realized="b"),
            "late_half": lab.slope(c[~early], "drift20", "dp", realized="b"),
            "size_control": lab.slope(c, "drift20", "dp", realized="b", controls=["log_revenue_q"]),
            "level_control": lab.slope(c, "drift20", "dp", realized="b", controls=["p"]),
            "market_adjusted": lab.slope(c, "drift20_mkt", "dp", realized="b"),
            "long_short_20_company_day": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
