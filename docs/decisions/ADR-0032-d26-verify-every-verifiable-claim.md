# ADR-0032: D26, verify every claim that can be verified, with sources beyond XBRL

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: ewu18, after the count studies `docs/experiments/ms3-other-metric-counts.md` and `docs/experiments/ms3-nongaap-feasibility.md`
- Decided by: the team, 2026-11-12 (group chat; relayed by ewu18 in `docs/worklog/ewu18/1112.md`): "every claim that can be verified is
  verified, everything usable is used; this takes precedence over AGENTS.md". AGENTS.md is rewritten in the same PR so the two agree;
  the PR needs a reviewer other than the author (AGENTS.md section 9 rule 9).
- Related: ADR-0012 (resolver v0), ADR-0023 (label store schema), ADR-0025 (held-out shown in the API), ADR-0029 (D6), the proposals in
  `docs/requirements/` (their scope line "GAAP/XBRL-checkable claims only" is superseded by this ADR)

## Context
- Resolver v0 scores revenue, GAAP, tier 3 only: 8,323 of 210,835 label-store rows (3.95 %); the predictor trains on 3,989 development
  claims. AGENTS.md section 5 kept non-GAAP and operational claims unscored and XBRL as the only source of truth for resolution.
- Development claims outside that scope (first issue, de-duplicated): non-GAAP with a magnitude 17,507; non-GAAP direction only 1,525;
  GAAP non-numeric (tier 0) 13,874; GAAP-checkable classes inside `other` 14,505 (tiers 2-3).
- For non-GAAP claims with a magnitude, the company's own earnings release for the target period is already in `raw/` and `processed/`
  for 98 % of them, with a candidate actual sentence for 61 %; a keyword match picks the right sentence for about a quarter (indicative
  reading of 40 pairs). Many non-numeric claims (accounting adoptions, segment changes, stock splits, deal closings) are stated as done or
  not done in the company's later SEC filings; some (product launches, events, pledges) only in other public sources.

## Decision
1. **Scope.** Every claim whose outcome can be verified by a documented, reproducible method is resolved and may be used (track records,
   evaluation, training), whatever its basis (GAAP or non-GAAP) and whether it has a magnitude. A claim is left unscored only when no
   such method exists for it (it is vague, has no observable outcome, or no source states the outcome); it keeps a reason.
2. **Sources, in this order.** (a) XBRL first-reported facts (as today); (b) the company's own SEC filings: the earnings release for the
   target period for non-GAAP actuals (the company's reported non-GAAP figure, with its reconciliation when given), later 8-K, 10-Q and
   10-K text for events; (c) other public sources (for example news or company web pages) only for claims (a) and (b) cannot verify.
3. **Every verdict carries its source and evidence**: `verdict_source` (`xbrl`, `company_release`, `sec_filing_text`, `web`), and the
   evidence (accession and sentence id, or URL, retrieval time and a content hash). `resolved_at` is the date the evidence became public;
   split and purge use it as today.
4. **Kept unchanged:** the verdict set; the issue-date split, purge and held-out use (AGENTS.md section 5, 6.6); point in time for
   features and labels; first-reported values for XBRL; no imputation; licensing (no earnings-call transcripts or podcasts; from web
   sources only links and the extracted fact, never third-party text); never a single
   company score; "not investment advice, a miss is not an accusation of bad faith".
5. **Reporting.** Rates are shown per `verdict_source` (and per metric family, horizon, as today), never pooled into one number without
   the split by source. Non-GAAP verdicts say that the company defines the measure.
6. **Web asymmetry.** From web sources, found evidence can fulfil or fail a claim; absence of evidence gives `indeterminate`, never
   `not_fulfilled`. The share of claims a source can reach is reported (larger companies have more coverage).

**Before a new source's verdicts are published or used to train:**
1. A method spec per claim group (how the actual or event is found, matched to the claim's period and measure, and judged), reviewed
   before code.
2. Versioned runs: any LLM step fixes the model, prompt and parameters and logs them in the manifest.
3. New verdicts reach consumers only in a new label run and schema version (`label_store_v2` or later; ADR-0023: columns are added).

## Order of work (proposal; each step its own task and PR)
1. Non-GAAP with a magnitude, from the company's release (`company_release`): the largest pool and a source already held.
2. Non-GAAP direction only, on the same actuals.
3. GAAP non-numeric from later SEC filings (`sec_filing_text`): reporting and corporate actions, deal closings, spin-offs, approvals,
   financing.
4. Web sources (`web`) for launches, events and pledges, last.
These run beside ADR-0029 (gross margin, capex) and a decision on the GAAP-checkable classes of `other`.

## Consequences
- AGENTS.md sections 1 and 5 are rewritten in this PR; section 6.1 points here for adding verification sources under these rules.
- The label store gains `verdict_source` and evidence columns in its next schema version; the predictor (M4-01) decides per source whether
  and how to train on the new verdicts; the selection analysis (M4-03) reports coverage per source.
- More labels and a broader track record.

## Rollback plan
Consumers keep reading label runs without the new sources (create-only, unchanged); a later decision can restrict scope again by a new ADR
and a new label run id. Reverting this PR restores the old AGENTS.md lines.

## Amendments
- 2026-11-12 (team decision, relayed by longtimenos): item 1 under "Before a new source's verdicts are published or used to train" keeps
  the method spec per claim group and drops "reviewed before code"; no human check is a gate in the data part (AGENTS.md sections 5 and 6
  since PR #145).
- 2026-11-12 (team decision, relayed by longtimenos): item 4 keeps no licensing rule; licensing follows AGENTS.md, which has none since
  PR #145. Every verdict still carries its evidence (decision 3).
