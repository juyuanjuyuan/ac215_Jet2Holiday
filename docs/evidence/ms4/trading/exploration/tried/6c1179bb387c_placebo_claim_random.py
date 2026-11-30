"""Placebo: a random number per claim. It checks the machinery, not an idea."""
import numpy as np

NAME = "placebo_claim_random"
FAMILY = "placebo"
KIND = "slope"
SEEN = ""
DESCRIPTION = """
Unit: one claim. Signal: a standard normal draw per claim from a generator seeded with 20261130, and the
company's CIK, drawn in the order of the company's claims sorted by t0 date and then claim id, so that a claim has the same draw
whatever later rows the lab holds. Primary: the slope of the three-day
abnormal return at the claim's resolving release (`car`, realised on `day2`) on the draw, errors clustered by company. A placebo:
its slope is zero by construction, and it is confirmed outside the corrected family to show what the machinery gives for noise.
"""


def run(lab):
    c = lab.claims
    c["noise"] = np.nan
    for cik, g in c.sort_values(["t0_date", "claim_id"]).groupby("cik"):
        rng = np.random.default_rng([20261130, int(cik)])
        c.loc[g.index, "noise"] = rng.standard_normal(len(g))
    return {"primary": lab.slope(c, "car", "noise", realized="day2")}
