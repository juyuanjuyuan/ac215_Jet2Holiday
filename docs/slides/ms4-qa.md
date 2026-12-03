# MS4 Q&A bank (M4-09.7)

Five questions per area, each with the short answer and the file to open. Started 2026-12-01 by emilyyyliuu with the two areas she
built (the frontend, M4-06; the selection correction, M4-03); the other areas of M4-09.7 are for their owners to fill. Every member
should be able to answer every area (teach-back).

## What the selection correction assumes (M4-03)
1. **Why not just report 87%?** It is the rate of the claims we could check, and those are not a random sample: specific claims are
   checked more often and come true more often (tier 1 73%, tier 3 89%). *Open:* `docs/experiments/ms4-selection.md`.
2. **What does IPW assume, and why does it barely change the rate?** Missing at random given tier, basis, form, section, issue year and
   quarters ahead, which cannot be tested. It is run only on claims the rules could check (7,321), and only 99 of those lack an
   outcome, so it cannot move far (87.0-87.1%). *Open:* `src/selection/ipw.py`, `docs/evidence/ms4/m4-03_selection/diagnostics.json`.
3. **Why is IPW not applied to the claims you cannot verify?** Their chance of a verdict is zero by construction (non-GAAP not tried,
   no direction, ...), so there is nothing to reweight; inventing a weight would invent an answer. Only the bounds speak to them.
   *Open:* ADR-0050, `src/selection/data.py` (`UNVERIFIABLE`).
4. **What do the bounds assume?** The worst-case bounds (54.5-92.0%) assume nothing: unverifiable claims all false or all true. The
   monotone bounds (54.5-87.2%) assume unverified claims come true no more often than verified ones. *Open:* `src/selection/bounds.py`.
5. **How do you know the code is right?** Tests on synthetic data with a known truth: IPW recovers it under missing at random and
   misses visibly when missingness depends on the outcome; the bounds contain it under both. 21 tests, coverage 97%, in CI with a 50%
   gate. *Open:* `tests/selection/test_methods.py`.

## The frontend (M4-06)
1. **Where do the numbers on the screens come from?** Only from the API (contract 1.4.0); the frontend computes no statistic. A table
   the API marks `unavailable` shows its reason and no number. *Open:* `src/frontend/src/api/client.ts`, `docs/api/openapi.yaml`.
2. **How does the page avoid a single company score?** The company card shows only claims and scored; outcomes are per metric family x
   horizon, each with n and a 95% interval, next to the peer base rate; a test fails if outcome totals appear on the card. *Open:*
   `src/frontend/src/pages/LedgerPage.tsx`, `src/frontend/src/App.test.tsx`.
3. **On Live claim, is the probability a model or a base rate?** The weekly filings-only model when the API marks it shown, with the
   base rate beside it; for a typed claim the base rate, labelled as such (no filing, so no model features; ADR-0048). *Open:*
   `src/frontend/src/pages/LivePage.tsx`.
4. **What happens when the API is down?** Each view shows "The API is not reachable." with the request id when there is one and a
   "Try again" button; the rest of the page keeps working. *Open:* `docs/evidence/ms4/m4-06_error_api_down.png`,
   `src/frontend/src/components/States.tsx`.
5. **How is the frontend tested?** 43 Vitest component tests with a fake API (`npm test`), ESLint with no warnings, the image built
   and the stack run in CI, and Playwright driving the primary flow in a browser (`tests/system/test_browser.py`). *Open:*
   `src/frontend/README.md`, `docs/testing.md`.

## Other areas (owners to fill)
API contract; why precomputed statistics; how tests are layered; what CI does and does not check; how the held-out set was protected;
what is not tested.
