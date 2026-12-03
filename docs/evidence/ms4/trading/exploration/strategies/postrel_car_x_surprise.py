"""After the release: its own return times the model's surprise at its verdicts, against the 20 sessions after the verdicts."""
NAME = "postrel_car_x_surprise"
FAMILY = "after_the_release_return"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Hypothesis (the owner's, written before the first run): when the outcome of a release was unlikely by the model (a hit of a
low-p claim, a miss of a high-p claim), the market's first reaction under-shoots and the price drifts on in the direction of
that reaction; when the outcome was expected, the reaction is complete. Expected sign of the primary: POSITIVE (the drift after
the release goes more with the release return the larger the model's surprise).
Why someone should be slow: a surprising verdict is news the market had priced away from; investors anchored on the old guidance
revise slowly, so the first three days carry only part of the revision, more so the bigger the gap between the guidance's
credibility and what happened.

Unit: one release (one row per company and day0 of the resolving release; all claims of a release share its return, so a claim
level row would weight a release by its number of claims and repeat one return many times). Rows: every release in the lab (the
groupby of the claims on cik and day0). Each release is dated on t_rel, the latest y_known of its claims, and only when the
verdict of every one of its claims is public (otherwise t_rel is empty and the release has no signal): the signal uses all its
verdicts, and they are all public at t_rel. rel = the release's three-day abnormal return car (Test 1's, day0 to day2, public at
day2 <= t_rel). s = the mean over the release's claims of |y - p| (y the verdict, p the claim's probability of M4-15's kept model):
the model's mean surprise at the release. Signal cs = rel * s. Controls of the primary: rel and s (both main effects), so the
slope is that of the interaction.
Outcome: post = the abnormal return of the sessions 1 to 20 after t_rel (lab.cars, model ff3b: three-factor betas of sessions
-250 to -30, no intercept), realised on its last session b. The window leaves the release out (it starts after day2); another
release of the same company falls inside it only rarely (releases are about 60 sessions apart).
Primary: lab.slope of post on cs (standardised), controls rel and s, t0 = t_rel, clustered by company.
Secondaries, all the same specification unless said: the halves (lab.early on t_rel); within the month of the outcomes (fe="M");
the market-adjusted return of the same window (post_mkt); with a control for the stock's market-adjusted return of sessions -250
to -30 before t_rel (py); with the size control log_revenue_q (the mean over the release's claims); the same interaction at claim
level (one row per claim, t0 = its y_known, window sessions 1 to 20 after its y_known, ff3b, controls car copy and |y - p|);
and a long-short alpha: long the releases whose cs is above the 2/3 quantile of the cs of earlier releases (by t_rel, at least
100), short those at or below the 1/3 quantile, entered at the close of t_rel and held 20 sessions (to b). Positions are
bunched in earnings seasons: many sessions are dropped as thin (a leg below 10 positions); the alpha is that of the sessions
counted.
SEEN is empty: the signal holds a return (the release's) and the verdicts, and the outcome leaves the release out.
"""


def release_frame(lab):
    c = lab.claims
    c["s_abs"] = (c.y - c.p).abs()
    g = c.groupby(["cik", "day0"])
    r = g.agg(rel=("car", "first"), s=("s_abs", "mean"), n_y=("y", "count"), n_rows=("claim_id", "size"),
              t_last=("y_known", "max"), log_revenue_q=("log_revenue_q", "mean")).reset_index()
    r["t_rel"] = r.t_last.where(r.n_y == r.n_rows)
    r["rid"] = r.cik.astype(str) + "_" + r.day0.astype(str)
    r = r.drop(columns=["day0", "t_last", "n_y", "n_rows"])
    r["a"], r["b"] = lab.shift(r.t_rel, 1), lab.shift(r.t_rel, 20)
    r["pa"], r["pb"] = lab.shift(r.t_rel, -250), lab.shift(r.t_rel, -30)
    r["py"] = lab.cars(r, "pa", "pb", model="market")
    return r


def run(lab):
    r = release_frame(lab)
    r["cs"] = r.rel * r.s
    r["post"] = lab.cars(r, "a", "b", model="ff3b", name="post")
    r["post_mkt"] = lab.cars(r, "a", "b", model="market", name="post_mkt")
    kw = {"realized": "b", "t0": "t_rel", "id": "rid"}
    ctl = ["rel", "s"]
    early = lab.early(r, t0="t_rel")
    primary = lab.slope(r, "post", "cs", controls=ctl, **kw)
    sec = {}
    sec["early_half"] = lab.slope(r[early], "post", "cs", controls=ctl, **kw)
    sec["late_half"] = lab.slope(r[~early], "post", "cs", controls=ctl, **kw)
    sec["within_month"] = lab.slope(r, "post", "cs", controls=ctl, fe="M", **kw)
    sec["market_adjusted"] = lab.slope(r, "post_mkt", "cs", controls=ctl, **kw)
    sec["past_year_control"] = lab.slope(r, "post", "cs", controls=ctl + ["py"], **kw)
    sec["size_control"] = lab.slope(r, "post", "cs", controls=ctl + ["log_revenue_q"], **kw)

    c = lab.claims
    c["rel"] = c.car
    c["s"] = (c.y - c.p).abs()
    c["cs"] = c.rel * c.s
    c["a"], c["b"] = lab.shift(c.y_known, 1), lab.shift(c.y_known, 20)
    c["postc"] = lab.cars(c, "a", "b", model="ff3b", name="postc")
    sec["claim_level"] = lab.slope(c, "postc", "cs", realized="b", t0="y_known", controls=ctl)

    r["leg"] = lab.pit_legs(r, "cs", min_history=100, t0="t_rel")
    sec["long_short_20"] = lab.long_short(r, "leg", entry="t_rel", last="b", id="rid", t0="t_rel")
    return {"primary": primary, "secondary": sec}
