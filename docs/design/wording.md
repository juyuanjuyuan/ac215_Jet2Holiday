# Wording for the screens

The text the frontend uses where results are shown, written from AGENTS.md section 5 ("Product and wording"). M4-06.9 turns this into
a checklist that someone who did not write the text reviews and that the frontend tests grep for; the sections below are added by the
plans that produce the numbers.

## Everywhere
- "Not investment advice. A miss is not an accusation of bad faith." (footer of every page)
- Never a single company-level score: no "trust score", "credibility score" or "overall score". A rate is always a metric family x
  horizon, with its sample size (n) and its interval, next to the peer base rate.

## Selection: the ladder screen and track records (M4-03.7)
Numbers from `docs/experiments/ms4-selection.md` (`labels_20261124_r1`, development claims, revenue).

- **Next to any fulfilment rate:** "Of the claims we could check. Claims that are specific enough to check come true more often than
  vaguer ones, so this rate likely overstates how often claims in general come true."
- **Share that cannot be checked** (per company and overall): "About a third of revenue guidance (36.7%) cannot be checked by our
  method, mostly non-GAAP figures. We do not guess their outcome."
- **Ladder screen, the tiers:** "Vague claims (tier 1): 73% came true. Claims with a direction (tier 2): 75%. Claims with a number
  (tier 3): 89%." Each with n and the interval.
- **Ladder screen, the corrected table:** one row per method, each with its assumption in plain words:
  - "Checked claims only: 87%."
  - "Adjusted for which claims we could check (assumes the checkable claims we could not resolve are like the ones we did): 87%."
  - "Range that holds without any assumption, counting the claims we cannot check: 55% to 92%."
  - "If unchecked claims come true no more often than checked ones: 55% to 87%."
- Do not write "corrected rate" for the IPW number without its assumption, and do not show the range's midpoint as an estimate.
