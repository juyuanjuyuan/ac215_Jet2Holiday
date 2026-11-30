"""After the release: its own three-day return alone (no probability), against the 20 sessions after the verdicts."""
NAME = "postrel_release_drift"
FAMILY = "after_the_release_return"
KIND = "slope"
SEEN = ""
PARENT = "postrel_car_x_surprise"
DESCRIPTION = """
The baseline of postrel_car_x_surprise and postrel_car_x_unexpected: the post-release drift on the release's own return, with no
probability at all, on the same rows, dates and window. Hypothesis written before the first run: post-announcement drift, the
price keeps moving after the release in the direction of its three-day reaction (investors under-react to the news of an
earnings release; the literature finds the drift on the announcement return). Expected sign of the primary: POSITIVE.

Unit: one release (one row per company and day0; all claims of a release share its return, so one row per release counts each
return once). Rows: every release in the lab. Each release is dated on t_rel, the latest y_known of its claims, and only when the
verdict of every one of its claims is public (otherwise no row date and no outcome): the same rows and dates as the two
interaction files, so that their interactions read against this line. The signal needs no verdict; dating it on the verdicts
(equal to day2 for most releases) only delays it. Signal rel = the release's car (Test 1's three-factor abnormal return of day0
to day2, public at day2 <= t_rel).
Outcome: post = the ff3b abnormal return of the sessions 1 to 20 after t_rel (betas of sessions -250 to -30, no intercept),
realised on its last session b; the window leaves the release out.
Primary: lab.slope of post on rel (standardised), no control, t0 = t_rel, clustered by company.
Secondaries: the halves (lab.early on t_rel); fe="M"; the market-adjusted return of the same window; with a control for the
stock's market-adjusted return of sessions -250 to -30 before t_rel; with the size control log_revenue_q (the mean over the
release's claims); and a long-short alpha: long the releases whose rel is above the 2/3 quantile of the rel of earlier releases
(by t_rel, at least 100), short those at or below the 1/3 quantile, entered at the close of t_rel and held 20 sessions (many
sessions are dropped as thin; the alpha is that of the sessions counted). SEEN is empty: the signal is a return and the outcome
leaves the release out.
"""


def run(lab):
    c = lab.claims
    g = c.groupby(["cik", "day0"])
    r = g.agg(rel=("car", "first"), n_y=("y", "count"), n_rows=("claim_id", "size"),
              t_last=("y_known", "max"), log_revenue_q=("log_revenue_q", "mean")).reset_index()
    r["t_rel"] = r.t_last.where(r.n_y == r.n_rows)
    r["rid"] = r.cik.astype(str) + "_" + r.day0.astype(str)
    r = r.drop(columns=["day0", "t_last", "n_y", "n_rows"])
    r["a"], r["b"] = lab.shift(r.t_rel, 1), lab.shift(r.t_rel, 20)
    r["pa"], r["pb"] = lab.shift(r.t_rel, -250), lab.shift(r.t_rel, -30)
    r["py"] = lab.cars(r, "pa", "pb", model="market")
    r["post"] = lab.cars(r, "a", "b", model="ff3b", name="post")
    r["post_mkt"] = lab.cars(r, "a", "b", model="market", name="post_mkt")

    kw = {"realized": "b", "t0": "t_rel", "id": "rid"}
    early = lab.early(r, t0="t_rel")
    primary = lab.slope(r, "post", "rel", **kw)
    sec = {}
    sec["early_half"] = lab.slope(r[early], "post", "rel", **kw)
    sec["late_half"] = lab.slope(r[~early], "post", "rel", **kw)
    sec["within_month"] = lab.slope(r, "post", "rel", fe="M", **kw)
    sec["market_adjusted"] = lab.slope(r, "post_mkt", "rel", **kw)
    sec["past_year_control"] = lab.slope(r, "post", "rel", controls=["py"], **kw)
    sec["size_control"] = lab.slope(r, "post", "rel", controls=["log_revenue_q"], **kw)

    r["leg"] = lab.pit_legs(r, "rel", min_history=100, t0="t_rel")
    sec["long_short_20"] = lab.long_short(r, "leg", entry="t_rel", last="b", id="rid", t0="t_rel")
    return {"primary": primary, "secondary": sec}
