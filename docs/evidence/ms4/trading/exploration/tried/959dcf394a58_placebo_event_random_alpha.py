"""Placebo: random legs per company-day, held to the first release. It checks the machinery, not an idea."""
import numpy as np

NAME = "placebo_event_random_alpha"
FAMILY = "placebo"
KIND = "alpha"
SEEN = ""
DESCRIPTION = """
Unit: one company-day of issue (`lab.events()`). Signal: a uniform draw per company-day from a generator seeded with 20261130 and
the company's CIK, drawn in the order of the company's t0 dates, so that a company-day has the same draw whatever later rows the
lab holds. Long when the draw is above 2/3, short when at or below 1/3. Each position is entered at the close of the company-day's
entry day and held to the close of day +2 of the earliest release among its claims. Primary: the gross alpha of long minus short.
A placebo: its alpha is zero by construction, and it is confirmed outside the corrected family to show what the machinery gives
for noise.
"""


def run(lab):
    e = lab.events()
    e["u"] = np.nan
    for cik, g in e.sort_values("t0_date").groupby("cik"):
        rng = np.random.default_rng([20261130, int(cik)])
        e.loc[g.index, "u"] = rng.uniform(size=len(g))
    e["leg"] = np.where(e.u > 2 / 3, "long", np.where(e.u <= 1 / 3, "short", None))
    return {"primary": lab.long_short(e, "leg", last="first_day2", id="event_id")}
