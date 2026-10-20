# LLM outcome baseline on the held-out test: `gpt-oss-120b`

Eligibility rests on the provider's documented pretraining cutoff (June 2024) only; post-training data dates are not published and no knowledge probe was run, so knowledge of later outcomes cannot be ruled out (ADR-0013). Scored on the held-out test before the outcome predictor existed (ADR-0015). Not investment advice; a guidance miss is not an accusation of bad faith. No person checked the extraction output (ADR-0010 rejected).

Run: {"frozen": {"code_commit": "5e8a4f1efbe47c1636bd3b712d85f73c6e57e6cd", "config_sha256": "42538c709694188f9129132ee32a111af7031f48912afb0e6a078294af7ba67a", "decoding": {"max_tokens": 4096, "num_ctx": 16384, "reasoning": "medium", "temperature": 1.0, "top_p": 1.0}, "prompt_hash": "7b49c881e174ee99", "prompt_version": "llm_v1", "seed": 20261017}, "serving": "Vertex AI us-central1, openai/gpt-oss-120b-maas, weight_version default, project ac215-508218", "request_model": "openai/gpt-oss-120b-maas", "resolved_sha256": "8a6317e9b3996d000d3529a210d5b46481df8cd11714a05c18b9b7314468ba6e", "counts": {"heldout_rows": 6176, "indeterminate_by_reason": {"basis_unclear": 1, "non_gaap_basis": 153, "not_yet_reported": 101, "out_of_scope_metric": 5577, "target_period_ended_before_t0": 14, "tier_below_3": 39, "unscorable_by_extractor": 1}, "scored_rows": 290, "ineligible_rows_outcome_before_cutoff": 0, "conflicting_rows": 0, "claims": 174, "claims_by_quantity": {"level": 109, "yoy_pct": 65}, "claims_by_verdict": {"fulfilled": 168, "not_fulfilled": 6}}, "tokens_in": 341487, "tokens_out": 146784}

Claims 174 (24 companies); valid answers 172. 95 % intervals resample companies.

| Predictor | n | accuracy | recall not fulfilled | precision not fulfilled | Brier |
|---|---|---|---|---|---|
| llm_p_fulfilled | 174 | 0.839 [0.771, 0.911] | 0.667 [0.333, 1.000] | 0.133 [0.000, 0.360] | 0.141 [0.107, 0.175] |
| llm_predicted_value | 174 | 0.868 [0.800, 0.930] | 0.667 [0.333, 1.000] | 0.160 [0.000, 0.410] | - |
| B1_always_fulfilled | 174 | 0.966 [0.902, 1.000] | 0.000 [0.000, 0.000] | n/a | 0.034 [0.000, 0.098] |
| B3_guidance_midpoint | 174 | 0.966 [0.902, 1.000] | 0.000 [0.000, 0.000] | n/a | - |

| Quantity and predictor | n | mean error | median error |
|---|---|---|---|
| level|llm | 108 | 0.028 (ape) | 0.018 |
| level|B3_guidance_midpoint | 108 | 0.022 (ape) | 0.018 |
| yoy_pct|llm | 64 | 2.410 (abs_error_pp) | 1.971 |
| yoy_pct|B3_guidance_midpoint | 64 | 2.376 (abs_error_pp) | 1.711 |
