# AGENTS.md — Claim Ledger

Rules for every AI agent (Claude Code, Codex, Cursor, ...) and every human working in this repo.

Teammates work from different machines, and their agents share no memory with each other. **The git repository and the
GCS bucket are the only shared memory.** Anything the next person's agent needs to know must be written in the repo
(a work log entry, STATUS, a stage README, an ADR, or the PR description). Agent-private memory (e.g. `~/.claude/`) and the
untracked parts of `ingest_outputs/` (`raw_cache/`, `processed_local/`, scratch) exist on one machine only and do not count.

Adapted from the `Production-Workflow` framework; see the entry "Add a remote multi-agent collaboration framework" in `docs/worklog/juyuan/1003.md` for what was kept and dropped.

## 1. What this project is

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings, turn each into a machine-resolvable
claim, resolve it against what was later reported, predict open claims with calibrated uncertainty, and show per-company
track records against a peer base rate. Three layers with three different sources of truth: **resolution** (XBRL facts first,
then the company's SEC filings and other public sources, each verdict carrying its source; ADR-0032),
**prediction** (labels from resolution, judged out of sample), **track record** (counting over resolved claims).
Source documents: `docs/requirements/`. Pipeline map: `docs/architecture.md`. Current state: `docs/STATUS.md`.

## 2. The loop (every task, no exceptions)

1. **Sync and look.** `git fetch --all`; read `docs/STATUS.md`; read the roadmap `docs/plans/README.md` and the milestone plan
   for your stage (`docs/plans/milestoneN/`); skim teammates' latest day files in `docs/worklog/*/` for the same stage; check open
   branches/PRs for the same stage (`gh pr list` if `gh` is installed, else `git branch -r` and the GitHub Pulls page).
2. **Log first.** Open today's file `docs/worklog/<handle>/MMDD.md` (create it if this is your first work today) and add an entry from
   `docs/worklog/TEMPLATE.md` with Goal, Plan and Verification **before touching any file outside `docs/`, before any GCS write, and before
   any cloud or GPU spend.** If the work is a task of a milestone plan, cite its id (for example `M3-02.4`) in `refs:`. Commit the entry as
   the first commit and push it (a draft PR containing only the entry is the best way to "claim" the work). See `skills/1-plan-first.md`.
3. **Work in small, verified steps.** Keep the entry current: `status`, and `### Log` lines for same-day updates. A second task on the same
   day is a new `##` entry in the same file.
4. **Verify** with real commands and report the results faithfully. See `skills/5-verify.md`.
5. **Hand off.** Set the entry to `done`, fill its Outcome and Handoff, update `docs/STATUS.md`, the stage README and the milestone task row,
   open a PR. See `skills/6-handoff-and-pr.md`.

**No log entry, no work.** Exemptions: typo and formatting fixes in Markdown, and maintenance of the roadmap and the milestone plans under
section 9 (that is planning itself; it still goes through a PR). An entry may be five lines (a one-line Goal, a one-line Plan, one
verification command), but it must exist and must contain the `Goal`, `Plan` and `Verification` sections. One entry per branch/PR, not per
commit. CI (`scripts/check_worklog.py`) fails any PR that changes files outside `docs/` and `*.md` without a valid entry in the author's own
directory. Tasks that write to GCS or spend money need an entry even when no code changes. The automated pipeline (ADR-0017) writes its
entries as handle `pipeline-bot` before its first GCS write.

**Plans and the work log are different things.** `docs/plans/` holds what the team intends to do (the roadmap and the milestone plans);
`docs/worklog/` holds what was done. Never record finished work in `docs/plans/`, and never put a proposal for the team in the work log.
Work log rules (full text and entry format: `docs/worklog/README.md`):
- **Own directory only.** You write only in `docs/worklog/<your-handle>/` (the handle in your branch name `<handle>/<stage>-<slug>`). CI fails a PR
  whose entry files are in someone else's directory. To comment on a teammate's work, write it in your own entry and cite theirs in `refs:`.
- **One file per person per day, named `MMDD.md`** (local date). Same-day updates and same-day tasks all go into that one file. No other file
  names are allowed in `docs/worklog/<handle>/`.
- **Days are closed.** Do not rewrite an earlier day's file (typo fixes aside; CI warns). A task that is not finished at the end of the day gets
  `status: continued` and a Handoff, and continues in a new entry in the next day's file with `refs:` back to it.
- **History is never deleted** (CI fails a PR that deletes or moves away a log file). Correct a mistake by adding a dated line.

## 3. Collaboration protocol (remote agents)

- **Branches and PRs.** Never commit to `main`. Branch `<handle>/<stage>-<slug>`, open a PR into `main`, keep it to one task.
  Never force-push a branch someone else has pushed to. Rebase or merge `main` before opening the PR; never resolve a
  conflict by discarding another person's change.
- **One owner per stage at a time.** Stage owners are in `docs/STATUS.md`. If your task needs edits in another stage's
  directory, keep them minimal, say so in your entry, and tag the owner in the PR. Overlap found in step 1 means stop and tell
  the human; do not race.
- **Stage interfaces are contracts.** What a stage reads and writes (GCS prefixes, table columns, JSON schemas) is documented in
  that stage's `README.md`. Changing a contract that another stage consumes is a breaking change: write an ADR
  (`docs/decisions/`) first and get the consumer's owner to agree in the PR.
- **Decisions leave a trail.** Anything contested, expensive to reverse, or already changed twice gets an ADR. A decision
  the user or team rejected is recorded too, so nobody proposes it again.
- **Write down what is not in the code.** Data caveats, why a number is what it is, what was tried: your entry's Outcome, STATUS, or
  the stage README. Not chat, not agent memory.
- **Credentials stay on your machine.** Never commit keys, tokens, service-account files, `.env`, or gcloud config.
  Access to the `claimledger` bucket is granted per Google account by the bucket owner. If you get `403` or
  `Reauthentication failed`, stop and ask your human to run `gcloud auth login` / `gcloud auth application-default login`;
  do not work around it.

## 4. Repo map

```
AGENTS.md  CLAUDE.md        this file; CLAUDE.md just imports it
skills/                     task playbooks, load the one that matches (section 7)
docs/
  STATUS.md                 stage board, data-layer state, known data caveats, open decisions
  architecture.md           pipeline map and stage contracts index
  plans/                    only plans, nothing that records finished work: README.md = roadmap (the overall plan for course
                            milestones MS2-MS5, decision register); milestone2/ ... milestone5/ = the detailed milestone plans
                            (an index + one file per workstream)
  worklog/                  what was done: <handle>/MMDD.md = one directory per person, one file per day, one entry per task
                            (README.md = rules and format, TEMPLATE.md = the entry template)
  decisions/                ADRs
  requirements/             the project proposals (source of truth for scope)
src/<stage>/                code, one directory per pipeline stage: README.md, pyproject.toml, uv.lock, Dockerfile, config/
tests/<stage>/              pytest tests for that stage. Unit tests must run offline with no GCS and no gitignored inputs.
                            Data-level tests that need a local run (tests/process/test_run_outputs.py) skip when it is absent
data/                       small versioned data files only (data/universe/)
scripts/                    repo tooling (scripts/check_worklog.py)
.github/                    PR template and the worklog-check workflow
ingest_outputs/             shared selectively: reports, their scripts and the audit inputs src/process reads are tracked
                            (whitelist in .gitignore; keep it small). raw_cache/, processed_local/ and scratch stay local
```

Existing stages: `src/ingest/` (raw layer), `src/process/` (processed layer). Planned and not yet created:
`src/extract`, `src/resolve`, `src/predict`, `src/api`, a frontend. Create a stage directory with the same shape as `src/process/`.
Run a stage from the repo root, e.g. `uv run --project src/process python -m src.process.run --stage all --run-id <id>`.
Run its tests: `uv run --project src/process pytest tests/process -q`. **A skipped test is not a passed test:** always report
the skipped count and why (on a machine without a local processed run, the data-level checks do not execute).

## 5. Project invariants (from the proposals; do not violate, do not "improve" silently)

**Data**
- `gs://claimledger/raw/` is write-once: create-only uploads (`if_generation_match=0`), never overwrite, never delete.
  `processed/<run_id>/` is generated by code only, never hand-edited, published create-only under a **new run id** every time
  (a code change makes the old manifest's code hash stale). `annotations/` is append-only. Deleting anything in the bucket is a human's call.
  Create-only writes by the automated pipeline under `raw/`, `processed/`, `extractions/`, `labels/` and `runs/` are approved in advance
  (ADR-0017).
- The universe is the 50 largest US Nasdaq companies at 2015-12-31 plus the 300 companies drawn by the D25 rule
  (`data/universe/d25/added.csv`, ADR-0020), including later-delisted ones (no survivorship bias); ingest reads all 350 from
  `data/universe/universe_ingest_all.csv`. Key everything by **CIK**, not ticker. Change the universe only through an accepted ADR that
  fixes the selection rule in advance (D25: keyed by CIK, as of a fixed date, delisted companies kept); the pipeline builds the list from
  that rule (ADR-0017).
- `t0` is the EDGAR **acceptance time**, not the filing date. Features and labels for a claim may use only information
  available at `t0` (point-in-time). Resolution uses **first-reported** XBRL values; periods come from fact start/end dates;
  Q4 = FY minus 9M YTD. If a fact is missing or a concept breaks, the verdict is `indeterminate`. No imputation.
- SEC fair access: at most 10 requests/second across all workers, a declared User-Agent, exponential backoff. Ingestion
  must be restartable and idempotent.
- Earnings-call transcripts and podcasts are out (licensing). Publish propositions and source links, not third-party text.

**Scope**
- Every claim that can be verified by a documented, reproducible method is resolved and may be used, GAAP or non-GAAP, numeric or not
  (D26, ADR-0032). Sources in order: XBRL first-reported facts; the company's own SEC filings (its earnings release for non-GAAP actuals,
  later 8-K / 10-Q / 10-K text for events); other public sources last. Every verdict carries `verdict_source` and its evidence; rates are
  reported per source; from web sources absence of evidence is `indeterminate`. Claims no method can verify are logged with a reason and
  not scored. Metric families on XBRL so far: revenue; gross margin (extracted basis `GAAP` or `unclear`) and capex (after a `processed/`
  column exists), ADR-0029. A new source's verdicts are published only after its method spec and a blind human check (ADR-0032 gates).
- Verdicts: `fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`.

**Modelling and evaluation**
- Split by **claim issue date**: development before 2025-01-01, held-out test from 2025-01-01. Purge any development claim
  whose outcome was reported on or after the first test issue date. The held-out set is not used for model or hyperparameter
  selection; report every variant you tried, not only the best.
- The public API and the frontend show the held-out claims and their verdicts (ADR-0025). Never use them for model work: features,
  model or hyperparameter selection, prompts, few-shot examples, or error analysis that feeds back into a model. Read the held-out
  set only through `src.resolve.split.read_split(..., final_evaluation=True)` in the final evaluation, and never from the API, the
  frontend or `out/api_bundle`.
- Required baselines, for the outcome predictor only: the base rate per metric family; the zero-shot pretrained-LLM outcome
  prediction (M2-09); for the text-aware predictor, the structured-feature predictor. The extractor is not a learned task and has no
  model baseline (ADR-0011). Its `ext_doc_v1` output was reviewed by team members (ADR-0016); until that review is recorded in
  `docs/evidence/ms2/extraction_review.md`, report the automated checks (schema validity, quote grounding, verifier-call counts), say the
  review is not yet documented, and never call any number accuracy unless its sample and check are recorded and reproducible.
- Every run logs config, seed, data version (processed run id), code commit and metrics. Each layer is evaluated separately.
- Selection bias is a first-class result: report the naive fulfillment rate next to IPW estimates and assumption-free bounds.
- Pretrained LLMs may have seen outcomes: evaluate them only on claims resolved after the model's documented pretraining cutoff
  (its release date when no official cutoff is published), with fixed weights and the disclosure of ADR-0013.

**Product and wording**
- Never a single company-level "trust score". Show company x metric family x horizon, next to the peer base rate, with an
  uncertainty range and sample size, and link every verdict to its source text.
- Not investment advice, and a miss is not an accusation of bad faith. Say so wherever results are shown.

## 6. Ask first (stop and get a human or team decision)

1. Changing scope: universe, metric families, time split, the verdict set, adding a data source (verification sources under ADR-0032's
   rules and gates are decided by D26; a new source still needs its method spec and check before use). Adding companies under an accepted
   selection-rule ADR is approved in advance (ADR-0017).
2. Anything destructive or shared: deleting or overwriting bucket objects, force-push, rewriting history, deleting someone's branch.
3. Spending: GPU or Vertex jobs, large inference runs, LLM API bulk calls, new GKE/Cloud Run resources, bulk GCS egress. Standing
   exception (ADR-0017, amount per added company from ADR-0020): extraction of added companies up to $40 each, and of new filings of
   existing companies up to $40 per quarter, at list price.
4. New heavy dependencies or tooling choices where the proposals disagree (see `docs/requirements/README.md`): tracker, serving stack, base model.
5. Changing a stage contract another stage consumes (section 3), or relaxing a QC gate / expectation to make it pass. Expected counts
   that the independent audit stage writes for legitimately grown data are not a relaxation (ADR-0017); changing gate code is.
6. Touching the held-out test set for anything except the final evaluation.
7. Anything credential-, licensing- or privacy-related.

Search the repo first (STATUS, plans, work log, ADRs, stage READMEs, code). If prior art answers it, follow it and cite it in your entry.
If docs and code disagree, record the conflict in your entry rather than silently picking one.

## 7. Skills (load the one that matches; they are plain Markdown)

| When | Load |
|---|---|
| Starting any task | `skills/1-plan-first.md` |
| Ingest / process / extract / resolve code, GCS layers, XBRL, SEC access | `skills/2-data-stage.md` |
| Extractor, predictor, conformal, selection correction, backtest, any experiment | `skills/3-model-experiment.md` |
| API, frontend, Docker, CI/CD, Cloud Run / GKE | `skills/4-service-and-deploy.md` |
| Before saying anything is done | `skills/5-verify.md` |
| Finishing: entry Outcome, STATUS, PR | `skills/6-handoff-and-pr.md` |

## 8. Definition of done

- Your entry in `docs/worklog/<handle>/MMDD.md` exists, status `done`, Outcome and Handoff filled with real commands and numbers.
- Tests and gates relevant to the change ran; failures and skipped checks are stated, not hidden.
- Stage README, `docs/STATUS.md` and any ADR reflect the change; no gitignored file is the only record of a finding.
- PR opened from a task branch using the PR template. Anything not built, not run, or not verified is labelled that way.
- If the task is part of a milestone plan, its task row is updated and the sync rule in section 9 was applied.

## 9. Roadmap and milestone plans: the two-way sync rule

`docs/plans/README.md` is the **roadmap** (the overall plan for the course milestones MS2-MS5: dates, scope tiers, dependencies, the
decision register D1...). `docs/plans/milestoneN/` holds the **detailed plans**: a `README.md` index (course-requirement traceability,
schedule, exit checklist) and one `NN-<slug>.md` per workstream (tasks with ids like `M3-02.4`, acceptance, assumptions to verify,
decisions for the auditor, audit log). They are proposals that teammates audit: follow, modify or reject, recorded in the plan's Audit log.
A milestone plan is not a log entry: it says what to do, the work log (section 2) says what was done. Work still needs a log entry that cites the task id in `refs:`.

**Rule: the roadmap and the detailed plans are one document set. A change to one is incomplete until the other is updated, in the same PR.**

1. **Detailed -> roadmap.** Changing a plan's `status`, `owner`, `internal_due`, `depends_on`, `course_reqs` or title, or adding, removing
   or renaming a plan file, means updating its row in the milestone index and in the roadmap (they must show the same values as the plan header).
2. **Roadmap -> detailed.** Changing a date, scope tier, dependency or decision (the D-register) means opening every plan it touches
   (the register's "Blocks" column, the milestone index) and updating it and its Audit log.
3. **Status rolls up.** A plan is `done` only when all its tasks are `done` or `cut` (with a reason). Index and roadmap rows copy the plan's status; they never hold their own.
4. **Log entries close the loop.** When a work log entry that cites a milestone task reaches `done`, set that task row to `done` with a link to the entry (`docs/worklog/<handle>/MMDD.md`) and the PR.
5. **Decisions.** A decided D-item gets an ADR and its number in the register; the plans that listed it under "Decisions for the auditor" are updated to say what was decided.
6. **Course changes.** If a course page changes (date, requirement, rubric), update the roadmap calendar, the milestone index traceability matrix and every affected plan together, and note the fetch date.
7. **Shared record.** Anything that changes a stage's state still updates `docs/STATUS.md` (section 3/8); a roadmap-level change also adds a row to the roadmap's Change log.
8. **Precedence.** A milestone plan never overrides sections 5 and 6 of this file. If a plan conflicts with them, this file wins: fix the plan and record the conflict in its Audit log.
9. **Maintenance PRs** (editing the roadmap or milestone plans only) are docs-only, need no work log entry (log them anyway when it is more than a typo), and still go through a PR with a reviewer other than the author. The PR template has a checkbox for this rule.
10. **Replace superseded plans in place.** Plan Markdown (including the roadmap, milestone plans and planning drafts) must present
    only the current proposal. Replace outdated text directly, including earlier AI-generated assumptions; do not retain the old
    proposal alongside the new one or append a competing version. Git history preserves earlier versions. Required Audit/Change log
    entries should briefly state the change and reason without reproducing obsolete proposals. ADRs and work logs retain their
    existing history rules; the sync rule and ask-first requirements still apply.
