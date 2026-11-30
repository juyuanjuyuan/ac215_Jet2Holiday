# MS4 held-out evaluation: protocol (M4-02.1, written before any MS4 held-out read)

Owner: juyuanjuyuan. Plan: `docs/plans/milestone4/02-heldout-evaluation.md` (M4-02) and `04-trading-backtest.md` (M4-04, section 10 here).
Work log: `docs/worklog/juyuanjuyuan/1118.md`. Machine-readable part: `src/eval/config/ms4_heldout.yaml`. Entry point: `src/eval/heldout.py`.

**Status: frozen 2026-11-24** (M4-02.1). Written 2026-11-18, before any MS4 held-out evaluation read; brought to the M4-01 decisions as
they stood on 2026-11-23 (D-1 `labels_20261123_r2`, D-2 as changed, D-3, D-4, ADR-0041 accepted); the freeze fields are filled (section
12). The one held-out read before the freeze is the M4-02.8 LLM rerun's (section 8, ADR-0015 condition 6), which uses no candidate.
`src/eval/heldout.py` reads held-out rows only for a candidate of the frozen YAML file, once, after this file is merged to `main`; any
later change goes into the change log (section 13) with its reason and never replaces a result.

Not investment advice. A guidance miss is not an accusation of bad faith.

## 1. What this protocol fixes

The held-out test is the one out-of-sample evaluation of the outcome predictor (ADR-0005), used once per frozen candidate (AGENTS.md
section 5). This file fixes, before access: what is evaluated (section 2), on which rows and with which cut-off (section 3), the targets
(section 4), the metrics, breakdowns and intervals (sections 5 and 6), the run procedure and its guards (section 7), the LLM baseline
(section 8), the preprocessing and resolver checks (section 9), the trading-test pre-registration (section 10) and the disclosures
(section 11). There is no selection on the held-out test: every number below is reported, none chooses a model.

## 2. What is evaluated

| Id | What | Source | When it is run |
|---|---|---|---|
| frozen candidate | the group A candidate that the M4-01 selection rule freezes (A0 unless A1, A6 or A7 replaces it; the reruns on `labels_20261123_r2` kept A0) | M4-01.6 run id, model artifact sha256; scorer `quantile_model` (`src/eval/candidates.py`) | once |
| A0 | the ADR-0028 reference, if the frozen candidate is not A0 | M4-01 run of A0 | once |
| B2 and B2p (M4-11) | the dynamic probability with I/B/E/S and CRSP (B2, `tpfnt_dyn_xg_px_cons`) and without (B2p, `tpfnt_dyn_xg`, the served model), at t0, 90, 30 and 7 days before the release (D-4: every horizon), against B0 (the 2025 fold's development base rate, pooled, as M4-01 group B) | M4-01.6 frozen bundles; scorer `dynamic_model` (`src/eval/dynamic_scorers.py`, PR #221), run on the member's machine that holds I/B/E/S and CRSP | once (one candidate holds both bundles) |
| B1-B4 | always fulfilled; the development base rate (share fulfilled among the development claims the final fold may use, as M4-01 and the product); guidance midpoint; prior surprise from development claims of the company and kind resolved before t0 (M2-09) | `src/eval/candidates.py` with `src/predict` at the frozen commit | inside each candidate's attempt, on the same claims |
| LLM | gpt-oss-120b outcome baseline (ADR-0013, ADR-0015) | section 8 | the early responses are reused inside the frozen candidate's attempt; a rerun only on claims they did not score |
| analyst benchmark | ADR-0041 item 4 (accepted 2026-11-23): B2 and B2p against the consensus-only model on claims with a consensus, with the disclosure that this model family's held-out set was read before | the consensus-only model frozen locally (`src/predict/freeze.py fit --model consensus`, licensed); scorer `analyst_benchmark` (`src/eval/dynamic_scorers.py`, PR #221), same machine as B2 | once |

- **One attempt per candidate.** A second attempt needs an approved rerun in the YAML file (`reruns`), committed before it; both
  attempts are reported (section 7).
- **Disclosure, whatever is frozen:** the t0 variant `base+macro` (A1) and the dynamic model (B2) were already scored on held-out claims on
  the research branch `longtimenos/predict-asof-research` (M4-01 protocol section 9; plan M4-11), and gpt-oss-120b was scored on the
  held-out test on 2026-10-19 (ADR-0015). M4-01 decision D-3 says whether A1 and B2 stay eligible; the report states it either way.
- **Every variant tried is reported**, including failed attempts (a reserved attempt whose run crashed counts as an attempt).

## 3. Data

- **Label run:** the run M4-01 decision D-1 fixes: `labels_20261123_r2` (D-1 as changed on 2026-11-23; schema `label_store_v5`, rule
  `resolve_v5`, built on `proc_20261122_r1`, all 350 companies), sha256 `13661d96de17bffbf194e1a23ea05cdc60d15329dbf3d8843c94b60c3c44b476`.
  The entry point checks it before reading.
- **Held-out rows:** `split == "heldout"` of `src.resolve.split` (t0 on or after 2025-01-01, outcome public or nothing to wait for), read
  only by `src/eval/heldout.py` through `read_split(..., final_evaluation=True)`. Never from the public API, the frontend or
  `out/api_bundle` (ADR-0025), and never for features, selection, prompts, few-shot examples or error analysis that feeds back into a model.
- **Outcome cut-off:** the latest acceptance date of the raw state the frozen label run's processed run was built from: **2026-10-29**
  (`proc_20261122_r1`: its latest filing acceptance, 2026-10-29 16:56 ET, and its latest XBRL first-filed date are both 2026-10-29). Held-out rows whose outcome became public after the cut-off are the prospective set (ADR-0036): counted here,
  never scored here, evaluated once in M5-05.
- **Claims scored:** as M4-01 protocol section 2: numeric revenue claims of the quantities `level` and `yoy_pct`, one per claim (its
  first issue), the threshold reproducing the label store's verdict, implausible `level` values excluded and listed. Other quantities and
  families are counted and get no prediction.
- **Unresolved rows:** `indeterminate` rows (a `reason` is set) are counted by reason and not scored. `withdrawn` counts as
  `not_fulfilled` in every probability metric, with its count reported (ADR-0035 item 2); value metrics follow M4-01 decision D-2 as
  changed on 2026-11-21 (a withdrawn claim with a reported value enters the value metrics with that value), recorded in the YAML file as
  `claims.withdrawn_in_value_metrics: true`. Group B scores a withdrawn claim at a point only while it is still open, as on development
  (M4-01 protocol section 2).
- **Claims that cannot be built:** a scored held-out claim without an extraction record, whose stored bounds differ from its record's,
  whose threshold does not reproduce its verdict, or with an implausible `level` value is excluded and listed with its reason
  (`excluded.parquet`); the run does not stop for it.
- **Features** are built exactly as at the frozen commit, from information public at each claim's t0; the company track record uses
  development claims resolved before t0 only (`features.track(..., history=development)`), so no held-out outcome enters a feature. The
  development claims are built with the frozen model's own withdrawn handling (A0: `reported_value`; group B: `not_fulfilled`), so the
  track record means what it meant in training.
- **Group B snapshots** (B2, B2p, analyst benchmark): each scored claim's snapshots at t0 and 90, 30 and 7 days before its release,
  with the development definitions of M4-01 group B (`points.development_tables`): `dynamic.build`, `xguide.block` (guidance mentions
  of the development, live and held-out rows: identity, bounds, acceptance date; never a verdict or a realized value), `price.price_block`
  (NaN after CRSP's last trading day) and `consensus.consensus_block` over both I/B/E/S pulls. A value dated after its snapshot stops the
  run; a claim without a release date is excluded and listed. The written tables hold no I/B/E/S or CRSP value (ADR-0041).

## 4. Targets and units

As ADR-0028 and the M4-01 protocol: the realized surprise against the guidance midpoint, in percent of the midpoint for `level` and in
percentage points for `yoy_pct`; the threshold is the surprise at which the verdict flips; p(fulfilled) is read off the predicted
quantiles at the threshold. Values are first-reported XBRL facts (AGENTS.md section 5).

## 5. Metrics

As M4-01 protocol section 5, so development and held-out numbers compare:
- **Value:** pinball loss averaged over the 19 levels 0.05-0.95; MAE of the median; RMSE.
- **Interval:** 80% coverage (q0.10-q0.90) and mean width; the share of claims with `insufficient_support`.
- **Probability:** Brier with the Murphy decomposition (reliability, resolution, uncertainty); ECE and the reliability table with 10
  equal-width bins.
- **Paired differences** on the same claims: frozen candidate minus B3 (MAE), minus B2 (Brier), minus A0 (pinball, when the frozen
  candidate is not A0).
- **Group B (B2, B2p), at each of t0, 90, 30 and 7 days before the release, on the claims still open:** Brier with the Murphy
  decomposition, ECE and the reliability table; B2 minus B0 and B2p minus B0 with company-clustered 95% intervals; breakdowns by quantity,
  issue year, company group and claim kind, as `src/predict/groupb.py` reports development.
- **Analyst benchmark (ADR-0041 item 4):** on the snapshots with a consensus, the Brier of B2, B2p, the consensus-only model and the base
  rate by kind, each minus the consensus-only model; the headline is 30 days before the release (B2 and B2p minus the consensus-only
  model, "beats" when the interval's upper end is below 0); claims without a consensus at 90 and 30 days against the base rate; the share
  with a consensus at each point.
- **Product rule check (reported, not applied):** whether the frozen candidate's Brier minus B2 has a 95% interval entirely below zero on
  the held-out test. The rule that decides what the app shows was applied on development (ADR-0028, M4-01 section 6); the held-out result
  is reported next to it and does not change it.

## 6. Breakdowns, intervals and sparse cells

- **Breakdowns, each with n:** claim kind (`level`, `yoy_pct`); issue year (2025, 2026); company group in the three columns of ADR-0020:
  the original 50; the 300 added companies weighted by `inclusion_prob`; the 350 unweighted for reference.
- **Intervals:** company-clustered bootstrap, 1,000 draws, seed 20261104 (as M4-01); 95% percentile intervals for every metric and every
  paired difference.
- **Sparse cells:** a cell with fewer than 30 scored claims shows its counts only, no metric (plan M4-02 decision "Sparse cells").
- **Counts first:** every report opens with held-out rows, scored claims, indeterminate rows by reason, after-cut-off rows, excluded
  rows by reason, per quantity and company group.

## 7. Procedure and guards

1. **Freeze (2026-11-23 noon, M4-01.6).** Fill section 12's fields in this file and in the YAML file, set `status: frozen`, merge to
   `main`. The merge commit is older than any access-log line it is evaluated with.
2. **One command per candidate:** `python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate <id>
   --candidate-dir <dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout/<id>/`. Before any held-out row is read it checks:
   - the protocol is `frozen`, committed and unchanged in the working tree, with every freeze field filled;
   - the code paths named in the YAML file are unchanged between the frozen commit and the evaluated commit, and not modified locally;
   - the label file and every candidate artifact match their recorded sha256;
   - the ledger holds fewer attempts for this candidate than 1 plus its approved reruns;
   - the scorer's preflight: every file it uses is pinned in the YAML file, the model was trained on the frozen label run (its
     `run.json`), its processed tables and extraction records match the training run's sha256, the model loads. A failure here is
     refused before the reservation, so it does not use the attempt. `python -m src.eval.heldout preflight` rehearses these checks
     before the freeze, reads no held-out row and prints the hashes for section 12.
3. **Ledger.** The entry point reserves the attempt create-only (`attempt_<n>.start.json`) under the ledger prefix of the YAML file
   (`gs://claimledger/runs/heldout/<protocol_id>/<candidate>/`) before it reads, and writes `attempt_<n>.result.json` create-only after.
   A reserved attempt counts even if the run then fails, so a crash cannot be retried silently. **[SIDE EFFECT]** the two create-only
   objects per attempt; the team's confirmation of the frozen protocol is the approval.
4. **Exactly one held-out read per attempt**, through `read_split(..., final_evaluation=True)`; the local access log must grow by exactly
   one line, and the record keeps that line.
5. **No configuration after access:** the command takes no option that changes what is computed; everything comes from the frozen files.
6. **Run record** (ledger and `--out`): protocol id and sha256, the protocol's commit and time, the evaluated commit, candidate artifacts
   and label sha256, attempt number and approved reruns used, access-log lines before and after, counts (section 6), metrics, start and
   end times.
7. **Report:** `docs/experiments/ms4-heldout.md` (M4-02.9): every attempt, every candidate and baseline, counts, metrics with intervals,
   the disclosures, exact commands and provenance.

## 8. LLM outcome baseline (M4-02.8)

- gpt-oss-120b is the only LLM baseline (ADR-0015; gpt-oss-20b withdrawn and never scored). Eligibility by documented pretraining cutoff
  (ADR-0013): June 2024, so every held-out outcome (public from 2025) is eligible.
- The early held-out score (ADR-0015, 2026-10-19, the 50 companies) is reused as it is: its response files
  (`docs/evidence/ms2/llm_heldout/responses/gpt-oss-120b/`) go under `llm/` in the frozen candidate's directory, pinned by sha256, and
  are scored inside that candidate's one attempt on the frozen label run's claims (a response to a later mention counts for its claim). The same frozen setup (commit, `config/llm.yaml`,
  prompt hash, serving stack) is rerun only on held-out claims it did not score, which includes the held-out claims of the 300 added
  companies (ADR-0020, ADR-0015 condition 6). **[SIDE EFFECT]** Vertex AI calls: a cost estimate is recorded before the run and the run
  stays within the MS4 LLM cap of ADR-0039.
- **Rerun done 2026-11-24, before the freeze** (`docs/evidence/ms4/llm_rerun/`): one logged held-out read for its input (revenue
  `level` and `yoy_pct` rows of the frozen label run); 554 claims, 171 answered by the early run (same prompt hash, reused), 383 asked:
  381 valid, 2 without a JSON answer, kept; about USD 0.19 (estimate USD 0.18). A0's `llm/` holds all 557 responses (553 valid). No
  response is scored outside A0's attempt.
- Prompts use structured claim fields and t0 history only; no outcome label is sent to the provider. Comparisons with the predictor use
  the common claim set, and the full-set LLM numbers are shown separately.

## 9. Preprocessing and resolver checks (M4-02.4, M4-02.9)

Automated only (team decision 2026-11-12: no human checks in the data part), so no number is called accuracy:
- **Extraction** on the held-out documents (8-K releases and 10-K/10-Q MD&A from 2025): schema validity, quote grounding and
  verifier-call counts, by source type. Nothing here becomes a few-shot example or triggers retuning.
- **Resolver:** offline rule tests, a byte-identical rerun of the frozen label run, verdict counts by tier, reason and `verdict_source`.
- Both are reported as preprocessing evidence, separate from the outcome model's numbers.

## 10. Trading-test pre-registration (M4-04.3)

D12 is "go" (ADR-0031). Registered here before held-out probabilities are joined to returns; a variant added later is appended to this
list before it runs and never replaces one. Only claims issued from 2025-01-01 are evidence rows.

- **Probability:** p(fulfilled) of the frozen candidate at the claim's t0 (information up to t0 only).
- **Resolving release:** the company's first earnings release 8-K (Item 2.02, or an earnings 8-K of the release scan, ADR-0018) that
  reports the target period and was accepted after t0; if none is found, the filing that first reported the realized fact
  (`fact_accession`). Event time = its EDGAR acceptance time. Events without either are counted and excluded.
- **Day 0:** the first trading session (NYSE calendar, US/Eastern) that opens after the acceptance time.
- **Test 1, reaction at resolution:** CAR over days [0, +2]; abnormal return = return minus the Fama-French 3-factor expected return with
  betas estimated on days [-250, -30] (at least 120 returns, else market-adjusted, counted). Regression CAR = a + b p + c'Z + e with
  Z = claim kind, guidance range width, log of the last first-reported quarterly revenue, and the company's track-record mean surprise
  (all known at t0); standard errors clustered by company; b with its 95% interval, two-sided.
- **Test 2, long-short portfolio:** for each claim, enter at the close of the first trading session that opens after the guidance
  filing's acceptance time (strictly after t0); exit at the close of day +2 of its resolving release. Tercile breakpoints of p are fixed
  from the frozen candidate's development predictions (rolling folds), not from held-out p. Long the top tercile, short the bottom,
  equal-weighted, daily calendar-time returns (an empty leg holds cash). Alpha from daily long-short returns on FF3 plus momentum, Newey-West
  standard errors with 5 lags; turnover; returns gross and net of a flat 10 bps per side.
- **Variants (all reported):** V1 the primary specification above; V2 Test 1 with market-adjusted returns; V3 Test 2 net of 25 bps per
  side; V4 Test 2 alpha on FF5 plus momentum.
- **V5, each scored family on its own (appended 2026-11-29, before any return was joined to a row; the owner's decision "这五类的结果
  也要算 分别记录就好了"; M4-04.9).** It adds to V1 to V4 and replaces none. Test 1 and Test 2 run once per family of M4-15 (revenue,
  gross margin, capex, non-GAAP, directional, non-numeric) and are reported per family with n; no number pools families.
  - *Probability:* p(fulfilled) of M4-15's kept model, the unified TabPFN 3.5 model with one Platt map (`unified_tpfn35_platt`,
    ADR-0043 as amended on 2026-11-24). Development claims: its rolling-fold probability (`p_families` of the event table). Claims
    issued from 2025-01-01: the probability the served bundle `m415_bundle_20261124_r1` gives the claim at t0. Revenue under V5 is
    therefore another probability than under V1, on M4-15's revenue claims.
  - *Resolving release:* for the five families with a target period, the rule above; a non-GAAP claim without an earnings 8-K takes
    the release M4-12 read, and capex is dated by the earnings release although its fact is often first in the 10-Q or 10-K. For a
    non-numeric claim, the evidence its verdict cites: the acceptance time of that SEC filing, or, for a web page or a filing the
    processed run does not hold, its date (day 0 is that date when it is a session, else the next session). That event is found by
    the reader that set the verdict; it is disclosed with the family's result.
  - *Test 1:* as V1, with Z = the log of the last first-reported quarterly revenue (the one control that exists for every family).
  - *Test 2:* as V1, with the tercile breakpoints of that family's development probabilities.
  - *Reading:* six families and two tests give twelve intervals, reported unadjusted; by chance alone about one in twenty excludes
    zero.
  - *Evidence rows:* only claims issued from 2025-01-01. For the families other than revenue under V1 they need a held-out read that
    ADR-0043 item 8 reserves (its own freeze and a team decision). Until that read, V5 has development results only, and a
    development result is never evidence.
- **Delistings:** a delisting return is used when a company delists inside a holding window; events whose window has no price data are
  counted by reason, never dropped silently.
- **Data source (M4-04.2, ADR-0003 proposed):** CRSP daily returns, security info and delistings via WRDS in `raw/crsp/` (layer
  `market-v0.2/2026-10-30`, all 350 companies, daily data to 2026-06-30; confirmed on 2026-11-18 as the delivered price data) and the
  Ken French daily FF3, FF5 and momentum factors in `raw/kenfrench/factors-daily/2026-10-09/` (to 2026-08-31). An event whose window
  runs past the last date of a source it needs is counted as uncovered, so resolving releases after 2026-06-30 have no prices with
  these snapshots. A newer snapshot stored before M4-04.4 builds the event table is used, and the run records the layer versions; a
  snapshot stored after the first trading run gives a second run reported next to the first, never a replacement. Third-party prices
  are never committed or published; only derived statistics are.
- **Reading the result:** with on the order of 100-190 events only a large effect is detectable; the write-up opens with the interval and
  n, and a null result is a finding (`docs/experiments/ms4-trading.md`, M4-04.8).

## 11. Disclosures (printed with every reported number)

- Not investment advice; a miss is not an accusation of bad faith.
- Held-out claims and verdicts are public in the app (ADR-0025); predictions for them were withheld until this evaluation.
- A1, B2 and gpt-oss-120b were scored on held-out claims before this protocol (section 2).
- LLM: eligibility rests on the provider's documented pretraining cutoff only; post-training data dates are not published and no
  knowledge probe was run, so knowledge of later outcomes cannot be ruled out (ADR-0013).
- Extraction and verdicts are reported by automated checks only; no accuracy figure exists for them.

## 12. Filled at the freeze (2026-11-24)

Each item is a field in `src/eval/config/ms4_heldout.yaml`; `python -m src.eval.heldout check --protocol src/eval/config/ms4_heldout.yaml`
says whether the file is ready.

| Field | Value | Comes from |
|---|---|---|
| `code.commit` | `bba1dea` (merge of PR #220) | the frozen code: every scorer (`candidates.py`, `dynamic_scorers.py`) and `src/predict` as the candidates were built |
| `labels.label_run_id`, `labels.sha256` | `labels_20261123_r2`, `13661d96...` | M4-01 decision D-1 and the label file |
| `outcome_cutoff` | 2026-10-29 | section 3, from `proc_20261122_r1` |
| `claims.withdrawn_in_value_metrics` | `true` | M4-01 decision D-2 as changed on 2026-11-21 |
| `candidates` | `a0`, `b2`, `analyst` | M4-01.6, below |
| `status`, `frozen_at` | `frozen`, 2026-11-24 | this freeze |

| Candidate | Kind | Directory (every file pinned by sha256) | Runs on |
|---|---|---|---|
| `a0` | `quantile_model` | `run.json` and `model/` of `m401_A0_frozen_20261123_r1` (the frozen group A candidate is A0, so no `reference/`); `llm/` = the 557 responses of `docs/evidence/ms4/llm_rerun/responses/gpt-oss-120b/` (section 8); 580 files | juyuanjuyuan's machine (public data) |
| `b2` | `dynamic_model` | `b2/` (`m401r2_freeze_B2`, licensed, local) and `b2p/` (`m401_B2p_frozen_20261123_r1`); `inputs` pin the processed tables no training run recorded, the I/B/E/S held-out pull and links, and the CRSP files | longtimenos' machine (I/B/E/S, CRSP) |
| `analyst` | `analyst_benchmark` | as `b2`, plus `consensus/` (`m401r2_freeze_cons`, licensed, local) | longtimenos' machine |

The hashes and inputs of `b2` and `analyst` are those of their preflight records (`docs/evidence/ms4/dynamic_scorers/preflight_*.json`,
PR #221); `a0`'s preflight passed on 2026-11-24 with the frozen file's values (`docs/evidence/ms4/heldout_freeze/`). The trading test
(section 10) is not a candidate here and follows its own data rule. From the freeze commit until every run is done, no change to
`src/eval`, `src/predict` or `src/resolve/split.py`: `heldout.py` refuses a run on a commit where they differ from `code.commit`.

## 13. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-11-18 | juyuanjuyuan (agent session) | First version (draft), before any MS4 held-out read | M4-02.1, M4-04.3 |
| 2026-11-18 | juyuanjuyuan (agent session) | Section 10 data source: the stored CRSP and factor snapshots with their end dates, and the rule for a newer snapshot | The owner confirmed the CRSP upload of 2026-10-30 is the delivered price data; no request is pending |
| 2026-11-19 | juyuanjuyuan (agent session) | Sections 2, 3, 7, 8, 12: B2 is the development base rate of the final fold (as M4-01 and the product, not per claim kind); D-2 recorded as `claims.withdrawn_in_value_metrics`; claims that cannot be built are excluded and listed; the scorer preflight runs before the reservation; the early LLM responses are scored inside the frozen candidate's attempt | M4-02.6/.7/.8 scorers built (PR #178), still before any MS4 held-out read; "per claim kind" disagreed with the M4-01 protocol and `predictor.py` |
| 2026-11-24 | longtimenos (agent session; juyuanjuyuan's request, longtimenos' assignment) | Section 12: the B2 and analyst-benchmark scorers are built (PR #221); the open list loses them and ADR-0041 | Both must be on `main` before the freeze commit, because `src/eval` and `src/predict` are frozen paths |
| 2026-11-24 | juyuanjuyuan (agent session) | Sections 2, 3, 5, 12: D-1 `labels_20261123_r2` with its sha256; D-2 as changed (`withdrawn_in_value_metrics: true`); rows and metrics of B2, B2p and the analyst benchmark as PR #221 scores them; the group A track-record history, B2 and B4 follow the model's withdrawn handling | The M4-01 decisions as they stood on 2026-11-23 (`docs/experiments/ms4-predictor-protocol.md` section 10), still before any MS4 held-out read; the group A scorer had built the history with withdrawn claims left out although A0 was trained with them (`reported_value`) |
| 2026-11-24 | juyuanjuyuan (agent session) | Frozen: status line, sections 3 (cut-off 2026-10-29), 8 (the M4-02.8 rerun done), 12 (every freeze field and the three candidates) | M4-02.1; the LLM rerun of ADR-0015 condition 6 ran first because its responses are pinned in A0's directory |
| 2026-11-29 | juyuanjuyuan (owner; agent session) | Section 10: variant V5 appended (Test 1 and Test 2 per family of M4-15, on the probability of M4-15's kept model); V1 to V4 unchanged | The owner's decision of 2026-11-29 that the results of the other five families count and are recorded separately; appended before `src/eval/trading_tests.py` existed, so before any return was joined to a row. Its held-out run waits for ADR-0043 item 8 |
