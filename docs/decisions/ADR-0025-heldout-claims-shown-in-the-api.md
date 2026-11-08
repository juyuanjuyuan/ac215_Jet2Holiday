# ADR-0025: The public API shows the held-out claims and their verdicts; predictions for them stay withheld

- Status: accepted by the M3-05 owner; team confirmation requested in the PR that adds it (AGENTS.md 6.6)
- Date: 2026-11-08
- Raised by: juyuanjuyuan (M3-05 owner), in `docs/worklog/juyuanjuyuan/1108.md` (entry "M3-05: serve the held-out claims in the
  public API too")
- Decided by: juyuanjuyuan, in chat with the agent session, 2026-11-08. The agent first gave the case for waiting until the final
  evaluation; the owner chose to serve the claims now and to have the PR tell every teammate's agent not to use them.
- Related: AGENTS.md sections 5 and 6.6; ADR-0015 (the LLM baseline scored early on the held-out test); ADR-0021 decisions 5 and 6
  (predict `withheld`; served data); ADR-0023 decision 5 (the label store does not publish held-out verdict counts)

## Context
- The held-out test set holds the claims issued from 2025-01-01 whose outcome is known. In `labels_20261106_r1` that is 29,287 rows.
  Only the final evaluation scores the predictor on it (M4-02, M5-05). AGENTS.md 6.6 makes any other use an ask-first item, and
  `src/resolve/split.py` returns those rows only to a logged read with `final_evaluation=True` and a purpose.
- M3-05.2 (PR #109) first served the label store without the held-out rows (ADR-0021 decision 6). The product then shows a company's
  record only up to 2024, plus the open claims issued since. When an open claim's outcome is reported, the next label store moves it
  from `live` to `heldout`, and it disappears from the API.
- The owner wants the full record in the product now, and asks the team to keep the held-out claims out of model work by rule rather
  than by hiding them.

## Options
1. Keep the held-out claims out of the API until the final evaluation is recorded, then add them (the agent's recommendation; ADR-0021
   decision 6 as first written). The record stays incomplete until then, and resolved open claims disappear.
2. Show the held-out claims without their verdicts until the final evaluation. The ledger stays incomplete, and the claim is shown
   while its outcome is not.
3. **Show the held-out claims with their verdicts now. Predictions for them stay withheld. Every agent is told not to use them for
   model work (this ADR).** The record is complete. Keeping the test set clean then rests on the rule and on the team's discipline,
   because the verdicts are public.

## Decision
Option 3, from 2026-11-08.
- `src/api/bundle.py --include-heldout` adds the held-out split. It reads it with `read_split(..., "heldout", final_evaluation=True,
  purpose=HELDOUT_PURPOSE)`, so each build is logged to `ingest_outputs/heldout_access.jsonl` with the purpose "M3-05 API serving, not
  an evaluation".
- `deploy/cloudrun/deploy.sh bundle` passes the flag while `INCLUDE_HELDOUT=1`, the default.
- The API shows held-out claims with their verdicts and actuals in lists, details and the ledger counts.
- `POST /v1/predict` answers `withheld` for a held-out claim that has a verdict (ADR-0021 decision 5). The claim's baseline block says
  no estimate is shown before the final evaluation.
- The notice and the ledger note say these claims are the held-out test set and must not be used to build or tune a model.
- AGENTS.md section 5 gets one rule: never use held-out verdicts from the API, the frontend or a bundle for model work. Model work
  means features, model or hyperparameter selection, prompts, few-shot examples or error analysis that feeds back into a model. The
  held-out set is read only through `read_split(..., final_evaluation=True)` by the final evaluation.

## Consequences
- **The exposure cannot be undone.** Once the verdicts are on a public URL, anyone may have seen or stored them. Rolling back removes
  them from the API from then on, not from what was already read.
- The final evaluation (M4-02, M5-05) must state that the held-out verdicts were public from 2026-11-08 and that the team kept to the
  AGENTS.md rule. A reviewer may weigh the held-out numbers accordingly.
- ADR-0015's held-out score of gpt-oss-120b was made on 2026-10-19, before this, with fixed weights. A pretrained model released later
  could have seen these verdicts if the API were crawled. ADR-0013's eligibility rule (claims resolved after the model's pretraining
  cutoff) already covers that.
- ADR-0023 decision 5 keeps held-out verdict counts out of the label store's manifest and `counts.md`. That stays true, but the API
  now lets anyone count them. The conflict is recorded here; ADR-0023 is not edited, and its owner (ewu18) is tagged in the PR.
- The ledger's rates now include claims issued in 2025 and later.
- When an open claim is resolved, the next label store keeps it in the API, as a held-out claim.

## Rollback plan
Run `INCLUDE_HELDOUT=0 deploy/cloudrun/deploy.sh bundle`, then `make deploy-cloudrun` (a new revision without the held-out claims).
Or route traffic back to the last revision built without them (`deploy.sh rollback claimledger-api-00004-kqh`). Then mark this ADR
superseded. As said above, a rollback does not undo what was already exposed.
