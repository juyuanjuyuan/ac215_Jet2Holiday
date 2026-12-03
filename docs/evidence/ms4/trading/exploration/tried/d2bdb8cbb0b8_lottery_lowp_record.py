"""The lottery conditioned on the company: unlikely claims of companies whose earlier unlikely claims came true more often than p said."""
NAME = "lottery_lowp_record"
FAMILY = "through_the_release"
KIND = "alpha"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim (all six families), claim level as Test 2 (a company with two claims in a leg is held twice).

Low-p claims: r, the rank of the claim's p against the earlier claims of its own family and issue year (lab.pit_standardize, kind
"rank", by family and fold = the issue year, at least 30 earlier claims), at or below 1/3. A third, not a fifth, because the tail
is split in two again (each leg near a sixth of the claims) and the record below needs the company's earlier low-p claims.

Signal: the company's record on its unlikely claims: the mean of y - p over the company's earlier low-p claims (the same
definition of low-p) whose verdict was public strictly before the claim's t0 date (lab.pit_history over the low-p claims only, by
company, realized="y_known", at least two such verdicts: one verdict is a coin, two is the least that can be called a record).
Legs: among the low-p claims, long those whose company's record is positive (its unlikely claims came true more often than the
model said), short those whose record is negative. Each position is entered at the close of the claim's entry_day and held to day2
of its resolving release (lab.long_short defaults); a claim not released by the lab's last day is held to it.
Primary: the gross alpha a year of this long-short portfolio (default factors and minimum of positions).

Expected sign, written before the run: positive. The model learns a company's habit of delivering on ambitious guidance only
slowly (a fold is trained on labels public before the year before), and if investors, like the model, discount every ambitious
claim alike, the claims of a company that keeps meeting them are underpriced and gain into and at the release that shows them met.

Secondaries: the long-short on the two halves (lab.early on t0_date); the slope of car (the release, day0 to day2) on the record
among the low-p claims (NaN for the other claims; realized day2) with the size control log_revenue_q, within the month (fe="M"),
and with car_mkt; the slope of the position's own window, from the session after entry_day to day2 (model ff3b, named "hold"), on
the same signal, within the month, market-adjusted ("hold_mkt"), and with a control for the stock's market-adjusted return over
sessions -250 to -30 before its entry_day.
The row set is conditional on later resolution (rule 8): a claim of the search is a row only if it was resolved by 2024.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["r"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    low = c.r <= 1 / 3
    lo = c[low].copy()
    lo["s"] = lo.y - lo.p
    c["record"] = lab.pit_history(lo, "s", "y_known", by="cik", stat="mean", min_history=2)

    c["leg"] = None
    c.loc[low & (c.record > 0), "leg"] = "long"
    c.loc[low & (c.record < 0), "leg"] = "short"
    early = lab.early(c)

    c["a"] = lab.shift(c.entry_day, 1)
    c["hold"] = lab.cars(c, "a", "day2", model="ff3b", name="hold")
    c["hold_mkt"] = lab.cars(c, "a", "day2", model="market", name="hold_mkt")
    c["pa"], c["pb"] = lab.shift(c.entry_day, -250), lab.shift(c.entry_day, -30)
    c["pastret"] = lab.cars(c, "pa", "pb", model="market")

    return {
        "primary": lab.long_short(c, "leg"),
        "secondary": {
            "ls_early": lab.long_short(c[early], "leg"),
            "ls_late": lab.long_short(c[~early], "leg"),
            "slope_car_size": lab.slope(c, "car", "record", realized="day2", controls=["log_revenue_q"]),
            "slope_car_M": lab.slope(c, "car", "record", realized="day2", fe="M"),
            "slope_car_mkt": lab.slope(c, "car_mkt", "record", realized="day2"),
            "slope_hold": lab.slope(c, "hold", "record", realized="day2"),
            "slope_hold_M": lab.slope(c, "hold", "record", realized="day2", fe="M"),
            "slope_hold_mkt": lab.slope(c, "hold_mkt", "record", realized="day2"),
            "slope_hold_pastret": lab.slope(c, "hold", "record", realized="day2", controls=["pastret"]),
        },
    }
