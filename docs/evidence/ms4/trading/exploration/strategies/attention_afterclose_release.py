"""Investor attention: does the return at the first release follow the probability more when the guidance was filed in a low-attention moment?"""
import pandas as pd

NAME = "attention_afterclose_release"
FAMILY = "attention"
KIND = "slope"
SEEN = ""
PARENT = "attention_afterclose_drift"
DESCRIPTION = """
Unit: one company-day of issue (`lab.events()`).
Signal: zbar x after. zbar is the mean, over the claims of the company-day, of each claim's p as a z-score against the earlier
claims of its own family and issue year (strictly earlier t0, at least 30 of them; company-days with no such claim are left
out). after = 1 when the first filing of the company-day was accepted by EDGAR at 16:00 Eastern or later (the hour of the
earliest `t0_at` among its claims is 16 or more), else 0. The flag is the one of `attention_afterclose_drift`, fixed before
any run; of the three flags of this family it is the primary here because it splits the rows most evenly (57% after the close)
and is not a count of rows.
Outcome: `car_first`, the three-day three-factor abnormal return at the earliest release among the company-day's claims,
realised on `first_day2`.
SEEN is empty by the letter of the rule: the signal is not built from probability columns only, it uses the hour of the
filing's acceptance, a feature of the claim, and the seen results (V5, V6) say nothing about a difference of slopes between
hours of filing. A reviewer may judge otherwise: the main effect of z on the release return is a seen result (V6b).
Primary: the slope of `car_first` on zbar x after with both main effects (zbar, after) as controls, clustered by company: the
difference between the slope on after-close days and the slope on the other days, per standard deviation of the product.
Expected sign, written before the first run: POSITIVE. Why: if what p knows about the guidance is taken in less completely
when fewer investors look (after trading hours: deHaan, Shevlin and Thornock 2015), more of it is still unpriced when the
release shows whether the guidance was met. Against it: months pass between the filing and the release.
Secondary: the same slope on the earlier and on the later half (`lab.early`), with the size control, within the month of the
release (`fe="M"`); at claim level (the claim's own fold-aware z times the flag of its company-day, controls z and the flag)
on `car` and on the market-adjusted `car_mkt` of the claim's own release; the plain slope on zbar on after-close days alone and
on the other days alone; an alpha: on after-close days only, long the company-days whose zbar is above the 2/3 quantile of the
earlier company-days' zbar, short those at or below the 1/3 quantile (at least 100 earlier), held from the entry close to day
+2 of the first release; and the same interaction with the two other flags of the family: friday (`t0_date` is a Friday) and
crowded (the number of other companies of the lab with a company-day of the same entry day is above the median of that count
over the company-days entered in the 365 days before; the row is then dated on its entry day). RULE 8 for that last
secondary: it is a count of rows, a company-day is a row only if one of its claims was later resolved, and it measures
crowding inside this universe only.
The first filing of a day is the first among the claims that are rows, and a claim is a row only if it was later resolved.
"""


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["first_at"] = c.groupby(["cik", "t0_date"]).t0_at.transform("min")
    c["flag"] = (c.first_at.dt.hour >= 16).astype(float)
    c["xc"] = c.z * c.flag
    g = c.groupby(["cik", "t0_date"]).agg(zbar=("z", "mean"), first_at=("t0_at", "min")).reset_index()
    ev = lab.events().merge(g, on=["cik", "t0_date"], how="left")
    ev["flag"] = (ev.first_at.dt.hour >= 16).astype(float)
    ev["x"] = ev.zbar * ev.flag
    ev["friday"] = (ev.t0_date.dt.dayofweek == 4).astype(float)
    ev["x_friday"] = ev.zbar * ev.friday
    ev["crowd"] = ev.groupby("entry_day").cik.transform("nunique") - 1          # other companies with the same entry day
    ev["crank"] = lab.pit_standardize(ev, "crowd", kind="rank", min_history=100, lookback_days=365, t0="entry_day")
    ev["crowded"] = (ev.crank > 0.5).astype(float).where(ev.crank.notna())
    ev["x_crowded"] = ev.zbar * ev.crowded
    legs = lab.pit_legs(ev, "zbar", min_history=100)
    ev["leg"] = pd.Series([s if f == 1 else None for s, f in zip(legs, ev.flag)], index=ev.index, dtype=object)
    main = ["zbar", "flag"]
    early = lab.early(ev)
    return {
        "primary": lab.slope(ev, "car_first", "x", realized="first_day2", controls=main),
        "secondary": {
            "early_half": lab.slope(ev[early], "car_first", "x", realized="first_day2", controls=main),
            "late_half": lab.slope(ev[~early], "car_first", "x", realized="first_day2", controls=main),
            "size_control": lab.slope(ev, "car_first", "x", realized="first_day2", controls=main + ["log_revenue_q"]),
            "within_month": lab.slope(ev, "car_first", "x", realized="first_day2", controls=main, fe="M"),
            "claim_level_car": lab.slope(c, "car", "xc", realized="day2", controls=["z", "flag"]),
            "claim_level_car_mkt": lab.slope(c, "car_mkt", "xc", realized="day2", controls=["z", "flag"]),
            "z_on_flagged_days": lab.slope(ev[ev.flag == 1], "car_first", "zbar", realized="first_day2"),
            "z_on_other_days": lab.slope(ev[ev.flag == 0], "car_first", "zbar", realized="first_day2"),
            "long_short_flagged_to_release": lab.long_short(ev, "leg", entry="entry_day", last="first_day2"),
            "friday_flag": lab.slope(ev, "car_first", "x_friday", realized="first_day2", controls=["zbar", "friday"]),
            "crowded_flag": lab.slope(ev, "car_first", "x_crowded", realized="first_day2", controls=["zbar", "crowded"],
                                      t0="entry_day"),
        },
    }
