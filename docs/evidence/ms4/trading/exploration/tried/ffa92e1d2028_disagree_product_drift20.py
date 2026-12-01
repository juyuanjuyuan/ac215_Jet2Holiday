"""The chance that every claim of a company-day is fulfilled (the product of its raw probabilities) and the 20 sessions after it."""
import numpy as np

NAME = "disagree_product_drift20"
FAMILY = "disagreement_within_t0"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one company-day of issue (lab.events()). Signal: the log of the product of the raw probabilities p of all claims of the
company-day (the sum of log p): the log of the chance that every promise of the day is kept if the claims were independent. It
is used only on company-days with at least two claims. THE SIGNAL DEPENDS ON THE NUMBER OF CLAIMS AND THE RESTRICTION IS A
ROW-PRESENCE CONDITION (rule 8): a claim is a row only if it was later resolved, so both carry later information. The count is
essential to this signal (every further promise lowers the chance that all are kept; correlation with the number of claims
about -0.7 on the search rows' T0 columns) and it is separated in a secondary. Raw p is used, not a within-family z-score, so
the signal also carries the family mix (capex claims have a p near 0.34, the other families near 0.74). Nothing is fitted.
Outcome: the three-factor abnormal return of the 20 sessions after the close of the event entry day (sessions +1 to +20 from
the latest entry day among the day's claims), realised on session +20. The signal is built from probability columns and a count
only and the outcome is a fixed span of 20 sessions, which is why SEEN is empty; the resolving release falls inside such a span
for about 2% of the claims. Primary: the slope of that return on the log product, errors clustered by company. Expected sign:
positive (a low chance of a clean sheet is followed by lower returns).
Secondary: the same slope on the two halves of lab.early; with the control log_revenue_q; on the market-adjusted return of the
same window; with the number of claims of the day as a control (a count, rule 8: it shows what the probabilities add at a given
count); and the alpha of long the top third / short the bottom third of the log product (breakpoints from earlier company-days,
at least 100), one position per company-day held from the event entry close for 20 sessions. That alpha is the alpha of the
sessions on which both legs hold 10 positions: many sessions between earnings seasons are dropped.
"""

# Why it could work: a company that makes many promises at once, some of them unlikely, will probably break at least one, and
# a broken promise is punished more than a kept one is rewarded. The reader of the filing prices the headline, not the joint
# chance of all lines; analysts get to the smaller lines in the weeks after. A low joint chance should be followed by lower
# returns.

KEYS = ["cik", "t0_date"]


def run(lab):
    c = lab.claims
    c["log_p"] = np.log(c["p"])
    day = c.groupby(KEYS).agg(n_p=("log_p", "count"), log_sum=("log_p", "sum")).reset_index()
    day["log_prod"] = day["log_sum"].where(day["n_p"] >= 2)
    ev = lab.events().merge(day, on=KEYS, how="left")
    ev["a"], ev["b"] = lab.shift(ev.entry_day, 1), lab.shift(ev.entry_day, 20)
    ev["drift"] = lab.cars(ev, "a", "b", name="drift")
    ev["drift_mkt"] = lab.cars(ev, "a", "b", model="market", name="drift_mkt")
    ev["leg"] = lab.pit_legs(ev, "log_prod", min_history=100)
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "drift", "log_prod", realized="b"),
        "secondary": {
            "early_half": lab.slope(ev[early], "drift", "log_prod", realized="b"),
            "late_half": lab.slope(ev[~early], "drift", "log_prod", realized="b"),
            "size_control": lab.slope(ev, "drift", "log_prod", realized="b", controls=["log_revenue_q"]),
            "market_adjusted": lab.slope(ev, "drift_mkt", "log_prod", realized="b"),
            "at_given_count": lab.slope(ev, "drift", "log_prod", realized="b", controls=["n_p"]),
            "long_short_20": lab.long_short(ev, "leg", entry="entry_day", last="b"),
        },
    }
