"""Do the most uncertain claims (p near one half, within family and year) see the largest release moves, beyond size and volatility?"""
import pandas as pd

NAME = "react_uncertainty_size"
FAMILY = "release_reaction"
KIND = "event"
SEEN = ("V5/V6 of the trading test: the signal is a function of the claim's probability p alone and the outcome holds the release "
        "(its size, |car|); controls for size and past volatility are added")
PARENT = "react_priced_in"
DESCRIPTION = """
Description of the release (KIND event, not a strategy). The owner's hypothesis implies that the size of the release move follows
the claim's uncertainty: if the probability is in the price, the expected size of the surprise is the Bernoulli spread
2 p (1 - p), so claims with p near one half should see larger moves than near-certain (or near-hopeless) ones. Why it might fail:
the size of a release move is mostly the stock's own volatility and size, which may also go with p; so both are controls in the
primary, argued before the run (react_release_level showed that |car| on the probability loses its slope once size is controlled).

Unit: one claim (all claims of one release share car; a release is weighted by its number of claims).
u = p * (1 - p); uz = u as a z-score against the earlier claims (strictly earlier t0_date) of the same family and issue year
(fold = the calendar year of t0_date), at least 30 of them (lab.pit_standardize(c, "u", by=["family", "fold"], kind="z",
min_history=30)). Standardising within family and year matters: capex p is near 0.3, the others near 0.75, and the level of p moves
with the yearly refit.
vol = a volatility proxy known at t0: the mean absolute market-adjusted return (lab.cars, model="market") over twelve
non-overlapping windows of 20 sessions ending at the session before entry_day (sessions -240 to -1 before entry_day), at least six
windows with a return, else NaN (a missing control is 0 plus an indicator in the measure).
Primary: lab.reaction(c, "car", "uz", realized="day2", t0="t0_date", controls=["log_revenue_q", "vol"], absolute=True): the slope of
|car| (the release's three-day three-factor abnormal return, its size) on uz, per standard deviation, clustered by company.
Expected sign POSITIVE, written before the first run.
Secondaries, in this order: (1) |car_mkt|; (2) within the month of the outcomes (fe="M"); (3, 4) the two halves by lab.early(c);
(5) only log_revenue_q as control; (6) no control; (7) the designated file's size question with these controls: |car| on
pz = the within-family-and-year z of p, controls hit (a copy of y), log_revenue_q and vol, dated t0="y_known" (expected negative
if a near-certain claim moves the price less beyond size and volatility); (8) the size of the realised surprise: |car| on
sabs = |hit - p|, controls log_revenue_q and vol, t0="y_known" (expected positive: the larger the surprise in probability, the
larger the move).
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["u"] = c.p * (1.0 - c.p)
    c["uz"] = lab.pit_standardize(c, "u", by=["family", "fold"], kind="z", min_history=30)
    c["pz"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["hit"] = c.y.astype(float)
    c["sabs"] = (c.hit - c.p).abs()
    absr = []
    for k in range(12):
        c["wa"] = lab.shift(c.entry_day, -20 * (k + 1))
        c["wb"] = lab.shift(c.entry_day, -20 * k - 1)
        absr.append(lab.cars(c, "wa", "wb", model="market").abs())
    m = pd.concat(absr, axis=1)
    c["vol"] = m.mean(axis=1).where(m.notna().sum(axis=1) >= 6)
    e = lab.early(c)
    kw = {"realized": "day2", "absolute": True}
    t = "t0_date"
    ctl = ["log_revenue_q", "vol"]
    primary = lab.reaction(c, "car", "uz", controls=ctl, t0=t, **kw)
    sec = {
        "car_mkt": lab.reaction(c, "car_mkt", "uz", controls=ctl, t0=t, **kw),
        "within_month": lab.reaction(c, "car", "uz", controls=ctl, fe="M", t0=t, **kw),
        "early_half": lab.reaction(c[e], "car", "uz", controls=ctl, t0=t, **kw),
        "late_half": lab.reaction(c[~e], "car", "uz", controls=ctl, t0=t, **kw),
        "size_only": lab.reaction(c, "car", "uz", controls=["log_revenue_q"], t0=t, **kw),
        "no_control": lab.reaction(c, "car", "uz", t0=t, **kw),
        "pz_given_hit_size_vol": lab.reaction(c, "car", "pz", controls=["hit"] + ctl, t0="y_known", **kw),
        "surprise_size": lab.reaction(c, "car", "sabs", controls=ctl, t0="y_known", **kw),
    }
    return {"primary": primary, "secondary": sec}
