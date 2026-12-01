"""Company-day: p standardised within family, issue year and size tercile, against the 20 sessions after the entry close."""
import numpy as np

NAME = "sizeneutral_event_z_drift20"
FAMILY = "size_neutral"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Why it should work, and the sign written down before the first run: POSITIVE. When a company issues guidance, investors and
analysts take weeks to judge how credible each guided item is; a company-day whose claims the model rates as more likely to be
met than the claims of comparable companies should drift up over the following month, and one rated less likely should drift
down. Large companies get a higher p in every family (the fold-aware z of p is about +0.3 to +0.7 in the top size tercile and
-0.1 to -0.4 in the bottom one), so the plain signal is partly a bet on large against small companies; here the comparison is
made inside a size group, so that what is left is the claim's own credibility.

Unit: one company-day of issue (`lab.events()`), dated on its `t0_date`, entered at the close of its `entry_day` (the latest
entry day of its claims).
Size group (a T0 fact): the rank of the company-day's `log_revenue_q` among the company-days with a strictly earlier t0 date of
the last 365 days (`pit_standardize`, kind rank, at least 50 of them); S at or below 1/3, M at or below 2/3, L above. A
company-day without `log_revenue_q` or without that history has no size group and no signal.
Signal: for each claim, p as a z-score against the earlier claims (strictly earlier t0 date) of the same family, the same issue
year (the model is refitted per issue year) and the same size group, at least 30 of them; the company-day's signal `zsn` is the
mean of that z over its claims that have one. Nothing is fitted. The signal uses probabilities and the company's size only.
Outcome: the abnormal return of sessions 1 to 20 after the entry close, three-factor betas without the intercept (`ff3b`),
realised on session 20. The resolving release of a claim falls inside these 20 sessions for about 2% of the claims.
Primary: the slope of that return on `zsn`, per standard deviation, errors clustered by company, no control.
Secondary (the same calls whatever the data): the primary on the earlier and the later half (`lab.early`); with the control
`log_revenue_q`; within the month of the outcome (fe="M"); on the market-adjusted return of the same window; with a control for
the stock's market-adjusted return of sessions -250 to -30 before the entry day; the same slope for the signal that is NOT
size-neutral (the company-day mean of the z of p within family and issue year), to show what the size groups change; the
claim-level version (one claim, its own z within family, issue year and size group, the 20 sessions after its own entry day);
and the alpha of a long-short portfolio, long the company-days whose `zsn` is above the 2/3 quantile of the `zsn` of earlier
company-days and short those at or below the 1/3 quantile (at least 100 earlier), each held for the 20 sessions after its entry
close. That alpha counts only the sessions on which each leg holds at least 10 positions: about half of the sessions, those
between earnings seasons, are left out as thin.
The row set is conditional on later resolution (rule 8); the mean over a day's claims uses no count as a signal.
"""


def prepare(lab):
    c, e = lab.claims, lab.events()
    rank = lab.pit_standardize(e, "log_revenue_q", kind="rank", min_history=50, lookback_days=365)
    e["sg"] = np.where(rank.isna(), "none", np.where(rank <= 1 / 3, "S", np.where(rank <= 2 / 3, "M", "L")))
    sg_of = dict(zip(zip(e.cik, e.t0_date), e.sg))
    c["sg"] = [sg_of.get(k, "none") for k in zip(c.cik, c.t0_date)]
    c["fold"] = c.t0_date.dt.year
    c["z_ff"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    sized = c[c.sg != "none"]
    z_sn = lab.pit_standardize(sized, "p", by=["family", "fold", "sg"], kind="z", min_history=30)
    c["z_sn"] = z_sn.reindex(c.index)
    means = c.groupby(["cik", "t0_date"])[["z_ff", "z_sn"]].mean()
    zff_of, zsn_of = dict(zip(means.index, means.z_ff)), dict(zip(means.index, means.z_sn))
    e["zff"] = [zff_of.get(k, np.nan) for k in zip(e.cik, e.t0_date)]
    e["zsn"] = [zsn_of.get(k, np.nan) for k in zip(e.cik, e.t0_date)]
    return c, e


def run(lab):
    c, e = prepare(lab)
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift"] = lab.cars(e, "a", "b", model="ff3b", name="drift")
    e["am"], e["bm"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift_mkt"] = lab.cars(e, "am", "bm", model="market", name="drift_mkt")
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["past_year"] = lab.cars(e, "pa", "pb", model="market")
    e["leg"] = lab.pit_legs(e, "zsn", min_history=100)
    c["ca"], c["cb"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift_claim"] = lab.cars(c, "ca", "cb", model="ff3b", name="drift_claim")
    early = lab.early(e)
    return {
        "primary": lab.slope(e, "drift", "zsn", realized="b"),
        "secondary": {
            "early_half": lab.slope(e[early], "drift", "zsn", realized="b"),
            "late_half": lab.slope(e[~early], "drift", "zsn", realized="b"),
            "size_control": lab.slope(e, "drift", "zsn", realized="b", controls=["log_revenue_q"]),
            "within_month": lab.slope(e, "drift", "zsn", realized="b", fe="M"),
            "market_adjusted": lab.slope(e, "drift_mkt", "zsn", realized="bm"),
            "past_year_control": lab.slope(e, "drift", "zsn", realized="b", controls=["past_year"]),
            "not_size_neutral": lab.slope(e, "drift", "zff", realized="b"),
            "claim_level": lab.slope(c, "drift_claim", "z_sn", realized="cb"),
            "long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
