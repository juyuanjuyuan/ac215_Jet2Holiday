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

`architecture.pdf` is the source, as supplied by ewu18 on 2026-10-28. `architecture.png` is rendered from it with
`pdftoppm -png -r 160 -singlefile architecture.pdf architecture`; re-render it after changing the PDF. The PNG is embedded in the root `README.md`.
