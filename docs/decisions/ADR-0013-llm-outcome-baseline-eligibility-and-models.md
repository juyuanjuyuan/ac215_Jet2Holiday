# ADR-0013: LLM outcome baselines are eligible by documented pretraining cutoff; gpt-oss-120b and gpt-oss-20b are the predeclared baselines

- Status: accepted 2026-10-18 (discussed in the group chat on 2026-10-17; agreed by the team in person on 2026-10-18, including the cancelled knowledge probe, see Options 4; merged in PR #52)
- Date: 2026-10-17
- Raised by: ewu18, in `docs/worklog/ewu18/1017.md` (entry "LLM outcome baseline: eligibility rule and models")
- Decided by: the team, 2026-10-18
- Revised: 2026-10-19, [ADR-0015](ADR-0015-llm-baseline-scored-on-heldout-early.md) withdraws gpt-oss-20b before any held-out run; gpt-oss-120b is the only LLM outcome baseline.

## Context

- AGENTS.md section 5 says: "Pretrained LLMs may have seen outcomes: evaluate them only on claims resolved after their release." The purpose is to stop a model from being scored on outcomes that were in its training data.
- M2-09 (team decision of 2026-10-17) scores the LLM outcome baseline once, on the held-out test in M4-02. Held-out claims are issued from 2025-01-01, so every held-out outcome became public in 2025 or later.
- Under the release-date rule only models released before 2025 qualify. Among those still available in October 2026 the strongest are Llama 3.3 70B (released 2024-12-06, cutoff December 2023) and GPT-4o-2024-11-20 (cutoff October 2023, API shutdown planned for 2027-01-14). The team's current model `claude-sonnet-5-5` (knowledge cutoff June 2026) qualifies under neither rule.
- A model's release date is a proxy. What matters is whether the outcomes were in its training data. Models released in 2025 can have a documented pretraining cutoff in 2024.
- The team wants OpenAI's open-weight models gpt-oss-120b and gpt-oss-20b. OpenAI's model card states: "Our model has a knowledge cutoff of June 2024" (section 2.4, Pretraining; https://deploymentsafety.openai.com/gpt-oss, published 2025-08-05). They are Apache 2.0, gpt-oss-120b (117B total, 5.1B active) fits one 80 GB GPU, gpt-oss-20b (21B total, 3.6B active) runs in about 16 GB, and both are served as managed open models on Vertex AI. Under the release-date rule neither qualifies.

## Options

1. **Keep the release-date rule.** Use Llama 3.3 70B (and optionally GPT-4o-2024-11-20). Conservative and certain: their whole training, post-training included, ended before 2025. Excludes newer, stronger open models.
2. **Eligibility by documented pretraining cutoff, with conditions** (below). Admits gpt-oss-120b/20b (and models such as Llama 4, cutoff August 2024). Risk: post-training data dates are not published, and stated cutoffs are approximate.
3. **Time-sliced models (ChronoGPT vintages).** Every vintage is trained only on data before its year end. About 1.5B parameters with weak instruction following; would also need option 2's rule because the vintages were released in 2025.
4. **Option 2 plus a knowledge probe** (dated multiple-choice questions after the stated cutoff, accuracy not above chance) as a further condition. **Rejected 2026-10-18 (team decision).** The first question set (`probe_v1`, 214 month-end rate, exchange-rate and CPI questions from `macro_20261015_r1`, 2023-07 to 2026-06) failed its own gate before any model was called: a forecaster that knows nothing after June 2024 and repeats the last known value scored 43.0 % (61/142, 95 % CI [34.7, 51.5]) against the 25 % chance level, because these series move less than one option step within a few months. A valid probe needs a new question design or a different comparison, which the team judged not worth the time before M4-02. The code and the failed question set stay on branch `ewu18/predict-m2-09-knowledge-probe` (PR #53, closed without merging).

## Decision

Option 2, without a knowledge probe (option 4 rejected). A pretrained LLM may be scored on a claim only if **all** of these hold:

1. **Documented cutoff.** The model's provider states a pretraining or knowledge cutoff in an official model card or documentation; the source and quotation are recorded in the protocol. A model without one is judged by its release date instead.
2. **Cutoff before the outcome.** The stated cutoff month ends before the claim's outcome became public (`resolved_at`). For the held-out test (outcomes from 2025 on) any cutoff up to December 2024 qualifies.
3. **Fixed weights.** Open weights identified by repository revision or file hashes, or a dated provider snapshot; never a moving alias. The serving stack (provider or local runtime, quantization) is recorded.
4. **Disclosure.** Every reported LLM score says that eligibility rests on the provider's documented pretraining cutoff only, that post-training data dates are not published, and that no knowledge probe was run, so knowledge of later outcomes cannot be ruled out.

**Predeclared LLM outcome baselines:** gpt-oss-120b and gpt-oss-20b, both scored once in M4-02 on the same held-out claims as the frozen predictor and the numeric baselines, both reported whatever their results. Reasoning effort, prompt, inputs, output schema and serving are fixed in `docs/experiments/ms2-outcome-baseline.md` before any held-out access. The pair gives a strong and a lightweight reference; neither is chosen or dropped after seeing results.

Development stays without an LLM score (team decision of 2026-10-17), even though under this rule claims resolved after June 2024 would be eligible for gpt-oss.

## Consequences

- AGENTS.md section 5 and `skills/3-model-experiment.md` 3.2 are reworded to this rule (this PR; reviewer other than the author).
- M2-09 (goal, M2-09.3, acceptance, assumptions, decisions; M2-09.7, the knowledge probe, is cut), M4-02.8 and its assumption 3, M4-01 assumption 3, M5-05 and the protocol section 5 follow this rule. The roadmap's D5 row records the outcome-baseline part as proposed here.
- ADR-0005 ("LLM evaluation uses only outcomes resolved after the selected model's release") and ADR-0008 keep their text and get a dated pointer to this ADR.
- Running the models is a **[SIDE EFFECT]** under D5 and AGENTS.md section 6.3 (Vertex AI managed API or a GPU), approved separately; the 20-claim format smoke test (M2-09.3) comes first.
- The extraction model (`claude-sonnet-5-5`) is not affected: extraction is not scored against outcomes.

## Rollback plan

Revert AGENTS.md section 5 and `skills/3` to the release-date wording, mark this ADR superseded, and replace the predeclared models with Llama 3.3 70B in the protocol before M4-02 runs. After M4-02 has run, a rollback means reporting the gpt-oss scores as excluded, not deleting them.
