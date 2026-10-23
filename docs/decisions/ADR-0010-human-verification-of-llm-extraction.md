# ADR-0010: Humans verify the LLM's extraction output; the independent audit sets are replaced

- Status: rejected 2026-10-17 (team decision, recorded by juyuanjuyuan; see "Rejection" at the end). Proposed 2026-10-15 after the team sync of 2026-10-14
- 2026-10-22: the statement in "Rejection" that nobody checks the extraction output is superseded by [ADR-0016](ADR-0016-extraction-output-reviewed-by-people.md) (proposed): the `ext_doc_v1` output was reviewed by team members, and the review is to be recorded.
- Date: 2026-10-15
- Raised by: ewu18, in `docs/worklog/ewu18/1015.md` (entry "Align the extraction plans, ADRs and READMEs with the team's 2026-10-14 decisions")
- Decided by: team sync 2026-10-14 (verbal); recorded here; confirmation in the PR that adds this file

## Context

- ADR-0005 made extraction a fixed pretrained LLM with few-shot examples and said that *human-checked propositions supply prompt examples and an independent preprocessing audit*. M2-04 planned that audit as two human-labelled sentence sets (`development_audit` 40 rows, `final_audit` 110 rows, 125 sentences per annotator), labelled without seeing any model output, and scored against the extractor afterwards.
- ADR-0006 (accepted with this PR) moved the extractor to document-level input with examples drafted by an LLM and reviewed by a human, and left the audit sets unchanged. It also noted that the audit frame (rule-flagged sentences) cannot see most outlook-table rows, and added a whole-document recall read (M2-04.10).
- On 2026-10-14 the team decided the extraction pipeline it is running today as `ext_doc_v1` (`src/extract/config/extraction.yaml`, frozen 2026-10-15; shard 1 uploaded, shards 2-4 running):
  1. the LLM reads the document (a whole 8-K release; a 10-K/10-Q MD&A in 80,000-character chunks) with the 13 reviewed examples of `examples_v1`;
  2. a second LLM call reads the same text and the first call's list, and returns keep / fix / drop per proposition plus the propositions the first call missed;
  3. **people verify the LLM's output** instead of labelling sentences on their own. No sentence sheets are labelled for an audit set.
- The repo did not say (3) anywhere: M2-04.5-.7, `docs/annotation/guideline.md` section 1 ("no AI tool"), `docs/annotation/label_set.md` and `src/extract/README.md` still describe the independent audit. If nothing is written down, the next person will export the audit sheets and label 125 sentences each that nobody will use.

## Options

1. **Keep the independent audit sets** (M2-04.5-.7 as planned). Cleanest yardstick: the labels cannot be anchored by the model. Costs 125 sentences per annotator; its frame still misses outlook tables; the team decided against it.
2. **Humans verify the LLM's output** on a random sample, plus whole-document recall reads. Measures precision on what the model produced and recall on a small set of documents read end to end. Cheaper per proposition and it sees the table rows the sentence frame could not. Risk: anchoring (a verifier tends to accept a filled-in field); mitigated below.
3. **No human check** (the second LLM call is the only review). Rejected: two calls of the same model share blind spots, and no number in a report could be called an accuracy.

## Decision

**Option 2.** For every extraction run that is reported (first `ext_doc_v1`):

- **Verification sample.** A random sample of the run's propositions, stratified by form, section and metric family, drawn only from filings accepted before 2025-01-01, split into a *development* part (errors may change the prompt or the rules) and a *final* part (untouched until the run is reported, as `final_audit` was). Target size 100-150 propositions per part; widen if the intervals are too wide. Disagreements between the first call and the verifier call (`fix`, `drop`, `missed`) are oversampled and reported separately, because they are where the model is least sure.
- **What the verifier sees.** The proposition as the run stored it (after the verifier call), the verifier call's verdict and reason, the exact quote, and the **whole source document** with its headings and table rows. Each field is marked correct or wrong, with the corrected value; a proposition that should not exist is marked `drop`; a `missed` candidate from the verifier call is confirmed or rejected.
- **Anchoring check.** A subset of 30 propositions is also labelled *blind* (the verifier gets the document and the quote location, not the model's fields) and compared with the verified version of the same rows. The adjudicated 30-sentence pilot of M2-04.4 (annotator A imported, B pending) is the first blind set. If blind and verified labels disagree on more than a stated share of hard fields (period, basis, comparison), the verification protocol is tightened before the final part is read.
- **Recall.** Whole-document recall reads (M2-04.10) stay: 10-20 development-period documents, 8-K releases first, read end to end by a person who lists every forward-looking claim, compared with the run's output for the same documents.
- **Report.** Field-level precision on the verification sample with n and bootstrap intervals over filings; recall from the whole-document reads with n; the agreement of the verifier call with the human verdicts; blind-vs-verified agreement on the anchoring subset; development and final parts reported separately. "Agreement with human verification" is the phrase; it is not an independent gold standard and the report says so.
- **Rules that do not change.** Filings issued from 2025-01-01 are never sampled for verification or used to change prompts (AGENTS.md section 5); verifiers do not look up actual results, other filings or the web. _(2026-10-15: an earlier draft of this line kept a zero-shot run as a required baseline; [ADR-0011](ADR-0011-no-extraction-baselines.md) cuts every extraction baseline, so the verification sample scores the run that was made.)_

## Consequences

- **M2-04** (owner longtimenos): tasks .5-.7 are rewritten from "independent audit" to "verification of LLM output"; the pilot (.4) becomes the blind set; .10 keeps the recall read. `development_audit` and `final_audit` sheets are not exported; the frozen manifest `m2_04_v1` keeps its 30 `prompt_example` rows and the 8 guideline rows. The plan is changed in place in the PR that adds this ADR.
- **M2-05.5** scores runs on the verification sample instead of "the frozen audit".
- **Guideline** section 1 gets a verification mode: a verifier sees the model's output and the whole document and still looks nothing else up. **Label set**: two new roles for the tooling (`llm_verification` and `recall_read`); the old audit roles stay defined for the pilot rows only.
- **Tooling (follow-up, not in this PR):** `src/extract/annotate` exports schema-v0 records of a run for verification (per proposition, with the verifier verdict and a link to the document text) and imports the verified rows; `score` compares a run against the verified rows. Until it exists, verification uses a spreadsheet exported by a small script and the result is recorded in the work log.
- **ADR-0005**: the sentence "Human-checked propositions supply prompt examples and an independent preprocessing audit" is amended by ADR-0006 (examples) and this ADR (audit).
- **Reports and README**: `docs/evidence/ms2/annotation_report.md` reports verification results, not audit results; `src/extract/README.md` and `docs/architecture.md` say so.
- Nothing in `ext_doc_v1` changes: config, prompts, examples, shards and uploads are as frozen on 2026-10-15.

## Rollback plan

- The seed candidates, the frozen manifest and the export/import tools still exist, so the independent audit of option 1 can be run later on the same 500-candidate pool if a reviewer or the course staff asks for an unanchored number. The verification results are not lost; they become a second measurement.

## Rejection (2026-10-17)

- The team decided not to verify the extraction output in any form: no verification sample, no anchoring check, no recall read. The M2-04 pilot, the audit sheets and the GCS publication of M2-04.8 are cut too. M2-04 and M2-05 are closed as `done` with those tasks `cut`; the MS2 deliverables are the guideline, the tools, `examples_v1` and the complete `ext_doc_v1` run (PR 47).
- What holds is option 3 above: the verifier call is the only review of `ext_doc_v1`. The reasons option 3 was rejected still state its limits: the two calls share one model's blind spots, and no number in a report may be called accuracy. Reports give execution counts, schema validity, quote grounding and the verifier call's keep / fix / drop / added counts, and say that no person checked the output (AGENTS.md section 5).
- The rollback plan above still applies: the seed candidates, the frozen manifest and the tools exist if a reviewer or the course staff asks for a human-measured number.
