"""After the release: its own return times the share of its outcomes the model found unlikely, against the next 20 sessions."""
NAME = "postrel_car_x_unexpected"
FAMILY = "after_the_release_return"
KIND = "slope"
SEEN = ""
PARENT = "postrel_car_x_surprise"
DESCRIPTION = """
Hypothesis (the owner's, written before the first run): the market under-reacts at a release that brings an outcome the model
found unlikely (a hit of a claim in the bottom third of p, a miss of a claim in the top third), and the price drifts on in the
direction of the release's own return; an expected outcome is priced in full at the release. Expected sign of the primary:
POSITIVE. Unlike postrel_car_x_surprise (the mean |y - p|, dominated by the many ordinary misses of mid-p claims), this looks
only at the extremes of p, where the gap between what was priced and what happened should be largest.

Unit: one release (one row per company and day0; why: all claims of a release share its return). Rows: every release in the lab.
Each release is dated on t_rel, the latest y_known of its claims, and only when the verdict of every one of its claims is public
(otherwise no signal). Per claim: the fold-aware rank of p, the share of the earlier claims of the same family and issue year
(fold = the year of t0_date, a T0 fact) whose p is at or below it (lab.pit_standardize, kind rank, by family and fold, at least
30 earlier claims; empty otherwise). A claim is an unexpected outcome (u = 1) when it was fulfilled with a rank at or below 1/3,
or missed with a rank above 2/3; u = 0 for every other claim with a rank; empty without a rank. u_share = the mean of u over the
release's claims with a rank (the share, not "any", so that a release with many claims is not flagged for its number of claims).
rel = the release's car (day0 to day2, Test 1's, public at day2 <= t_rel). Signal cu = rel * u_share; controls rel and u_share.
Outcome: post = the ff3b abnormal return of the sessions 1 to 20 after t_rel (betas of sessions -250 to -30, no intercept),
realised on its last session b; the window leaves the release out.
Primary: lab.slope of post on cu (standardised), controls rel and u_share, t0 = t_rel, clustered by company.
Secondaries: the halves (lab.early on t_rel); fe="M"; the market-adjusted return of the same window; with a control for the
stock's market-adjusted return of sessions -250 to -30 before t_rel; with the size control log_revenue_q (mean over the release's
claims); and a long-short alpha: among the releases with u_share above 0, long those with rel above 0 and short those with rel
below 0, entered at the close of t_rel and held 20 sessions (many sessions are dropped as thin; the alpha is that of the sessions
counted). SEEN is empty: the signal holds a return and the verdicts, and the outcome leaves the release out.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["rk"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    hit_low = (c.y == 1) & (c.rk <= 1 / 3)
    miss_high = (c.y == 0) & (c.rk > 2 / 3)
    c["u"] = (hit_low | miss_high).astype(float).where(c.rk.notna() & c.y.notna())
    g = c.groupby(["cik", "day0"])
    r = g.agg(rel=("car", "first"), u_share=("u", "mean"), n_y=("y", "count"), n_rows=("claim_id", "size"),
              t_last=("y_known", "max"), log_revenue_q=("log_revenue_q", "mean")).reset_index()
    r["t_rel"] = r.t_last.where(r.n_y == r.n_rows)
    r["rid"] = r.cik.astype(str) + "_" + r.day0.astype(str)
    r = r.drop(columns=["day0", "t_last", "n_y", "n_rows"])
    r["a"], r["b"] = lab.shift(r.t_rel, 1), lab.shift(r.t_rel, 20)
    r["pa"], r["pb"] = lab.shift(r.t_rel, -250), lab.shift(r.t_rel, -30)
    r["py"] = lab.cars(r, "pa", "pb", model="market")
    r["cu"] = r.rel * r.u_share
    r["post"] = lab.cars(r, "a", "b", model="ff3b", name="post")
    r["post_mkt"] = lab.cars(r, "a", "b", model="market", name="post_mkt")

    kw = {"realized": "b", "t0": "t_rel", "id": "rid"}
    ctl = ["rel", "u_share"]
    early = lab.early(r, t0="t_rel")
    primary = lab.slope(r, "post", "cu", controls=ctl, **kw)
    sec = {}
    sec["early_half"] = lab.slope(r[early], "post", "cu", controls=ctl, **kw)
    sec["late_half"] = lab.slope(r[~early], "post", "cu", controls=ctl, **kw)
    sec["within_month"] = lab.slope(r, "post", "cu", controls=ctl, fe="M", **kw)
    sec["market_adjusted"] = lab.slope(r, "post_mkt", "cu", controls=ctl, **kw)
    sec["past_year_control"] = lab.slope(r, "post", "cu", controls=ctl + ["py"], **kw)
    sec["size_control"] = lab.slope(r, "post", "cu", controls=ctl + ["log_revenue_q"], **kw)

    some = (r.u_share > 0) & r.t_rel.notna()
    r["leg"] = None
    r.loc[some & (r.rel > 0), "leg"] = "long"
    r.loc[some & (r.rel < 0), "leg"] = "short"
    sec["long_short_20"] = lab.long_short(r, "leg", entry="t_rel", last="b", id="rid", t0="t_rel")
    return {"primary": primary, "secondary": sec}
