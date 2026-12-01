"""The lottery conditioned on the market: unlikely claims the market cheered at t0, long, against those it punished, held to the release."""
NAME = "lottery_lowp_reaction"
FAMILY = "through_the_release"
KIND = "alpha"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim (all six families), claim level as Test 2 (a company with two claims in a leg is held twice).

Low-p claims: r, the rank of the claim's p against the earlier claims of its own family and issue year (lab.pit_standardize, kind
"rank", by family and fold = the issue year, at least 30 earlier claims), at or below 1/3. A third, not a fifth, because the tail
is split in two again: each leg then holds about a sixth of the claims, near the fifth of the unconditioned lottery.

Signal: the market's reaction to the filing, the market-adjusted return of the stock from the first session on or after the t0
date to the session after the company-day's event_entry_day (lab.cars, model "market"; two or three sessions). The row is dated
on the last session of that window (rb: t0= and entry= are rb), and nothing is measured before its close.
Legs: among the low-p claims, long those with a positive reaction, short those with a negative one (a reaction of exactly zero,
or a missing one, is in no leg). Each position is entered at the close of rb and held to day2 of the claim's resolving release
(lab.long_short default last); a claim not released by the lab's last day is held to it.
Primary: the gross alpha a year of this long-short portfolio (default factors and minimum of positions).

Expected sign, written before the run: positive. The market's reaction carries what the model does not see (the earnings
surprise, the guidance against the analysts' view), and investors underreact to earnings news: part of the correction arrives
over the following weeks and at the next release (Bernard and Thomas). For a claim the model calls unlikely, a market that
cheered marks the ambitious claims it believes; if the market is slow, they gain into and at the release that shows them met.

Secondaries: the long-short on the two halves (lab.early on rb); the same legs among the near-certain claims (r above 2/3), to see
whether anything found belongs to the lottery tail or to the reaction alone; the slope of car (the release, day0 to day2) on the
reaction among the low-p claims (the reaction is NaN for the other claims; dated rb, realized day2) with the size control
log_revenue_q, within the month (fe="M"), and with car_mkt; the slope of the position's own window, from the session after rb to
day2 (model ff3b, named "hold"), on the same signal, within the month, market-adjusted ("hold_mkt"), and with a control for the
stock's market-adjusted return over sessions -250 to -30 before its entry_day. The hold window includes the weeks after the
reaction (post-announcement drift) as well as the release.
The row set is conditional on later resolution (rule 8): a claim of the search is a row only if it was resolved by 2024.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["r"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    c["ra"] = lab.shift(c.t0_date, 0)
    c["rb"] = lab.shift(c.event_entry_day, 1)
    c["react"] = lab.cars(c, "ra", "rb", model="market")
    low, high = c.r <= 1 / 3, c.r > 2 / 3

    c["leg"], c["leg_high"] = None, None
    c.loc[low & (c.react > 0), "leg"] = "long"
    c.loc[low & (c.react < 0), "leg"] = "short"
    c.loc[high & (c.react > 0), "leg_high"] = "long"
    c.loc[high & (c.react < 0), "leg_high"] = "short"
    c["react_low"] = c.react.where(low)
    early = lab.early(c, t0="rb")

    c["a"] = lab.shift(c.rb, 1)
    c["hold"] = lab.cars(c, "a", "day2", model="ff3b", name="hold")
    c["hold_mkt"] = lab.cars(c, "a", "day2", model="market", name="hold_mkt")
    c["pa"], c["pb"] = lab.shift(c.entry_day, -250), lab.shift(c.entry_day, -30)
    c["pastret"] = lab.cars(c, "pa", "pb", model="market")

    kw = {"entry": "rb", "last": "day2", "t0": "rb"}
    sk = {"realized": "day2", "t0": "rb"}
    return {
        "primary": lab.long_short(c, "leg", **kw),
        "secondary": {
            "ls_early": lab.long_short(c[early], "leg", **kw),
            "ls_late": lab.long_short(c[~early], "leg", **kw),
            "ls_near_certain": lab.long_short(c, "leg_high", **kw),
            "slope_car_size": lab.slope(c, "car", "react_low", controls=["log_revenue_q"], **sk),
            "slope_car_M": lab.slope(c, "car", "react_low", fe="M", **sk),
            "slope_car_mkt": lab.slope(c, "car_mkt", "react_low", **sk),
            "slope_hold": lab.slope(c, "hold", "react_low", **sk),
            "slope_hold_M": lab.slope(c, "hold", "react_low", fe="M", **sk),
            "slope_hold_mkt": lab.slope(c, "hold_mkt", "react_low", **sk),
            "slope_hold_pastret": lab.slope(c, "hold", "react_low", controls=["pastret"], **sk),
        },
    }
