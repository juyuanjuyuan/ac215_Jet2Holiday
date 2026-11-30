"""Company-day mean of the fold-aware z of p against the betas-only abnormal return of sessions 21 to 40 after the entry close."""
NAME = "drift_event_z_s21_40"
FAMILY = "drift_clean"
KIND = "slope"
SEEN = "V6b of the trading test (Test 1 within family): the signal is built from probability columns only and the window of sessions 21 to 40 after the entry close ends later than the 20 sessions the guide allows, so it can hold the resolving release of a claim with a short horizon; written in doubt"
PARENT = "drift_event_z_s1_20"
DESCRIPTION = """
Expected sign, written before the first run: POSITIVE (if credible guidance is absorbed slowly, the drift goes on in the second
month). Written after drift_event_z_s1_20 was run and showed no drift over sessions 1 to 20 (+0.15 pp per standard deviation,
t 0.7): the question here is whether anything builds later, not a second try at the same window.

Unit: the company-day of issue (one row of lab.events() per company and t0 date; entry day = the latest entry day among the
day's claims). Signal, as in the parent: for each claim, p as a z-score against the earlier claims (strictly earlier t0 date)
of the same family and the same issue year, at least 30 of them; the company-day's signal is the mean of that z over its claims
that have one. Nothing is fitted; probability columns only; no count or presence of rows enters the signal.

Outcome: the abnormal return of sessions 21 to 40 after the entry close, three-factor betas without the intercept (model ff3b),
realised on session 40. The signal is complete at t0 and the window starts 21 sessions later. Most claims are released after
session 40 (quarterly guidance issued with earnings resolves about 63 sessions later), but a claim issued late in its period
can be released inside the window, which is why SEEN is written.

Primary: the slope of that return on the signal (per standard deviation of the signal), errors clustered by company, no control.
Secondaries (the same calls whatever the data): the primary on the earlier and on the later half (lab.early); with the control
log_revenue_q; within the calendar month of the outcome (fe="M"); with the market-adjusted return of the same window; with a
control for the stock's market-adjusted return of sessions -250 to -30 before the entry day; with the variant signal (the mean
over the day's claims of the z of p against the claims of the same family of the last 90 days, at least 30); the primary on the
company-days that cannot hold a release in the window, selected on what is known at t0 (every claim of the day has a nominal
period end, and the earliest of them lies after session 40; the resolving release follows the period end); and the gross alpha
of long the company-days whose signal is above the 2/3 quantile of the signals of all earlier company-days, short those at or
below the 1/3 quantile (at least 100 earlier company-days), entered at the close of session 20 and held through session 40
(sessions between earnings seasons are thin and many are left out).
"""

# Why it should work: what decides whether guidance is met arrives during the period (monthly data, conferences, peers'
# reports, pre-announcements), most of it weeks after the filing. Investors who did not tell credible from non-credible guidance
# on the day learn it from that flow, so a drift that needs outside information to start would show in the second month rather
# than in the first. A reversal here instead would speak against slow absorption.


def company_days(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["z90"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=30, lookback_days=90)
    c["no_period_end"] = c.period_end.isna().astype(float)
    grouped = c.groupby(["cik", "t0_date"])
    per_day = grouped[["z", "z90"]].mean()
    per_day["first_period_end"] = grouped["period_end"].min()
    per_day["claims_without_period_end"] = grouped["no_period_end"].sum()
    return lab.events().join(per_day, on=["cik", "t0_date"])


def run(lab):
    e = company_days(lab)
    e["s20"], e["a"], e["b"] = lab.shift(e.entry_day, 20), lab.shift(e.entry_day, 21), lab.shift(e.entry_day, 40)
    e["pa"], e["pb"] = lab.shift(e.entry_day, -250), lab.shift(e.entry_day, -30)
    e["drift21_40"] = lab.cars(e, "a", "b", model="ff3b", name="drift21_40")
    e["drift21_40_mkt"] = lab.cars(e, "a", "b", model="market", name="drift21_40_mkt")
    e["past_year"] = lab.cars(e, "pa", "pb", model="market")
    e["leg"] = lab.pit_legs(e, "z", min_history=100)
    early = lab.early(e)
    no_release = (e.claims_without_period_end == 0) & (e.first_period_end > e.b)
    primary = lab.slope(e, "drift21_40", "z", realized="b")
    secondary = {
        "early_half": lab.slope(e[early], "drift21_40", "z", realized="b"),
        "late_half": lab.slope(e[~early], "drift21_40", "z", realized="b"),
        "size_control": lab.slope(e, "drift21_40", "z", realized="b", controls=["log_revenue_q"]),
        "within_month": lab.slope(e, "drift21_40", "z", realized="b", fe="M"),
        "market_adjusted": lab.slope(e, "drift21_40_mkt", "z", realized="b"),
        "past_year_control": lab.slope(e, "drift21_40", "z", realized="b", controls=["past_year"]),
        "z_last_90_days": lab.slope(e, "drift21_40", "z90", realized="b"),
        "period_ends_after_window": lab.slope(e[no_release], "drift21_40", "z", realized="b"),
        "long_short_21_40": lab.long_short(e, "leg", entry="s20", last="b"),
    }
    return {"primary": primary, "secondary": secondary}
