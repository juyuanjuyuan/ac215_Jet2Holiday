# MS4 presentation outline (M4-09.6)

Draft started 2026-12-01 by emilyyyliuu with the live demo (slides 4-7) and the selection-bias finding (slide 13), the parts built in
M4-06 and M4-03. The other sections list what M4-09.6 asks for and the files to take the numbers from; their owners fill them in and
assign the speakers (the team decides the order and the times). Every number in a filled slide is from the file named under it.

Footer on every slide: *Not investment advice. A miss is not an accusation of bad faith.*

## Running order (M4-09.6: design 3, demo 4, testing 2, evaluation 3, selection 1, MS5 2)

| # | Slide | Speaker | Source |
|---|---|---|---|
| 0 | Title | team | |
| 1-3 | What was built and why (the design document in three slides) | team (M4-08 ewu18) | `docs/design/application-design.md` |
| 4 | Demo 1: a company's track record | emilyyyliuu | screen 1, `/companies/:cik` |
| 5 | Demo 2: a claim that missed | emilyyyliuu | screen 2, `/claims/:id` |
| 6 | Demo 3: ask the model about an open claim | emilyyyliuu | screen 3, `/live` |
| 7 | Demo 4: is the model honest about its uncertainty? | emilyyyliuu | screens 4 and 5, `/calibration`, `/ladder` |
| 8-9 | Testing and CI | team (M4-07 juyuanjuyuan) | `docs/testing.md`, `.github/workflows/ci.yml` |
| 10-12 | Evaluation results with caveats | team (M4-01 / M4-02) | `docs/experiments/`, `docs/evidence/ms4/heldout*` |
| 13 | Selection bias: what the checked claims cannot tell us | emilyyyliuu | `docs/experiments/ms4-selection.md` |
| 14-15 | What is next for MS5 | team | `docs/plans/milestone5/` |

## Slides

### 4. Demo 1: a company's track record (emilyyyliuu)
- **Message:** a company is never one score: its record is per metric and horizon, next to other companies', with n and an interval.
- **Click path:** open the app (`make run`, `http://localhost:3000`, or the frontend with `API_UPSTREAM` set to the Cloud Run API) ->
  AAPL opens -> point at the company card (claims, scored; no total of outcomes) -> the Revenue x quarter card: the company's rate,
  the peer base rate, both with n and a 95% interval, the dot-and-whisker chart -> the folded groups with no scored claims -> the claims
  by year, coloured by verdict.
- **Say:** "the 8 groups without a scored claim are folded, not hidden"; "fewer than 5 scored says little, and the card says so".
- **Fallback:** `docs/evidence/ms4/m4-06_ledger_deployed.png`.

### 5. Demo 2: a claim that missed (emilyyyliuu)
- **Message:** every verdict can be checked by the user in one click.
- **Click path:** click a red chip -> the verdict banner (not fulfilled, why) -> the number line: the guided range as a band, the
  first-reported figure as a red diamond, the model's interval as a grey bar -> the sentence and the filing link on sec.gov -> the
  reported figure and the model estimate in separate boxes ("never merged").
- **Example (sample data):** AAPL FY2019Q1 revenue, guided $89-93 billion, reported $84.31 billion (`m4-06_claim_detail.png`).

### 6. Demo 3: ask the model about an open claim (emilyyyliuu)
- **Message:** the course's end-to-end interaction: the user picks or types a claim and the model answers with its uncertainty.
- **Click path:** Live claim -> search "ANF" -> pick the FY2027 revenue claim (guided about 6%) -> the answer: 92%, the weekly
  filings-only model (B2p), the base rate 80% (n = 6,810) beside it for reference -> the model's 80% value interval against the
  guidance -> "Why this probability": the explanation, the company's 82 of 97 next to other companies' 4,094 of 5,626, the cited
  sentence with its filing. Then "Type a claim": a company, FY2026Q4, a range in $ billion -> the base rate, labelled as such.
- **Say:** "a typed claim has no filing, so the trained models cannot run on it; the screen says it is the base rate".
- **Source:** `m4-06_live_claim_deployed.png` (deployed API, 2026-12-01), `m4-06_explanation.png`.

### 7. Demo 4: is the model honest about its uncertainty? (emilyyyliuu)
- **Message:** the app shows where the model is wrong as prominently as where it is right.
- **Calibration** (`m4-06_calibration.png`): revenue, development folds 2019-2024. The served model's error is 4.46 points against 4.72
  for the guidance midpoint (B3) and 4.76 for the prior surprise (B4); its 80% interval held 79.6% of the time overall, but 49.2% in
  2020, flagged on screen. At t0 the weekly models' Brier is 0.142 (combined, B2) and 0.143 (filings-only, B2p) against the base
  rate's 0.170: differences -0.027 (95% interval -0.035 to -0.020) and -0.026 (-0.034 to -0.019).
- **Ladder** (`m4-06_ladder.png`): the bridge to slide 13.

### 13. Selection bias: what the checked claims cannot tell us (emilyyyliuu)
- **Message:** "87% of revenue guidance came true" describes the claims we could check. About a third cannot be checked, and nothing
  in the data says how often those come true.
- **Figure:** the ladder: tier 1 (vague) 73%, tier 2 (a direction) 75%, tier 3 (a number) 89%; trend z = 10.9.
- **Numbers** (development revenue claims of `labels_20261124_r1`, N = 11,564 of 221 companies):
  - naive 87.2% (86.5-88.0%);
  - reweighting by what we observe barely moves it: ladder 87.0%, IPW 87.0-87.1%, because 87.5% of the claims are tier 3;
  - 36.7% cannot be verified by the current rules (mostly non-GAAP guidance no source has tried);
  - **without any assumption, the rate of all revenue guidance is anywhere in 54.5%-92.0%.**
- **Say:** "the selection is real, but it is not something reweighting can fix; the honest number is a range".
- **Source:** `docs/experiments/ms4-selection.md`, `docs/evidence/ms4/m4-03_selection/summary.md`, ADR-0050 (proposed).

### Sections for the team to fill
- **0 Title; 1-3 design; 8-9 testing and CI; 10-12 evaluation; 14-15 MS5:** see the running order's source column. M4-09.6 asks for
  "evaluation results with caveats": the held-out numbers only from the M4-02 run, with what they are compared against.
