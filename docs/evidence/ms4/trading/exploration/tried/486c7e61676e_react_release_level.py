"""The priced-in hypothesis with one row per release: the release's mean within-family probability against its return, given its share of hits."""
NAME = "react_release_level"
FAMILY = "release_reaction"
KIND = "event"
SEEN = ("V5/V6 of the trading test: the signal is the probabilities of the release's claims alone (standardised within family "
        "and issue year) and the outcome is the release return car, both of which the seen Test 1 slopes hold")
PARENT = "react_priced_in"
DESCRIPTION = """
Description of the release (KIND event, not a strategy), the same question as react_priced_in with the release, not the claim, as
the unit, so that a release with many claims is counted once. The owner's hypothesis: a near-certain claim moves the price little
when it comes true (its fulfilment is in the price) and a lot when it misses; so, given how many of the release's claims came true,
the release return should fall as the release's claims were more probable.

Rows: lab.claims. pz = the claim's p as a z-score against the earlier claims (strictly earlier t0_date) of the same family and issue
year (fold = the calendar year of t0_date), at least 30 of them (lab.pit_standardize(c, "p", by=["family", "fold"], kind="z",
min_history=30)). hit = a copy of y. A release is a company (cik) and its day0; its claims are the claims of that cik with that
day0 (they share car). Over the release's claims that have a pz: pz_rel = the mean pz; hit_rel = the share of hits; pzh_rel = the
mean of pz * hit and pzm_rel = the mean of pz * (1 - hit) (so pz_rel = pzh_rel + pzm_rel). The release is dated t0_rel = the latest
y_known of its claims, and only when every claim of the release has a y_known (else no signal), since the share of hits is complete
only then. One claim per release carries the release's values (the one with the smallest claim_id); the other claims get NaN and
are left out by the measure (every row is passed).
Primary: lab.reaction(c, "car", "pz_rel", realized="day2", t0="t0_rel", controls=["hit_rel"]): the slope of the release's three-day
three-factor abnormal return on pz_rel, given hit_rel, per standard deviation, clustered by company. Expected sign NEGATIVE, written
before the first run.
Secondaries, in this order: (1) car_mkt; (2) within the month (fe="M"); (3) controls hit_rel and log_revenue_q (of the
representative claim); (4, 5) the two halves by lab.early(c, t0="t0_rel"); (6) |car| (absolute=True) on pz_rel given hit_rel; (7) the
same with log_revenue_q; (8) the slope on pzh_rel with controls hit_rel and pzm_rel (the probability of the release's hits;
expected negative); (9) the slope on pzm_rel with controls hit_rel and pzh_rel (the probability of its misses; expected negative).
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["pz"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["hit"] = c.y.astype(float)
    c["h_"] = c.hit.where(c.pz.notna())
    c["pzh"] = c.pz * c.hit
    c["pzm"] = c.pz * (1.0 - c.hit)
    g = c.groupby(["cik", "day0"])
    complete = g.y_known.transform("count") == g.claim_id.transform("size")
    rep = (c.claim_id == g.claim_id.transform("min")) & complete
    c["t0_rel"] = g.y_known.transform("max").where(complete)
    c["pz_rel"] = g.pz.transform("mean").where(rep)
    c["hit_rel"] = g.h_.transform("mean").where(rep)
    c["pzh_rel"] = g.pzh.transform("mean").where(rep)
    c["pzm_rel"] = g.pzm.transform("mean").where(rep)
    e = lab.early(c, t0="t0_rel")
    kw = {"realized": "day2", "t0": "t0_rel"}
    primary = lab.reaction(c, "car", "pz_rel", controls=["hit_rel"], **kw)
    sec = {
        "car_mkt": lab.reaction(c, "car_mkt", "pz_rel", controls=["hit_rel"], **kw),
        "within_month": lab.reaction(c, "car", "pz_rel", controls=["hit_rel"], fe="M", **kw),
        "size_control": lab.reaction(c, "car", "pz_rel", controls=["hit_rel", "log_revenue_q"], **kw),
        "early_half": lab.reaction(c[e], "car", "pz_rel", controls=["hit_rel"], **kw),
        "late_half": lab.reaction(c[~e], "car", "pz_rel", controls=["hit_rel"], **kw),
        "abs_size": lab.reaction(c, "car", "pz_rel", controls=["hit_rel"], absolute=True, **kw),
        "abs_size_size_control": lab.reaction(c, "car", "pz_rel", controls=["hit_rel", "log_revenue_q"], absolute=True, **kw),
        "pz_of_hits": lab.reaction(c, "car", "pzh_rel", controls=["hit_rel", "pzm_rel"], **kw),
        "pz_of_misses": lab.reaction(c, "car", "pzm_rel", controls=["hit_rel", "pzh_rel"], **kw),
    }
    return {"primary": primary, "secondary": sec}
