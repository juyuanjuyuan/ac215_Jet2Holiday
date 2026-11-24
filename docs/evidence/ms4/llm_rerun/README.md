# M4-02.8: gpt-oss-120b rerun on the frozen label run (2026-11-24)

The frozen ADR-0015 setup (gpt-oss-120b on Vertex AI, `src/predict/config/llm.yaml` sha256 `42538c70...`, prompt hash
`7b49c881e174ee99`) asked again on the held-out revenue claims of `labels_20261123_r2` that the early run (2026-10-19, 174 claims, 50
companies, `docs/evidence/ms2/llm_heldout/`) did not answer: ADR-0015 condition 6, because the held-out set changed (resolver v5, the
300 added companies of ADR-0020). Work log: `docs/worklog/juyuanjuyuan/1124.md`, entry "M4-02.8 LLM rerun ...". The responses are
scored only inside A0's one held-out attempt (protocol section 8), from A0's pinned `llm/` directory.

| Path | What |
|---|---|
| `prepare_input.py`, `prepare_input.json` | the one held-out read for this run (`read_split(..., final_evaluation=True)`, access log 2 -> 3 lines) and the local input file it writes (revenue `level` and `yoy_pct` rows of the development, purged and held-out splits; counts and sha256 only here; the file itself holds held-out outcomes and stays local) |
| `prompts.jsonl` | the 554 prompts (claim fields, revenue known at t0, the company's earlier outcomes public before t0; no outcome of the asked claim) |
| `plan_gpt-oss-120b.dryrun.json` | the dry run: 554 claims, 171 answered by the early run (cached, same prompt hash), 383 to call |
| `plan_gpt-oss-120b.json`, `responses/gpt-oss-120b/` | the run (after the calls) |

Code: `src/predict/llm.py` at the branch head; its prompt, call and parse code is unchanged since the frozen commit `5e8a4f1` (only how
inputs are recorded changed, `ac615a8`). The early responses are reused as they are, as the protocol says, although the new label run
gives some of their claims a longer list of earlier outcomes than their prompts had.

Three early responses have no claim here (their claims are not scored, or not first issues, in `labels_20261123_r2`); none shares a
claim key with a claim asked now, so no claim gets two answers.

## Cost estimate, recorded before any call (protocol section 8, ADR-0039)

383 calls x the early run's mean tokens per call (1,963 in, 844 out) = about 752,000 tokens in and 323,000 out; at the price the early
run was costed at ($0.09 / $0.36 per million, `docs/worklog/ewu18/1019.md`) about **USD 0.18**. Even at three times that price it stays
under USD 1, against the ADR-0039 cap of USD 100 for MS4 LLM calls on the team project. Time: the early run took 15 to 22 s per call, one
at a time, so about 1.6 to 2.3 hours.
