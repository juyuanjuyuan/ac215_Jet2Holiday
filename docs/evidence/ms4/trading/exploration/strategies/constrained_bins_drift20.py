"""Claim-level bin predictor: the earlier 20-session returns of the claim's family and quintile of fold-aware p, against the family's mean."""
import numpy as np

NAME = "constrained_bins_drift20"
FAMILY = "constrained_models"
KIND = "slope"
SEEN = ""
PARENT = ""
DESCRIPTION = """
Unit: one claim. Bin: the claim's family and the quintile of its fold-aware rank of p (the share of the earlier claims of the
same family and issue year, at least 30 of them, whose p is at or below the claim's; quintile = floor(5 x rank), the top value
in the fifth). A claim without a rank has no bin and no signal.
Fit: walk-forward by calendar quarter of t0 (lab.walk_forward, freq="Q", min_train=200, at least 200 training claims with a
return and a bin). For each quarter, on the claims whose 20-session window ended strictly before the quarter's first day: the
mean 20-session return of each bin, minus the mean 20-session return of all binned training claims of the bin's family, times
n / (n + 700), where n is the number of distinct company-days in the bin. The 700 is fixed by argument, not by a result: the
standard deviation of a 20-session return is about 13 pp and a real difference between bins is at most about 0.5 pp, and
(13 / 0.5) squared is 676; the claims of one company-day share one return, so company-days are counted, not claims. A bin never
seen in training predicts 0. The prediction of a claim is the value of its bin: there is no functional form in p and no sign is
imposed; the fit can only say in which part of the range of p, within a family, earlier returns were higher than the family's.
The prediction is standardised over time: a z-score against the predictions of all claims of the 365 days before the row's t0
(at least 50), limited to -5 to 5; a history that does not vary gives no signal.
Outcome: the abnormal return of sessions 1 to 20 after the close of the claim's entry day, betas-only three-factor model
(ff3b). The resolving release falls inside this window for about 2% of the claims.
Primary: the slope of that return on the standardised prediction, errors clustered by company. EXPECTED SIGN, written before the
first run: POSITIVE (where earlier returns were higher they stay higher).
What the predictor assumes: that the relation between p and the later return, whatever its shape, is stable over time within a
family. What would say the assumption is wrong: a zero slope (the earlier bin means are noise) or a negative one (the pattern
turns, as the signs of round 1's free fits did).
Secondary: the primary on the earlier and the later half (lab.early), with the size control, within the month of the outcome
(fe="M"), on the market-adjusted return, with a control for the stock's market-adjusted return of sessions -250 to -30 before
the entry day; the slope on the bin's mean return as it stands (no family mean taken out, no shrinkage: the family's and the
period's level of earlier returns is then part of the signal), standardised the same way; at company-day level, the slope of
the 20-session return after the company-day's entry (the latest among its claims) on the mean standardised prediction of the
day's claims, and a long-short alpha on it: long the company-days above the 2/3 quantile of the company-day signals of the 365
days before, short those at or below the 1/3 quantile (at least 100 earlier), held from the entry close for 20 sessions
(sessions on which a leg holds fewer than 10 positions are left out, which is most sessions between earnings seasons).
The rows are claims that were later resolved (rule 8); the bin sizes weight the fit but no count is a signal.
"""

# Why it could work (who is slow to see what): if the market is slow to judge how believable guidance is, the effect need not
# be monotone: very safe guidance may be sandbagged and already priced, very unlikely guidance already disbelieved, and the
# slow part may sit in between or at one end only. A sign-constrained fit would miss a hump; the bin means would find it, if
# it is stable from one period to the next. That stability is the whole assumption, and it is what round 1 did not find.

LOOKBACK = 365
SHRINK = 700


def make_fit_predict(kind):
    def fit_predict(train, test):
        out = np.full(len(test), np.nan)
        tr = train.dropna(subset=["drift", "q"])
        if len(tr) < 200:
            return out
        cell = tr.groupby(["family", "q"]).agg(m=("drift", "mean"), n=("ev", "nunique"))
        fam = tr.groupby("family").drift.mean()
        if kind == "raw":
            table, unseen = dict(zip(cell.index, cell.m.values)), np.nan
        else:
            base = fam.reindex(cell.index.get_level_values("family")).values
            table, unseen = dict(zip(cell.index, ((cell.m - base) * cell.n / (cell.n + SHRINK)).values)), 0.0
        has_bin = test.q.notna().values
        vals = [table.get((f, q), unseen) for f, q in zip(test.family.values[has_bin], test.q.values[has_bin])]
        out[has_bin] = vals
        return out
    return fit_predict


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["rank"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="rank", min_history=30)
    c["q"] = np.minimum(np.floor(c["rank"] * 5), 4)
    c["ev"] = c.groupby(["cik", "t0_date"]).ngroup()
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")
    c["drift_mkt"] = lab.cars(c, "a", "b", model="market", name="drift_mkt")
    c["pa"], c["pb"] = lab.shift(c.entry_day, -250), lab.shift(c.entry_day, -30)
    c["past_year"] = lab.cars(c, "pa", "pb", model="market")

    c["pred"] = lab.walk_forward(c, make_fit_predict("dev"), realized="b", freq="Q", min_train=200)
    c["pred_raw"] = lab.walk_forward(c, make_fit_predict("raw"), realized="b", freq="Q", min_train=200)
    c["sig"] = lab.pit_standardize(c, "pred", kind="z", lookback_days=LOOKBACK).replace([np.inf, -np.inf], np.nan).clip(-5, 5)
    c["sig_raw"] = lab.pit_standardize(c, "pred_raw", kind="z", lookback_days=LOOKBACK).replace([np.inf, -np.inf], np.nan).clip(-5, 5)

    e = lab.events().join(c.groupby(["cik", "t0_date"]).sig.mean().rename("sig"), on=["cik", "t0_date"])
    e["a"], e["b"] = lab.shift(e.entry_day, 1), lab.shift(e.entry_day, 20)
    e["drift_day"] = lab.cars(e, "a", "b", model="ff3b", name="drift_day")
    e["leg"] = lab.pit_legs(e, "sig", min_history=100, lookback_days=LOOKBACK)

    early = lab.early(c)
    return {
        "primary": lab.slope(c, "drift", "sig", realized="b"),
        "secondary": {
            "early_half": lab.slope(c[early], "drift", "sig", realized="b"),
            "late_half": lab.slope(c[~early], "drift", "sig", realized="b"),
            "size_control": lab.slope(c, "drift", "sig", realized="b", controls=["log_revenue_q"]),
            "within_month": lab.slope(c, "drift", "sig", realized="b", fe="M"),
            "market_adjusted": lab.slope(c, "drift_mkt", "sig", realized="b"),
            "past_year_control": lab.slope(c, "drift", "sig", realized="b", controls=["past_year"]),
            "bin_mean_as_it_stands": lab.slope(c, "drift", "sig_raw", realized="b"),
            "bin_mean_as_it_stands_within_month": lab.slope(c, "drift", "sig_raw", realized="b", fe="M"),
            "company_day": lab.slope(e, "drift_day", "sig", realized="b"),
            "company_day_long_short_20": lab.long_short(e, "leg", entry="entry_day", last="b"),
        },
    }
