# AGENTS.md — Claim Ledger

Rules for every AI agent (Claude Code, Codex, Cursor, ...) and every human working in this repo.

Teammates work from different machines, and their agents share no memory with each other. **The git repository and the
GCS bucket are the only shared memory.** Anything the next person's agent needs to know must be written in the repo
(a plan, STATUS, a stage README, an ADR, or the PR description). Agent-private memory (e.g. `~/.claude/`) and the
untracked parts of `ingest_outputs/` (`raw_cache/`, `processed_local/`, scratch) exist on one machine only and do not count.

Adapted from the `Production-Workflow` framework; see `docs/plans/2026-10-03-juyuan-agent-workflow-framework.md` for what was kept and dropped.

## 1. What this project is

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings, turn each into a machine-resolvable
claim, resolve it against later-reported XBRL facts, predict open claims with calibrated uncertainty, and show per-company
track records against a peer base rate. Three layers with three different sources of truth: **resolution** (XBRL facts),
**prediction** (labels from resolution, judged out of sample), **track record** (counting over resolved claims).
Source documents: `docs/requirements/`. Pipeline map: `docs/architecture.md`. Current state: `docs/STATUS.md`.

## 2. The loop (every task, no exceptions)

1. **Sync and look.** `git fetch --all`; read `docs/STATUS.md`; list `docs/plans/` newest first; check open branches/PRs
   for the same stage (`gh pr list` if `gh` is installed, else `git branch -r` and the GitHub Pulls page).
2. **Plan first.** Create `docs/plans/YYYY-MM-DD-<handle>-<slug>.md` from `docs/plans/TEMPLATE.md` **before touching any
   file outside `docs/`, before any GCS write, and before any cloud or GPU spend.** Commit the plan alone as the first
   commit and push it (a draft PR containing only the plan is the best way to "claim" the work). See `skills/1-plan-first.md`.
3. **Work in small, verified steps.** Keep the plan's Progress log current; update `status`/`updated` in its header.
4. **Verify** with real commands and report the results faithfully. See `skills/5-verify.md`.
5. **Hand off.** Fill the plan's Outcome and Handoff, update `docs/STATUS.md` and the stage README, open a PR.
   See `skills/6-handoff-and-pr.md`.

**No plan, no work.** Only exemption: typo and formatting fixes in Markdown. A plan may be five lines, but it must exist
and must contain the `Goal`, `Plan` and `Verification` headings. CI (`scripts/check_plan.py`) fails any PR that changes
files outside `docs/` and `*.md` without a valid plan file in the same PR. Tasks that write to GCS or spend money need a
plan even when no code changes.

## 3. Collaboration protocol (remote agents)

- **Branches and PRs.** Never commit to `main`. Branch `<handle>/<stage>-<slug>`, open a PR into `main`, keep it to one task.
  Never force-push a branch someone else has pushed to. Rebase or merge `main` before opening the PR; never resolve a
  conflict by discarding another person's change.
- **One owner per stage at a time.** Stage owners are in `docs/STATUS.md`. If your task needs edits in another stage's
  directory, keep them minimal, say so in the plan, and tag the owner in the PR. Overlap found in step 1 means stop and tell
  the human; do not race.
- **Stage interfaces are contracts.** What a stage reads and writes (GCS prefixes, table columns, JSON schemas) is documented in
  that stage's `README.md`. Changing a contract that another stage consumes is a breaking change: write an ADR
  (`docs/decisions/`) first and get the consumer's owner to agree in the PR.
- **Decisions leave a trail.** Anything contested, expensive to reverse, or already changed twice gets an ADR. A decision
  the user or team rejected is recorded too, so nobody proposes it again.
- **Write down what is not in the code.** Data caveats, why a number is what it is, what was tried: plan Outcome, STATUS, or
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
  plans/                    one file per task, written BEFORE the work (the execution record)
  decisions/                ADRs
  requirements/             the project proposals (source of truth for scope)
src/<stage>/                code, one directory per pipeline stage: README.md, pyproject.toml, uv.lock, Dockerfile, config/
tests/<stage>/              pytest tests for that stage. Unit tests must run offline with no GCS and no gitignored inputs.
                            Data-level tests that need a local run (tests/process/test_run_outputs.py) skip when it is absent
data/                       small versioned data files only (data/universe/)
scripts/                    repo tooling (scripts/check_plan.py)
.github/                    PR template and the plan-check workflow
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
- The universe is the 50 largest US Nasdaq companies at 2015-12-31, including later-delisted ones (no survivorship bias).
  Key everything by **CIK**, not ticker. Do not change the universe.
- `t0` is the EDGAR **acceptance time**, not the filing date. Features and labels for a claim may use only information
  available at `t0` (point-in-time). Resolution uses **first-reported** XBRL values; periods come from fact start/end dates;
  Q4 = FY minus 9M YTD. If a fact is missing or a concept breaks, the verdict is `indeterminate`. No imputation.
- SEC fair access: at most 10 requests/second across all workers, a declared User-Agent, exponential backoff. Ingestion
  must be restartable and idempotent.
- Earnings-call transcripts and podcasts are out (licensing). Publish propositions and source links, not third-party text.

**Scope**
- GAAP/XBRL-checkable claims only. Revenue growth first; gross margin only where guided on a GAAP basis (capex is the
  fallback). Non-GAAP and operational claims are logged and **not scored**.
- Verdicts: `fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`.

**Modelling and evaluation**
- Split by **claim issue date**: development before 2025-01-01, held-out test from 2025-01-01. Purge any development claim
  whose outcome was reported on or after the first test issue date. The held-out set is not used for model or hyperparameter
  selection; report every variant you tried, not only the best.
- Required baselines: base rate per metric family; FinBERT-FLS plus rules; zero-shot LLM with the same schema; for the text-aware
  predictor, the structured-feature predictor.
- Every run logs config, seed, data version (processed run id), code commit and metrics. Each layer is evaluated separately.
- Selection bias is a first-class result: report the naive fulfillment rate next to IPW estimates and assumption-free bounds.
- Pretrained LLMs may have seen outcomes: evaluate them only on claims resolved after their release.

**Product and wording**
- Never a single company-level "trust score". Show company x metric family x horizon, next to the peer base rate, with an
  uncertainty range and sample size, and link every verdict to its source text.
- Not investment advice, and a miss is not an accusation of bad faith. Say so wherever results are shown.

## 6. Ask first (stop and get a human or team decision)

1. Changing scope: universe, metric families, time split, the verdict set, adding a data source.
2. Anything destructive or shared: deleting or overwriting bucket objects, force-push, rewriting history, deleting someone's branch.
3. Spending: GPU or Vertex jobs, large inference runs, LLM API bulk calls, new GKE/Cloud Run resources, bulk GCS egress.
4. New heavy dependencies or tooling choices where the proposals disagree (see `docs/requirements/README.md`): tracker, serving stack, base model.
5. Changing a stage contract another stage consumes (section 3), or relaxing a QC gate / expectation to make it pass.
6. Touching the held-out test set for anything except the final evaluation.
7. Anything credential-, licensing- or privacy-related.

Search the repo first (STATUS, plans, ADRs, stage READMEs, code). If prior art answers it, follow it and cite it in the plan.
If docs and code disagree, record the conflict in the plan rather than silently picking one.

## 7. Skills (load the one that matches; they are plain Markdown)

| When | Load |
|---|---|
| Starting any task | `skills/1-plan-first.md` |
| Ingest / process / extract / resolve code, GCS layers, XBRL, SEC access | `skills/2-data-stage.md` |
| Extractor, predictor, conformal, selection correction, backtest, any experiment | `skills/3-model-experiment.md` |
| API, frontend, Docker, CI/CD, Cloud Run / GKE | `skills/4-service-and-deploy.md` |
| Before saying anything is done | `skills/5-verify.md` |
| Finishing: plan Outcome, STATUS, PR | `skills/6-handoff-and-pr.md` |

## 8. Definition of done

- A plan file exists, status `done`, Outcome and Handoff filled with real commands and numbers.
- Tests and gates relevant to the change ran; failures and skipped checks are stated, not hidden.
- Stage README, `docs/STATUS.md` and any ADR reflect the change; no gitignored file is the only record of a finding.
- PR opened from a task branch using the PR template. Anything not built, not run, or not verified is labelled that way.
