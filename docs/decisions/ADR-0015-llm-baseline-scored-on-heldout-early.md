# ADR-0015: The gpt-oss-120b outcome baseline is scored on the held-out test now, before the predictor exists

- Status: accepted (condition 2 revised 2026-10-19: gpt-oss-20b withdrawn)
- Date: 2026-10-19
- Raised by: ewu18, in `docs/worklog/ewu18/1019.md` (entry "LLM outcome baseline on the held-out test now ...")
- Decided by: the team, 2026-10-19 (group chat); AGENTS.md section 6.6 asks for exactly this team decision. Billing in the team project with a $10 cap: juyuanjuyuan, 2026-10-19

## Context
- AGENTS.md section 5: the held-out test (claims issued from 2025-01-01) is used once per frozen candidate, for the final evaluation;
  section 6.6: touching it for anything else needs a team decision. The protocol (section 5) and M4-02.8 planned to score the LLM
  outcome baseline once in M4-02, together with the frozen predictor and the numeric baselines.
- The LLM baseline needs no training: its model (gpt-oss-120b, ADR-0013), prompt, inputs, output schema and decoding are fixed in the
  protocol and in `src/predict/config/llm.yaml`. The team wants its held-out score now (for MS2/MS3 reporting and to settle the
  serving cost), run on Vertex AI in the team project `ac215-508218`.

## Options
1. Keep the plan: score the LLM baseline only in M4-02.
2. Generate the held-out predictions now and keep them sealed (hash recorded), score them in M4-02.
3. Run and score now.

## Decision
Option 3, under these conditions:
1. **Frozen before any held-out row is read:** code commit, `config/llm.yaml`, the prompt hash and the serving stack (Vertex AI model
   id, region) are recorded in the run's plan file. A change after the run is a new variant: rerun, report both, never replace.
2. **One model:** gpt-oss-120b is the LLM outcome baseline. gpt-oss-20b, predeclared in ADR-0013, is withdrawn and not run on the
   held-out test (revised 2026-10-19 by ewu18, M2-09 owner, after the gpt-oss-120b held-out scores were known; reason: one LLM
   reference is enough, and a 20b run on a local GPU takes hours). It was never scored on the held-out test, so no result is left
   out; its development smoke test stays in `docs/evidence/ms2/llm_smoke/`. Every report that shows the LLM baseline says so.
3. **Labels only in the scorer:** prompts are built from information public at each claim's t0; realized values and verdicts of the
   asked claims are read only by `score`.
4. **The predictor may not use it:** held-out claims, their labels and these LLM results are not used for predictor features, model
   selection or hyperparameters (M3-04, M4-01 select on development folds only). The predictor's own held-out evaluation in M4-02
   stays single-use.
5. **Disclosure** with every reported number: the ADR-0013 disclosure (documented cutoff only, no knowledge probe), plus that the
   score was computed on the held-out test on the run date, before the predictor existed.
6. **If the held-out set changes** by M4-02 (new resolver or extraction run), the same frozen setup is rerun on the new claims and
   both results are reported; M4-02 compares the predictor with the LLM on the common claim set.

## Consequences
- The team sees held-out results months before M4-02; any later choice that could be influenced by them is a risk that condition 4
  limits but cannot remove, and the final report says so.
- M2-09 gets a held-out task (M2-09.8); M4-02.8 reuses this score; protocol section 5 "Scoring" and STATUS change. D5: gpt-oss-120b is
  served by Vertex AI (model `openai/gpt-oss-120b-maas`) in the team project `ac215-508218`, billed to the team's billing account with a D5 cap of $10 for this run (agreed by juyuanjuyuan, the project's billing owner, on 2026-10-19). Model API calls fall under D5, not under ADR-0002's "no cloud spend" for MS2 compute (roadmap D10 row: "API calls are separately capped under D5").

## Rollback plan
None for the knowledge gained. If the team reverses this before the run, nothing has been read. After the run, the result stays
reported (with this ADR) whatever later decisions say.
