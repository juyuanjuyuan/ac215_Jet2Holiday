# Showcase demo paths (M5-06.6)

For the booth on Mon 2026-12-14 and for the video (M5-07, paranxia919 records the visitor path). Drafted 2026-12-10 by emilyyyliuu
from the deployed app. The probabilities and counts change with every weekly data run, so the script names *where to click and what
the screen shows*, not fixed numbers; read the numbers off the screen.

- **App:** https://8-233-109-244.sslip.io (GKE, `docs/deployment.md`). Mirror: the Cloud Run API with the frontend image
  (`docker run -e API_UPSTREAM=https://claimledger-api-y4o5dixf6a-uc.a.run.app -p 3000:3000 claimledger-frontend:dev`).
- **Works on a phone** (375 px checked, `docs/evidence/ms5/showcase_phone/`): visitors can follow on their own phones from the QR code.
- On every screen: *Not investment advice. A miss is not an accusation of bad faith.* Never say "predicts the stock market" or call a
  rate a company's score.

## The two-minute visitor path

| # | Click | Say (one or two sentences) |
|---|---|---|
| 1 | Open the app: the home page; type AAPL in its search (or click **Companies**, AAPL opens) | "Companies say what they expect in their SEC filings. We pulled every forward-looking claim of 350 companies and checked it against what they reported later." |
| 2 | Point at the track-record cards (e.g. Gross margin, Revenue, Capex) | "There is no single score: each card is one kind of claim, with how many we could check and an interval, next to other companies. The same company can be reliable on revenue and not on capex." |
| 3 | Scroll to the claims, click a **red** one | "Here is a miss." The number line: the gold band is what they guided, the red diamond what they reported. "The sentence and the SEC filing are one click away." |
| 4 | **Live claim**, search a ticker, pick an open claim | "This one is not decided yet. The model gives the chance the guidance is met, from filings public so far, with the base rate beside it for reference." Open *Why this probability*: the cited sentences. |
| 5 | **Ladder** (or **Calibration**) | Ladder: "Vague claims come true less often than specific ones, so a checked-claims rate flatters everyone; we show the honest range." Calibration: "We show where the model is wrong too: here is the year its intervals held only half the time." |

Timing: about 20 seconds a step; 2:00 to 2:30 in all (the acceptance of M5-06 is under 2:30).

**Three questions for a visitor who arrives alone** (for the card, M5-06.7):
1. Pick a company you know: where did it miss its own guidance?
2. Find an open claim: what is the chance it comes true, and why?
3. How much of what companies say can be checked at all? (the Ladder)

## The ten-minute technical path

| # | Topic | Show | Source to open |
|---|---|---|---|
| 1 | Data pipeline | SEC EDGAR (fair access) -> raw (write-once) -> processed run -> LLM extraction (few-shot, a verifier call) -> resolver against first-reported XBRL, the company's release, later filings, web | `docs/architecture.md`, `docs/pipeline.md` |
| 2 | Point in time | `t0` is the EDGAR acceptance time; a claim's features use only what was public then; the split by issue date with the purge | `src/resolve/split.py`, AGENTS.md section 5 |
| 3 | Versions | the app's footer and `/v1/version`: code commit, data version line, model version | the footer of any screen |
| 4 | Models | the value model (quantile, conformal 80% interval), the weekly dynamic probability, the family models; the held-out test read once per frozen candidate | `docs/experiments/ms4-heldout.md` |
| 5 | Selection bias | the Ladder: tier gradient, naive vs IPW vs bounds, "the honest rate is a range" | `docs/experiments/ms4-selection.md` |
| 6 | Explanations | *Why this probability*: retrieval of point-in-time text, an LLM writes, code checks every number and citation; it explains the number and never changes it | `docs/experiments/ms4-explanations.md` |
| 7 | CI | every PR: ruff, ESLint, pytest per stage with coverage gates, Vitest, image builds, the stack and a Playwright browser test | `.github/workflows/ci.yml`, `docs/testing.md` |
| 8 | CD to GKE | deploy on merge to `main`; roll back | `docs/deployment.md` sections 7-8 |
| 9 | Scaling | the API from 1 to 4 replicas under load (2026-12-08: 24.3 -> 76.1 requests/s) | `docs/deployment.md` section 9, `docs/evidence/ms5/scaling/README.md` |
| 10 | Promotion gate | retraining ships a new model only if it passes the gate on the development protocol; a degraded candidate is rejected | `docs/plans/milestone5/03-ml-workflow-retrain-and-gates.md` |

## Still to do for the booth (M5-06)
QR code from the final URL (.4), roles and the FAQ card (.7), the booth kit (.8), the fallbacks tested offline (.9), the monitoring
pages (.10), two rehearsals on 12-12 and 12-13 (.11). The video lead takes the visitor path above.
