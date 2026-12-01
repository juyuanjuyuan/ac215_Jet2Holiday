"""The owner's priced-in hypothesis as a description of the release: given the verdict, does a higher p go with a worse release return?"""
NAME = "react_priced_in"
FAMILY = "release_reaction"
KIND = "event"
SEEN = ("V5/V6 of the trading test: the signal is the claim's probability p alone (standardised within family and issue year) "
        "and the outcome is the release return car, both of which the seen Test 1 slopes hold; here the verdict is a control")
PARENT = ""
DESCRIPTION = """
Designated description of the release (KIND event, not a strategy; no position can trade it, because the return and the verdict
arrive together). The owner's hypothesis, written when the project started: a near-certain claim moves the price little when it
comes true, because its fulfilment is already in the price, and a lot when it misses; so, given the verdict, the release return
should fall as the probability rises (a hit of a near-certain claim adds little, a miss of one costs much).

Unit: one claim (all claims of one release share its car, so a release is weighted by its number of claims).
Signal: pz = the claim's probability p (M4-15's kept model) as a z-score against the earlier claims (strictly earlier t0_date) of
the same family and the same issue year (fold = the calendar year of t0_date, a T0 fact), at least 30 of them, else NaN
(lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)).
hit = a copy of the verdict y (1 fulfilled, 0 not), public on y_known.
Primary: lab.reaction(c, "car", "pz", realized="day2", t0="y_known", controls=["hit"]): the slope of the three-day abnormal return of
the resolving release (day0 to day2, three-factor) on pz, with the verdict as a control, per standard deviation of pz, errors
clustered by company. Expected sign NEGATIVE, written before the first run.
Secondaries, in this order: (1) the same with the market-adjusted release return car_mkt; (2) the primary within the calendar month
of the outcomes (fe="M"); (3) the primary with controls hit and log_revenue_q; (4, 5) the primary on the two halves
c[lab.early(c, t0="y_known")] and c[~lab.early(c, t0="y_known")]; (6) the size of the release return, |car| (absolute=True), on pz
with hit as control: does a near-certain claim move the price less? (expected negative on balance, since about four claims in five
are hits, but the hypothesis says it rises with p among misses); (7) the slope on pz among hits, without filtering rows:
pz_hit = pz * hit, pz_miss = pz * (1 - hit), lab.reaction on pz_hit with controls hit and pz_miss (expected negative); (8) the slope
on pz among misses: lab.reaction on pz_miss with controls hit and pz_hit (expected negative, and larger in size than (7) if a miss
of a near-certain claim costs more than a hit of it adds). In (7) and (8) the slope is per standard deviation of pz_hit or pz_miss
over all rows (zeros included for the other verdict), so their sizes are not directly comparable with the primary.
Confirmed outside the corrected family, without a verdict, as a description of the release.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["pz"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["hit"] = c.y.astype(float)
    c["pz_hit"] = c.pz * c.hit
    c["pz_miss"] = c.pz * (1.0 - c.hit)
    e = lab.early(c, t0="y_known")
    kw = {"realized": "day2", "t0": "y_known"}
    primary = lab.reaction(c, "car", "pz", controls=["hit"], **kw)
    sec = {
        "car_mkt": lab.reaction(c, "car_mkt", "pz", controls=["hit"], **kw),
        "within_month": lab.reaction(c, "car", "pz", controls=["hit"], fe="M", **kw),
        "size_control": lab.reaction(c, "car", "pz", controls=["hit", "log_revenue_q"], **kw),
        "early_half": lab.reaction(c[e], "car", "pz", controls=["hit"], **kw),
        "late_half": lab.reaction(c[~e], "car", "pz", controls=["hit"], **kw),
        "abs_size": lab.reaction(c, "car", "pz", controls=["hit"], absolute=True, **kw),
        "pz_among_hits": lab.reaction(c, "car", "pz_hit", controls=["hit", "pz_miss"], **kw),
        "pz_among_misses": lab.reaction(c, "car", "pz_miss", controls=["hit", "pz_hit"], **kw),
    }
    return {"primary": primary, "secondary": sec}
