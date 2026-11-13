# ADR-0016: The ext_doc_v1 extraction output was reviewed by people; the review must be recorded

- Status: rejected 2026-11-12. The project does not claim a review of the extraction output by people; the extraction is reported by its
  automated checks (AGENTS.md section 5 since PR #145)
- Date: 2026-10-22
- Raised by: ewu18, in `docs/worklog/ewu18/1022.md`
- Decided by: the team, 2026-11-12 (no human checks in the data part), relayed by longtimenos (`docs/worklog/longtimenos/1112.md`)
- Supersedes: the "Rejection (2026-10-17)" section of [ADR-0010](ADR-0010-human-verification-of-llm-extraction.md), as far as it states that nobody checks the extraction output

## Context

- On 2026-10-17, PR #48 marked ADR-0010 `rejected` and recorded a team decision that "nobody verifies the extraction output". It also
  rewrote AGENTS.md section 5 to say so. The PR was opened and merged by its author within four minutes, with no review, although
  AGENTS.md section 9 rule 9 asks for a reviewer other than the author.
- That statement has since been copied into `docs/STATUS.md`, the M2-04 and M2-05 plans, `src/extract/README.md`,
  `src/resolve/README.md`, `docs/evidence/ms2/resolver_v0_report.md` and `docs/evidence/ms2/outcome_baselines_dev.md`.
- ewu18 states (2026-10-22) that the `ext_doc_v1` output in use **was reviewed by team members**, and that the review was not written
  down in the repo. A search of every work log from 2026-10-17 on and of `docs/evidence/` finds no record of it.
- So the repo currently says the opposite of what was done, and every agent follows AGENTS.md section 5. Leaving the repo silent is
  not an option either: an unrecorded review cannot be cited, reproduced or reported as a number.

## Options

1. Keep the 2026-10-17 wording. Rejected: it is not what happened.
2. Record that the output was reviewed by people, state exactly what is and is not on record, and have the reviewers add the record.
3. Restore ADR-0010's full verification protocol (sample, blind set, recall read) as a plan. Not chosen here: the team decides that
   separately; this ADR only corrects the record.

## Decision

**Option 2.**

- The `ext_doc_v1` output was reviewed by team members (stated by ewu18, 2026-10-22). The repo no longer says that no person checked it.
- Until the record below exists, reports say: *"reviewed by team members; the review is not yet documented, so no accuracy figure is
  reported"*, and list the automated checks (schema validity, quote grounding, verifier-call counts) as before.
- **What the reviewers add**, each in their own work log entry and summarised in `docs/evidence/ms2/extraction_review.md`:
  1. who reviewed, and on which dates;
  2. which records (accessions or `proposition_id`s, or the rule that chose them) and how many;
  3. what was checked (which fields, against what: the source document, the table headers);
  4. what was found: how many records were changed, dropped or added, and where the corrected records live;
  5. whether the reviewed records were changed in the published `extractions/ext_doc_v1/` files (they are create-only), or kept as a
     separate corrected layer.
- No number from the review is called accuracy unless the sample and the check are recorded as above, so a reader can reproduce it.

## Consequences

- **AGENTS.md section 5** (this PR): the extractor clause says the output was reviewed by team members (ADR-0016), and keeps the rule
  that no figure is called accuracy without a recorded, reproducible review.
- **ADR-0010** (this PR): a dated line under its status points here. Its "Rejection" section stays as history.
- **Follow-up after this ADR is accepted** (one PR, owners tagged): `docs/STATUS.md` (seed annotation, extract and resolve rows),
  the M2-04 and M2-05 plans (task rows and audit logs), the roadmap change log, `docs/architecture.md`, `src/extract/README.md`,
  `src/resolve/README.md`, and the "No person checked the extraction output" lines in the two MS2 evidence reports.
- The reviewers' record (Decision, list above) is an open task until `docs/evidence/ms2/extraction_review.md` exists.

## Rollback plan

If the team does not confirm the review, this ADR is marked `rejected`, AGENTS.md section 5 returns to its 2026-10-17 wording in a
reviewed PR, and ADR-0010's rejection stands.
