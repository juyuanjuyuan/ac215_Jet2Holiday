"""The priced-in hypothesis on headline claims (revenue, non-GAAP): given the verdict, does a higher probability go with a worse release return?"""
NAME = "react_headline"
FAMILY = "release_reaction"
KIND = "event"
SEEN = ("V5/V6 of the trading test: the signal is the claim's probability p alone (standardised within family and issue year) "
        "and the outcome is the release return car, both of which the seen Test 1 slopes hold for revenue and non-GAAP")
PARENT = "react_priced_in"
DESCRIPTION = """
Description of the release (KIND event, not a strategy). Why headline and non-headline claims should differ, argued before the
run: the release return is driven by the headline numbers (revenue and earnings per share against the analysts' consensus), and the
consensus is anchored on the company's revenue and non-GAAP guidance. If the probability of meeting that guidance is in the price,
a hit of a near-certain headline claim is "in line" and moves little, and a miss of one is a negative surprise against consensus.
The verdicts of capex, gross margin, directional and worded claims are rarely the news of the release, so their probability should
matter little for its return; pooling them (react_priced_in) dilutes the headline effect. So the headline families are the
primary, and the non-headline families a secondary expected near zero.

Unit: one claim. pz = the claim's p as a z-score against the earlier claims (strictly earlier t0_date) of the same family and issue
year (fold = the calendar year of t0_date), at least 30 of them (lab.pit_standardize(c, "p", by=["family", "fold"], kind="z",
min_history=30)), computed on all claims. hit = a copy of y. pz_hit = pz * hit, pz_miss = pz * (1 - hit). Headline rows: family
revenue or nongaap (a T0 column); non-headline: the other four families. Rows are selected only on family.
Primary: lab.reaction(h, "car", "pz", realized="day2", t0="y_known", controls=["hit"]) on the headline rows h: the slope of the
three-day three-factor release return on pz, given the verdict, per standard deviation, clustered by company (a release with
several headline claims counts once per claim). Expected sign NEGATIVE, written before the first run.
Secondaries, in this order, on the headline rows unless said: (1) car_mkt; (2) within the month (fe="M"); (3) controls hit and
log_revenue_q; (4, 5) the two halves by lab.early(h, t0="y_known"); (6) the slope on pz_hit with controls hit and pz_miss (near-
certain hits: expected negative); (7) the slope on pz_miss with controls hit and pz_hit (near-certain misses: expected negative and
larger in size); (8) |car| (absolute=True) on pz with controls hit and log_revenue_q; (9) the non-headline rows, the primary's
specification (expected near zero); (10) the non-headline rows within the month.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["pz"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["hit"] = c.y.astype(float)
    c["pz_hit"] = c.pz * c.hit
    c["pz_miss"] = c.pz * (1.0 - c.hit)
    head = c.family.isin(["revenue", "nongaap"])
    h, o = c[head], c[~head]
    e = lab.early(h, t0="y_known")
    kw = {"realized": "day2", "t0": "y_known"}
    primary = lab.reaction(h, "car", "pz", controls=["hit"], **kw)
    sec = {
        "car_mkt": lab.reaction(h, "car_mkt", "pz", controls=["hit"], **kw),
        "within_month": lab.reaction(h, "car", "pz", controls=["hit"], fe="M", **kw),
        "size_control": lab.reaction(h, "car", "pz", controls=["hit", "log_revenue_q"], **kw),
        "early_half": lab.reaction(h[e], "car", "pz", controls=["hit"], **kw),
        "late_half": lab.reaction(h[~e], "car", "pz", controls=["hit"], **kw),
        "pz_among_hits": lab.reaction(h, "car", "pz_hit", controls=["hit", "pz_miss"], **kw),
        "pz_among_misses": lab.reaction(h, "car", "pz_miss", controls=["hit", "pz_hit"], **kw),
        "abs_size_size_control": lab.reaction(h, "car", "pz", controls=["hit", "log_revenue_q"], absolute=True, **kw),
        "nonheadline": lab.reaction(o, "car", "pz", controls=["hit"], **kw),
        "nonheadline_within_month": lab.reaction(o, "car", "pz", controls=["hit"], fe="M", **kw),
    }
    return {"primary": primary, "secondary": sec}
