# Design: wireframes (M2-07.1)

Low-fidelity wireframes of the five screens in the detailed proposal ("Application Mock Design", `docs/requirements/proposal-detailed-2026-09-24.md`) and of its demo flow. The MS1 proposal said "(Wireframes to be attached)" and no figure was ever added to the repo, so these were redrawn on 2026-10-15 (emilyyyliuu, `docs/worklog/emilyyyliuu/1015.md`).

**Source:** the SVG files below are the source; there is no Figma file. Edit them in any text editor or vector tool and keep the file names. Every number in them is a placeholder (`[n]`, `[p]`, `$[actual]`), not a result.

| File | Screen | Question it answers | Built in |
|---|---|---|---|
| `wireframes/00-demo-flow.svg` | the flow: ledger -> red claim -> open claim -> calibration -> ladder | how the demo moves | - |
| `wireframes/01-company-ledger.svg` | Company ledger | Does this management team do what it says? | MS2 (sample data) |
| `wireframes/02-claim-detail.svg` | Claim detail | Why was this claim scored this way? | MS2 (sample data) |
| `wireframes/03-live-claim.svg` | Live claim | Will this open claim hold? | MS3 (M3-04, M3-05) |
| `wireframes/04-calibration.svg` | Calibration | Can the probabilities be trusted? | MS3-MS4 |
| `wireframes/05-resolvability-ladder.svg` | Resolvability ladder | What can and can't be checked here? | MS4 |

Rules every screen follows (AGENTS.md section 5, `skills/4-service-and-deploy.md` 4.2):
- no single company-level score: company x metric family x horizon, with the sample size, an uncertainty range and the peer base rate;
- the source text is one click away, and every verdict names the filing that reported the actual;
- the actual (first-reported XBRL) and the model's prediction are shown in separate panels, never merged;
- loading, empty and error states; "insufficient support" instead of a number when there are too few claims;
- footer: "Not investment advice. A miss is not an accusation of bad faith." plus the code and data versions;
- the calibration screen uses development folds only until the final evaluation.

## Architecture diagram

`architecture.html` is the source (one SVG, 1340 x 1084 CSS px; fonts Inter and DejaVu Sans Mono installed locally). It redraws
ewu18's picture of 2026-10-28 (a PDF printed from Chromium, whose HTML was never committed) with the changes of 2026-12-14: no status
dots, the predictors as A0 (quantile GBM + CQR) and B2p / metric family (TabPFN), predictions with drivers (occlusion, ADR-0049) instead of SHAP, the resolver's sources and `label_store_v5`, the
analyst consensus among the baselines, whose market and consensus inputs (CRSP, I/B/E/S) now point at the baselines and not at the
predictors (no served predictor uses them), the weekly incremental update as ① → ⑤, the audit stage, 350 companies, serving on GKE; the M5-09 box ("Recommend LLM" in 2026-10)
becomes "Investment-recommendation LLM", drawn dashed as future work; the Research page box becomes "Final report" (the trading
test's β₁ and backtest are reported there); the API and the web app are separate boxes, the web app with one box per page of
`src/frontend/src/App.tsx` (Home, Company ledger, Claim detail, Live claim, Calibration, Resolvability ladder). Render both files from this directory after
changing the HTML:

```bash
google-chrome --headless=new --no-pdf-header-footer --print-to-pdf="$PWD/architecture.pdf" "file://$PWD/architecture.html"
pdftoppm -png -r 160 -singlefile architecture.pdf architecture
```

The PNG is embedded in the root `README.md`, the blog page (`docs/blog/claim-ledger/`, as a link; the page shows a simplified overview, `docs/evidence/ms5/blog_screenshots/architecture/`) and `application-design.md`.

## Logo (M5-06.13, group flair C5.9)

Chosen on 2026-12-12 by juyuanjuyuan: mark 26 "bars and expectation lines" in the dusty-blue palette. It comes from the drafts of
2026-11-19 (30 marks in eight muted palettes; those sheets are not in git) and a shortlist of four compared at real sizes, from 16 px
to the booth card: [`logo/shortlist-20261212.png`](logo/shortlist-20261212.png) (27 said vs reported, 26, 34 expectation interval,
31 candlesticks on a ledger rule). Turned down on 2026-11-19: navy quotation marks on cream (too dull), fully saturated palettes (too
loud), a detailed illustration (looked machine-made).

**What it says.** Each bar is what a company later reported; the short line above it is the level it said to expect. Two lines sit
just above their bars, the middle one far above it: one claim fell short. The mark uses no verdict colour (the app keeps green and red
for verdicts) and no tick.

| Role | Colour |
|---|---|
| Background (dusty blue) | `#3f5b7d` |
| Bars, what was reported (cream) | `#f4f0e8` |
| Lines, what was expected (sand) | `#e6a873` |
| The name on a light background (navy) | `#13294b`; on a dark background the cream |

| File in `logo/` | Use |
|---|---|
| `claimledger-mark.svg` (source), `claimledger-mark-1024.png`, `-512.png` | booth card, QR print, video title and end cards, blog, slides |
| `claimledger-favicon.svg` (16 px grid), `claimledger-favicon-32.png` | browser tab; below 48 px draw the mark from this file, not the large one |
| `apple-touch-icon-180.png` (from `claimledger-mark-square.svg`) | phone home screen and avatars (the platform rounds the corners) |
| `claimledger-lockup-light.png`, `claimledger-lockup-dark.png` (and their SVGs) | title cards, blog header, booth card; dark for navy backgrounds |
| `render.sh` | renders every PNG from its SVG with headless Chrome: `bash docs/design/logo/render.sh` |

Rules: flat fills in these colours only; no gradients, shadows, outlines or tagline; never recolour the bars green or red; keep
clear space of a quarter of the mark's width around it. The lockup SVGs set the name as live text, so use their PNGs where the font
may differ.

Where it goes: the app header and favicon (in `src/frontend` since #315, merged 2026-12-12; the app's own colours are black and gold
since #317, and the mark keeps its palette there); the booth card and
QR print (M5-06, `docs/showcase/`); the video's title and end cards (M5-07, video lead); the blog's header image (M5-07, blog lead);
the blog's cover for the course projects site, `docs/blog/cover.jpg` (1200 x 675 JPG, rendered from `docs/blog/cover.svg`; the
mark's three bars, large, rising from the bottom edge, with the name in cream; chosen 2026-12-15).
