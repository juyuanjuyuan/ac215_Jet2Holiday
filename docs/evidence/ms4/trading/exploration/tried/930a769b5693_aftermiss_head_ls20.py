"""After the verdict, headline families: long an unlikely claim that came true, short a near-certain one that missed, 20 sessions."""
import numpy as np

NAME = "aftermiss_head_ls20"
FAMILY = "after_the_verdict_extremes"
KIND = "alpha"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim of the headline families (revenue, nongaap), dated on its verdict day `y_known` (t0="y_known"), one position per
claim. Extremes from T0 facts: `rk` is the rank of the claim's p (share of the history at or below it) against the strictly
earlier claims of its own family and issue year (`fold` = the year of t0_date; lab.pit_standardize kind="rank",
by=["family", "fold"], min_history=30; computed on all claims, then the headline families selected). Near-certain: rk > 2/3;
unlikely: rk <= 1/3. Legs, from the verdict y public on y_known: long = unlikely and fulfilled (y = 1), short = near-certain and
missed (y = 0), None otherwise. Each position is entered at the close of y_known and held through the 20th session after it
(b = lab.shift(y_known, 20)).
Primary: the gross alpha of lab.long_short(c, "leg", entry="y_known", last="b", t0="y_known") on its default factors and minimum
of 10 positions per leg. The short leg is thin (about 250 near-certain headline misses expected from p over four years of
issue, bunched in earnings seasons): many sessions will be dropped as thin, most of them outside earnings seasons, and the
alpha is that of the sessions counted.
Why one position per claim: a release that misses two near-certain headline targets (the quarter's revenue and its non-GAAP
EPS, or the quarter and the year) is a larger failure of the company's own confident guidance than one, and the per-claim weight
carries that; it also keeps more positions in the thin short leg. The per company and verdict day version is a secondary.
Expected sign (written before the first run): POSITIVE (drift). Why: when a near-certain revenue or EPS target misses, investors
and analysts anchored on the company's confident guidance treat the miss as transitory and revise slowly, so the price keeps
falling for weeks; a target the model found unlikely that is reached is under-weighted the same way (the owner's hypothesis;
round 2 saw the headline families lean to drift, market-adjusted +0.60 pp per sd of the surprise, per-claim alpha +27.8%).
Secondaries: the same alpha on the two halves (lab.early on y_known); the long leg alone (unlikely hits; a one-legged alpha is
conditional on the row set, rule 8); one position per company and verdict day (rows grouped by cik and y_known, the mean of
the signed indicator below: long if above 0, short if below 0); slopes of the 20-session return after y_known (sessions 1 to 20,
lab.shift(y_known, 1) to lab.shift(y_known, 20)) on the signed extreme indicator `ext` (+1 unlikely hit, -1 near-certain miss,
0 every other headline claim with a rank and a verdict, NaN without a rank or a verdict), realised on b, clustered by company:
with model "ff3b" (betas without intercept, chosen because it removes the size and value exposures that a portfolio of misses
carries, as the alpha's factor regression does), the same within the month (fe="M"), with model "market", with the control
log_revenue_q, and with a control for the stock's market-adjusted return of sessions -250 to -30 before y_known. The window
starts after the release (y_known is on or after day2), so the release is outside it; it holds the next release of the company
for very few claims (the next quarterly release is about 60 sessions later). The row set is conditional on later resolution.
"""

HEADLINE = ["revenue", "nongaap"]


def prepare(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["rk"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    c = c[c.family.isin(HEADLINE)].copy()
    hit, miss = c.y == 1, c.y == 0
    near, unl = c.rk > 2 / 3, c.rk <= 1 / 3
    c["ext"] = np.where(c.rk.notna() & c.y.notna(), 0.0, np.nan)
    c.loc[unl & hit, "ext"] = 1.0
    c.loc[near & miss, "ext"] = -1.0
    c["leg"] = None
    c.loc[unl & hit, "leg"] = "long"
    c.loc[near & miss, "leg"] = "short"
    c["a"], c["b"] = lab.shift(c.y_known, 1), lab.shift(c.y_known, 20)
    c["d20"] = lab.cars(c, "a", "b", model="ff3b", name="d20")
    c["d20m"] = lab.cars(c, "a", "b", model="market", name="d20m")
    c["pa"], c["pb"] = lab.shift(c.y_known, -250), lab.shift(c.y_known, -30)
    c["pyr"] = lab.cars(c, "pa", "pb", model="market")
    return c


def company_days(c):
    ev = c.groupby(["cik", "y_known"], dropna=False).agg(s=("ext", "mean"), b=("b", "first")).reset_index()
    ev["leg"] = np.where(ev.s > 0, "long", np.where(ev.s < 0, "short", None))
    ev["eid"] = ev.cik.astype(str) + "_" + ev.y_known.astype(str).fillna("open")
    return ev


def run(lab):
    c = prepare(lab)
    hold = {"entry": "y_known", "last": "b", "t0": "y_known"}
    on = {"realized": "b", "t0": "y_known"}
    e = lab.early(c, t0="y_known")
    c["leg_long"] = np.where(c.leg == "long", "long", None)
    ev = company_days(c)
    return {
        "primary": lab.long_short(c, "leg", **hold),
        "secondary": {
            "alpha_early": lab.long_short(c[e], "leg", **hold),
            "alpha_late": lab.long_short(c[~e], "leg", **hold),
            "alpha_long_leg_only": lab.long_short(c, "leg_long", **hold),
            "alpha_company_day": lab.long_short(ev, "leg", id="eid", **hold),
            "slope_ff3b": lab.slope(c, "d20", "ext", **on),
            "slope_ff3b_month": lab.slope(c, "d20", "ext", fe="M", **on),
            "slope_market": lab.slope(c, "d20m", "ext", **on),
            "slope_size": lab.slope(c, "d20", "ext", controls=["log_revenue_q"], **on),
            "slope_past_year": lab.slope(c, "d20", "ext", controls=["pyr"], **on),
        },
    }
