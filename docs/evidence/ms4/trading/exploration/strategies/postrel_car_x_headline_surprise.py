"""After the release: its own return times the model's surprise at its headline verdicts (revenue, non-GAAP), next 20 sessions."""
NAME = "postrel_car_x_headline_surprise"
FAMILY = "after_the_release_return"
KIND = "slope"
SEEN = ""
PARENT = "postrel_car_x_surprise"
DESCRIPTION = """
Written AFTER postrel_car_x_surprise gave t +0.97 (a fork of it, counted as such): the same interaction with the model's surprise
taken over the headline claims only. Why, argued before this run: the market's expectations at a release are about revenue and
earnings (non-GAAP); a non-numeric claim (more than half of the released claims) is rarely what the price waits for, so averaging
its surprise in dilutes s with noise; round 2 also found the drift after the verdict to differ between headline and other
families. Hypothesis, as in the parent: when a headline outcome was unlikely by the model (a hit of a low-p claim, a miss of a
high-p claim) the first reaction under-shoots and the price drifts on in its direction. Expected sign of the primary: POSITIVE.

Unit: one release (one row per company and day0; all claims of a release share its return). Rows: every release in the lab, with
the parent's dates: t_rel = the latest y_known of the release's claims, set only when the verdict of every one of its claims is
public. s_h = the mean over the release's revenue and non-GAAP claims of |y - p| (y the verdict, p the claim's probability of
M4-15's kept model); empty for a release without such a claim (no signal: rows_without_x). rel = the release's car (day0 to day2,
Test 1's, public at day2 <= t_rel). Signal ch = rel * s_h; controls rel and s_h.
Outcome: post = the ff3b abnormal return of the sessions 1 to 20 after t_rel (betas of sessions -250 to -30, no intercept),
realised on its last session b; the window leaves the release out.
Primary: lab.slope of post on ch (standardised), controls rel and s_h, t0 = t_rel, clustered by company.
Secondaries: the halves (lab.early on t_rel); fe="M"; the market-adjusted return of the same window; with a control for the
stock's market-adjusted return of sessions -250 to -30 before t_rel; with the size control log_revenue_q (the mean over the
release's claims); and a long-short alpha: long the releases whose ch is above the 2/3 quantile of the ch of earlier releases (by
t_rel, at least 100), short those at or below the 1/3 quantile, entered at the close of t_rel and held 20 sessions (many sessions
are dropped as thin; the alpha is that of the sessions counted). SEEN is empty: the signal holds a return and the verdicts, and the
outcome leaves the release out.
"""

HEADLINE = ("revenue", "nongaap")


def run(lab):
    c = lab.claims
    c["s_h"] = (c.y - c.p).abs().where(c.family.isin(HEADLINE))
    g = c.groupby(["cik", "day0"])
    r = g.agg(rel=("car", "first"), s_h=("s_h", "mean"), n_y=("y", "count"), n_rows=("claim_id", "size"),
              t_last=("y_known", "max"), log_revenue_q=("log_revenue_q", "mean")).reset_index()
    r["t_rel"] = r.t_last.where(r.n_y == r.n_rows)
    r["rid"] = r.cik.astype(str) + "_" + r.day0.astype(str)
    r = r.drop(columns=["day0", "t_last", "n_y", "n_rows"])
    r["a"], r["b"] = lab.shift(r.t_rel, 1), lab.shift(r.t_rel, 20)
    r["pa"], r["pb"] = lab.shift(r.t_rel, -250), lab.shift(r.t_rel, -30)
    r["py"] = lab.cars(r, "pa", "pb", model="market")
    r["ch"] = r.rel * r.s_h
    r["post"] = lab.cars(r, "a", "b", model="ff3b", name="post")
    r["post_mkt"] = lab.cars(r, "a", "b", model="market", name="post_mkt")

    kw = {"realized": "b", "t0": "t_rel", "id": "rid"}
    ctl = ["rel", "s_h"]
    early = lab.early(r, t0="t_rel")
    primary = lab.slope(r, "post", "ch", controls=ctl, **kw)
    sec = {}
    sec["early_half"] = lab.slope(r[early], "post", "ch", controls=ctl, **kw)
    sec["late_half"] = lab.slope(r[~early], "post", "ch", controls=ctl, **kw)
    sec["within_month"] = lab.slope(r, "post", "ch", controls=ctl, fe="M", **kw)
    sec["market_adjusted"] = lab.slope(r, "post_mkt", "ch", controls=ctl, **kw)
    sec["past_year_control"] = lab.slope(r, "post", "ch", controls=ctl + ["py"], **kw)
    sec["size_control"] = lab.slope(r, "post", "ch", controls=ctl + ["log_revenue_q"], **kw)

    r["leg"] = lab.pit_legs(r, "ch", min_history=100, t0="t_rel")
    sec["long_short_20"] = lab.long_short(r, "leg", entry="t_rel", last="b", id="rid", t0="t_rel")
    return {"primary": primary, "secondary": sec}
