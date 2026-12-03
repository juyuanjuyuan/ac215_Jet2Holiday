---
title: Trading-strategy test - does the predicted probability add information beyond prices (go / no-go)
plan_id: M4-04
milestone: 4
stage: eval
status: done
owner: juyuanjuyuan
reviewers: []
internal_due: 2026-11-28
depends_on: [M4-02, M4-15]
course_reqs: []
proposal_refs: ["detailed proposal: Trading-strategy test (Test 1 reaction at resolution, Test 2 long-short portfolio) - core, MS4", "team proposal: Objective 6 and also an Extension Goal"]
created: 2026-10-08
updated: 2026-11-30
---

# M4-04 Trading-strategy test (decision D12: go, ADR-0031)

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

D12 is "go" (ADR-0031, team, 2026-11-12): answer, with intervals and without overselling, whether the model's point-in-time probability that revenue guidance is met predicts (1) the abnormal return around the resolving earnings release, and (2) the return of a long-short portfolio, beyond firm characteristics and standard factors. A null result is a finding.

## Requirement trace

- Project (no course item): team extension and stretch with a go / no-go (D12); it adds a data source, which is ask-first. The proposals disagree: core objective (detailed) vs extension goal (team). D12 was decided "go" by the team on 2026-11-12 (ADR-0031).
- Detailed proposal rules: entry no earlier than the trading day after the filing's acceptance time; probabilities strictly point-in-time; only claims issued from 2025 count as out-of-sample evidence; every strategy variant tried is reported; costs and factor-adjusted alpha reported; confidence intervals because the number of events is small.
- AGENTS.md section 6 item 1: adding a data source (prices, factors) is ask-first (the licensing item was removed by PR #145).

## Current state (as of 2026-11-30)

- **Data, all in the bucket** (longtimenos decided on 2026-11-24 that juyuanjuyuan runs the test from there; checked there on 2026-11-28):
  - CRSP daily returns, security info and delistings for all 350 companies, 2015-01-02 to 2026-09-30 (`raw/crsp/`, layer
    `market-v0.2/2026-11-18`; WRDS `crsp_q_stock`, updated quarterly; it ended on 2026-09-30 at that refresh). Licensed: never committed or published.
  - Ken French daily FF3, FF5 2x3 and momentum factors to 2026-09-30 (`raw/kenfrench/factors-daily/2026-11-24/`, layer
    `market-v0.2/2026-11-24`).
  - So an event window that ends after 2026-09-30 has no prices or factors, and is counted as uncovered (protocol section 10).
- **Pre-registration:** section 10 of `docs/experiments/ms4-heldout-protocol.md`, frozen with the protocol on 2026-11-24 (M4-04.3). Its
  data line names the earlier snapshots; by its own rule the newer ones, stored before M4-04.4 built the event table, are used, and the
  table's manifest records them. The protocol document cannot change any more (its sha256 is in the held-out run records), so what
  section 10 calls "appended to this list" is appended in `docs/experiments/ms4-trading-addendum.md`: variants V5 (each family of M4-15
  on its own, 2026-11-29) and V6 (all families in one test, section 3), the table of how each open point of section 10 is implemented,
  and how the held-out rows of V5 and V6 are built (section 5).
- **Event table (M4-04.4, M4-04.9):** `docs/evidence/ms4/trading/events.parquet`, built by `src/eval/trading_events.py`. One row per
  claim, 18,720 rows in one table:
  - **The rows of the registered tests** (`p` is set; revenue, the frozen A0 run): 2,607 development claims (issued 2019 to 2024,
    rolling-fold probabilities), for writing and testing Test 1 and Test 2 and never evidence, and the 561 held-out claims. Held-out:
    559 have an event (2 have no resolving release), 550 are covered by prices and factors (272 company x event days, 96 companies),
    9 end after 2026-09-30. Tercile breakpoints of Test 2 from the development probabilities: 0.742167 and 0.8482.
  - **The development claims of every scored family** (M4-04.9; the claims of M4-15's table issued 2019 to 2024): 18,159 claims of
    300 companies (revenue 2,648, gross margin 268, capex 1,104, non-GAAP 4,542, directional 320, non-numeric 9,277); 18,149 have an
    event (4,935 company x event days) and 17,939 are covered for Test 1. A claim with a target period follows section 10's rule; a
    non-numeric claim is dated by the evidence its verdict cites, a rule that is not in section 10. Each has `p_families`, the
    rolling-fold probability of M4-15's kept model (`unified_tpfn35_platt`; from `gs://claimledger/runs/m415/m415_unified_20261124_b/`,
    sha256 checked against M4-15's run record). Its pooled terciles are 0.703506 and 0.820027; they mostly sort by family.
  - **Calibration of `p_families` (stated 2026-11-29):** M4-15's file holds four calibrations of the unified TabPFN 3.5 model (raw;
    `platt`, one Platt map; `fint`, a family intercept; `fplatt`, a Platt map per family). M4-04 reads `platt`
    (`p_uni_tpfn35_platt`) and makes no choice of its own: it is the variant M4-15's rule kept (the lowest claim-weighted
    development Brier, 0.172181; M4-15.10, 2026-11-24) and the one the served bundle `m415_bundle_20261124_r1` is fitted with, and
    it was fixed in the code before any return was joined. The choice is not neutral: a Platt map keeps the order of the raw
    probabilities inside a fold and not across folds, so 86 % of the claims are in the same pooled tercile under raw and `platt`,
    68 % under `fint`, 67 % under `fplatt` (`docs/evidence/ms4/trading/calibrations.txt`). A result on another calibration is
    another variant: appended in the addendum before it runs, reported next to this one, never in its place.
  - **The held-out claims of the other families (M4-04.9 (c), 2026-11-30):** the table V5 and V6 ran on is
    `docs/evidence/ms4/trading/families_heldout/`. It holds every row above unchanged, plus the 928 held-out claims M4-15's served
    bundle scored in its one held-out evaluation (PR #261; ADR-0043 item 8):
    - Revenue 585, of which 561 are A0's and gain `p_families`; gross margin 71; capex 216; directional 56.
    - Each has the bundle's probability at t0. Non-GAAP and non-numeric have no held-out verdict and so no row.
    - Their predicates come from one logged read of the label run (predicate columns only; access log 4 to 5 lines).
    - 924 have an event and 910 are covered for Test 1.
- **Test 1 and Test 2 (M4-04.5, .6; `src/eval/trading_tests.py`): the held-out result of V1 to V4**, run once on 2026-11-29 on the
  561 held-out revenue claims (`docs/evidence/ms4/trading/tests/`, with the tables and their reading):
  - Test 1: a probability higher by 0.1 goes with a three-day abnormal return higher by 1.03 points, 95% interval -0.36 to +2.42
    (550 claims, 272 events, 96 companies); market-adjusted (V2) 1.03, -0.41 to +2.47.
  - Test 2: alpha +19.6% a year before costs, 95% interval -7.1% to +46.3% (417 days); net of 10 bps +16.8%; net of 25 bps (V3)
    +12.7%; on FF5 plus momentum (V4) +16.0%.
  - **No interval excludes zero.** Both estimates are positive and neither can be told from zero: with 272 events and 20 months
    only a large effect could show (the expected precision was written down before the run).
- **V5 on development rows** (each family on its own; not evidence): one of twelve intervals excludes zero (non-GAAP, Test 1,
  negative).
- **Write-up (M4-04.8):** `docs/experiments/ms4-trading.md`. It opens with the intervals and n, reports every variant, and says
  what the sample could detect: with a probability of 80%, only a slope of about 2.0 points per 0.1 of p (Test 1) and an alpha of
  about 38% a year (Test 2). Three figures (the third, V5 and V6 on held-out rows, since M4-04.9 (c)), drawn from the result files only.
- **V6 on development rows** (all six families in one test, appended 2026-11-29 after V5's results were seen; not evidence):
  Test 1 on 17,939 claims gives -0.16 points per 0.1 of p (-0.33 to +0.01) with one sort and -0.24 (-0.47 to -0.01) within
  family; Test 2 gives +1.6% and +3.1% a year with intervals of about 15 points either side. Pooling makes Test 1 a little
  more precise than the best single family and does not help Test 2.
- **V5 and V6 on held-out rows (M4-04.9 (c)), run once on 2026-11-30:** four families, 910 claims in Test 1
  (`docs/evidence/ms4/trading/tests/results_heldout_families.json`; report section 9). How the rows were built is in addendum
  section 5, written before the run and corrected after an independent review.
  - **No interval of the twelve excludes zero.**
  - Every Test 1 slope is negative: revenue -0.92 points per 0.1 of p, gross margin -1.86, capex -1.05, directional -2.07. The
    four together give -0.45 (-0.94 to +0.03) with one sort and -1.12 (-2.37 to +0.14) within family.
  - Test 2's alphas run from -8.1% to +22.2% a year, with wide intervals.
  - 561 revenue claims have both probabilities (correlation 0.48). V1 gives +1.03 on the 550 of them with prices; V5 gives -0.92
    on 574 claims, those 550 and 24 without A0's probability.
- **Exploration (M4-04.10), done 2026-11-30:** on the owner's request of 2026-11-30, strategies that combine the probabilities of
  one t0, and the owner's result-day hypothesis, were searched on development rows and the survivor confirmed once on outcomes of
  2023 and 2024 the search could not see (`docs/experiments/ms4-trading-exploration.md`, written before any run). It is not a
  variant and never evidence; the addendum's section 4 says so. Three rounds, 30 families, 138 strategy files: no regression or
  combination of the probabilities of one t0 reached |t| 2. The one strategy that entered the corrected family (the verdict minus
  the family base rate on the non-headline families, against the 20 sessions after the verdict, t -3.17 in the search) did not replicate (t -0.20). The owner's
  regression gave t +0.02 in the confirmation; the result-day hypothesis has the predicted sign twice (t -1.14, -1.19) and is not
  significant. Nothing is proposed for the addendum or the held-out read.
- **Next:** nothing is open in this plan. A second run on later prices, as section 10 allows, is not planned (report section 10).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-04.1 | Go / no-go note on 2026-11-17: go only if M4-01 outcome experiments and candidate freeze are on schedule, M4-02's protocol is committed, a price source with acceptable terms is identified, and an owner has 4 working days. Default if any is missing: no-go, and the roadmap row is marked `dropped` with the reason | decision in the roadmap register + ADR | none | done 2026-11-12: the team decided go (ADR-0031) |
| M4-04.2 | Data source decision (ask first): factors from the free Ken French data library; daily returns from a source whose terms allow our use, or a licensed source the university provides. The result must not republish third-party price data; publish derived statistics only. Record source, license, access date, version | `docs/decisions/ADR-NNNN-price-data.md` | download of third-party data (state size and source before downloading) | done 2026-11-24: [ADR-0003](../../decisions/ADR-0003-market-and-industry-data-sources.md) (accepted 2026-11-12: CRSP via WRDS, Ken French factors); CRSP daily, security-info and delisting files for all 350 companies to 2026-09-30 in `raw/crsp/` (layer `market-v0.2/2026-11-18`) and the daily FF3, FF5 and momentum factors to 2026-09-30 in `raw/kenfrench/factors-daily/2026-11-24/` ([entry](../../worklog/longtimenos/1124.md) "M4-04 market data", PR #225); checked in the bucket on 2026-11-28 ([entry](../../worklog/juyuanjuyuan/1128.md)) |
| M4-04.3 | Pre-register the variants before the held-out probabilities are joined to returns, inside the M4-02.1 protocol: the event window, controls Z, the sort rule (terciles), holding rule, cost model; any later variant is added to the list, not substituted | section in `docs/experiments/ms4-heldout-protocol.md` | none | done 2026-11-24: section 10 of `docs/experiments/ms4-heldout-protocol.md` (events, day 0, Test 1 and 2 specifications, variants V1-V4, delistings), frozen with the protocol ([entry](../../worklog/juyuanjuyuan/1118.md), PR #170; freeze PR #227) |
| M4-04.4 | Event table: for each claim with a probability at t0 and a resolving release (the held-out claims, and the development claims on which Test 1 and Test 2 are written and tested), the acceptance time, the first tradable day after it, the three-day window, the model probability computed with information up to the claim's `t0` only; exchange calendar handled explicitly | `docs/evidence/ms4/trading/events.parquet` and `manifest.json` (derived, no third-party prices stored in git) | none | done 2026-11-28: `src/eval/trading_events.py`, `src/eval/sessions.py`; 2,607 development and 561 held-out claims, held-out 550 covered ([entry](../../worklog/juyuanjuyuan/1128.md), PR #241) |
| M4-04.9 | Event rows for the claims of every scored family (the six families of M4-15: revenue, gross margin, capex, non-GAAP, directional, non-numeric), so that the tests can be written and run beyond revenue: (a) development rows and their events; (b) the rolling-fold probability of M4-15's kept model on them; (c) held-out rows, only after the two decisions below | rows and columns of `docs/evidence/ms4/trading/events.parquet` (`family`, `p_families`); (c) `docs/evidence/ms4/trading/families_heldout/` and `docs/evidence/ms4/trading/tests/results_heldout_families.json` | (c) a held-out read (ask first) | done 2026-11-30: (c) the held-out claims of M4-15's bundle (PR #261; the team's decision of ADR-0043 item 8, the owner's "你看看可以继续") with their predicates from one logged read; V5 and V6 run once on them, no interval of twelve excludes zero ([entry](../../worklog/juyuanjuyuan/1130.md) "M4-04.9 (c)", branch `juyuanjuyuan/eval-m4-04-heldout-families`, PR #269, which also carries PR #252's commits and M4-04.10). Earlier: (a) done, 18,159 development claims, 18,149 with an event; (b) done, `p_families` on all of them from `predictions.parquet` of run `m415_unified_20261124_b` (in the bucket since 2026-11-28, sha256 as in M4-15's run record) ([entry](../../worklog/juyuanjuyuan/1128.md) "M4-04.9", PR #242); which calibration `p_families` is and why, stated 2026-11-29 ([entry](../../worklog/juyuanjuyuan/1129.md), PR #244). The variant is decided and appended (V5, `docs/experiments/ms4-trading-addendum.md`, 2026-11-29) and has run on development rows (`docs/evidence/ms4/trading/tests/`; not evidence). A second variant, V6 (all six families in one test: one sort, and within family), is appended in the addendum's section 3 and has run on development rows too ([entry](../../worklog/juyuanjuyuan/1129.md) "M4-04.9 variant V6", PR #252).  |
| M4-04.5 | Test 1: regress the three-day abnormal return on the probability with controls (guidance direction and size, firm characteristics); company-clustered errors | table | none | done 2026-11-29: `src/eval/trading_tests.py`; held-out (V1): b = +1.03 pp of CAR per 0.1 of p, 95% interval -0.36 to +2.42 (550 claims, 272 events, 96 companies); V2 +1.03 (-0.41 to +2.47). Tables: `docs/evidence/ms4/trading/tests/README.md` ([entry](../../worklog/juyuanjuyuan/1129.md) "M4-04.5, M4-04.6", PR #246) |
| M4-04.6 | Test 2: tercile long-short portfolio at each guidance release held until the resolving release; factor-adjusted alpha, turnover, returns net of transaction costs under a stated cost model; confidence intervals | table + figure | none | done 2026-11-29: same module; held-out alpha (V1, gross) +19.6% a year, 95% interval -7.1% to +46.3% (417 days; 154 long and 241 short positions); net of 10 bps +16.8%; V3 +12.7%; V4 +16.0%. Tables in the same README; the figure is in the write-up (.8) ([entry](../../worklog/juyuanjuyuan/1129.md) "M4-04.5, M4-04.6", PR #246) |
| M4-04.7 | Leakage and timing tests: no feature or probability timestamp after the entry date; entry is strictly after acceptance; claims issued before 2025 are excluded from evidence rows | `tests/eval/test_trading_events.py` (the event table), `tests/eval/test_trading_timing.py` (Test 1 and Test 2) | none | done 2026-11-29: `tests/eval/test_trading_timing.py` (evidence rows are the claims issued from 2025; the first return of a position is after its entry and the entry after acceptance; breakpoints from development rows; controls hold nothing public after t0; no label row of a held-out claim is read) and the event table's rules of PR #241 ([entry](../../worklog/juyuanjuyuan/1129.md) "M4-04.5, M4-04.6", PR #246) |
| M4-04.8 | Write-up with every variant, the null-result interpretation, and the disclaimer: not investment advice | `docs/experiments/ms4-trading.md` | none | done 2026-11-29: the report (the intervals and n first; the registered design, counts, Test 1, Test 2, every variant V1 to V5, what the sample can show, limits, V5 on development rows as not evidence, what is not done, disclosures, provenance); two figures of the estimates with their intervals (`docs/evidence/ms4/trading/tests/figures.py`, from the result files only); `tests/eval/test_trading_report.py` holds the report's tables to the result files. No run was made for it ([entry](../../worklog/juyuanjuyuan/1129.md) "M4-04.8", PR #250) |
| M4-04.10 | Exploration on development rows (not a variant, never evidence): strategies that combine the probabilities that appear at one t0 (a regression on the probabilities of the families present, and other kinds), searched on the claims issued to 2022-12-31 with nothing later than 2022-12-30; the strategies on a committed list run once, in one batch, on what the search could not see (outcomes and sessions of 2023 and 2024); every strategy tried is counted and reported, with a correction over the list | `src/eval/trading_lab.py`, `docs/evidence/ms4/trading/exploration/`, `docs/experiments/ms4-trading-exploration.md` | none (local runs on development rows) | done 2026-11-30: the lab (`src/eval/trading_lab.py`, 64 tests), three rounds of search (171 runs in `docs/evidence/ms4/trading/exploration/trials.jsonl`), one confirmation batch and its opened ledger (`report.md`): nothing replicated; design section 7 has every result. Work log `docs/worklog/juyuanjuyuan/1130.md`; branch `juyuanjuyuan/eval-m4-04-explore`, merged into PR #269 |

## Acceptance

- If go: tables for both tests with n, intervals and the full list of variants; tests pass offline; the data source and license are recorded; no third-party price data is committed.
- If no-go: the ADR records why and what would change the answer; the roadmap and milestone index show the plan as `dropped`.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | A permissible price source exists within the budget | ask the TF / library; D12 note |
| 2 | Resolving releases map cleanly to a trading day (after-hours releases, acceptance time vs filing date) | `t0` rules in `src/process/README.md`; test on 20 events |
| 3 | The probability for each event was computed from information up to its `t0` | the label-store and predictor leakage tests |
| 4 | Enough events remain after requiring an outcome | M4-02.2 manifest |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D12 | go / no-go on 11-17 | no-go unless the conditions in M4-04.1 hold | frees about 4 person-days for M4-06/M4-07 |
| Terciles vs quintiles | terciles | terciles (few events) | proposal says thirds |
| Cost model | flat bps; spread-based | flat, stated | affects net returns |
| The variant of the trading test on every scored family (M4-04.9) | decided | **Decided 2026-11-29 by the owner** ("这五类的结果也要算 分别记录就好了"): variant V5, appended in `docs/experiments/ms4-trading-addendum.md` before any return was joined. Each of the six families on its own, never pooled; the probability of M4-15's kept model (`unified_tpfn35_platt`: rolling folds on development claims, the bundle `m415_bundle_20261124_r1` on claims issued from 2025); the event rules of the development build (a non-numeric claim by the evidence its verdict cites; capex by the earnings release); Test 1 with the size control only; Test 2 with that family's development terciles | V5 has development results (not evidence) and, since 2026-11-30, a held-out result on four families (the row below; report section 9) |
| A variant that puts the families together | decided | **Decided 2026-11-29 by the owner** ("合并一下不同类别的试试"), after V5's development results and the held-out result of V1 to V4 were seen: variant V6, appended in the addendum's section 3 before its code existed. It adds to V5 and replaces nothing. Two forms, both reported: V6a one sort over all the claims; V6b within family (a family indicator in Test 1, each family's own terciles in Test 2), because the pooled terciles mostly sort by family | V6 has development results (Test 1: -0.16 and -0.24 points per 0.1 of p, the second interval excludes zero; Test 2: no gain in precision) and, since 2026-11-30, a held-out result on the four families of the row below (-0.45 and -1.12; no interval excludes zero) |
| An exploration of strategies on development rows (M4-04.10) | decided | **Decided 2026-11-30 by the owner** ("可以尝试用t0出现的多个概率来做线性回归或是更多样的方式来预测 你可以自主继续选择更多样的策略来实验"): a search on development rows with a confirmation period kept back, declared in the addendum's section 4 as not a variant | Its results are never evidence. A strategy from it reaches evidence rows only as a variant appended to the addendum first, and through the held-out read of the row below |
| The held-out read V5 and V6 need: the held-out claims of the six families, scored once by the M4-15 bundle at t0. ADR-0043 item 8: "A one-time held-out evaluation of these models needs its own freeze and a team decision"; AGENTS.md section 6 item 5 | the team decides yes, with a freeze record of the bundle and an ADR; no (V5 stays a development result) | **Decided 2026-11-30 by the team** (relayed by longtimenos): ADR-0043 item 8 amended, the one held-out evaluation of the bundle under protocol `m415_heldout_v1` (PR #261, M4-15.11), naming V5 as a use of its probabilities. V6 uses the same probabilities on the owner's go-ahead ("你看看可以继续") | Done (M4-04.9 (c)): the bundle's held-out claims of four families (non-GAAP and non-numeric have no held-out verdict), their predicates from one logged read by `src/eval/trading_events.py` (on the reader allow-list of `tests/resolve/test_split.py` under ADR-0043), V5 and V6 run once with `trading_tests.py --split heldout --families-only` |

## Risks and fallbacks

- Look-ahead via adjusted prices or survivorship in the price source: the universe includes delisted firms; if the source lacks them, say the test is biased and by how much.
- Reading a noisy t-statistic as an edge: the write-up opens with the interval and the number of events.
- Cut first when time is short (see the milestone index).

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-09 | longtimenos | modify | M4-04.2 started ahead of the D12 go/no-go: data source chosen in ADR-0003 (proposed), factors stored, CRSP pending WRDS. Plan status stays `proposed` (D12 still decides on 2026-11-17); having data does not mean go. |
| 2026-10-14 | longtimenos | follow | CRSP daily prices, security info and delistings for the 50 companies stored in `raw/crsp/` (layer `raw_crsp`, daily to 2026-06-30, `docs/worklog/longtimenos/1014.md`). Plan status unchanged; D12 still decides. |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to juyuanjuyuan by the team's MS4 split of 2026-11-12 (was TBD). D12 decided go (ADR-0031): Goal, requirement trace and M4-04.1 updated. |
| 2026-11-12 | longtimenos (team decisions; agent session) | follow | Requirement trace follows AGENTS.md since PR #145: section 6 item 1 only, no licensing item. Tasks, owner, status, dates and dependencies unchanged. |
| 2026-11-18 | juyuanjuyuan (owner; agent session) | modify | Status `in-progress`: M4-04.3 drafted inside the M4-02 protocol (PR #170); M4-04.2 notes the CRSP end date and the pending data request. Owner, dates and dependencies unchanged. |
| 2026-11-18 | juyuanjuyuan (owner; agent session) | modify | M4-04.2: the CRSP upload of 2026-10-30 is the delivered price data (owner's confirmation), so no data request is pending; prices after 2026-06-30 are open. Status, owner, dates and dependencies unchanged. |
| 2026-11-24 | longtimenos (agent session; data for the M4-04 owner) | follow | Current state rewritten: every input of protocol section 10 is in the bucket (CRSP to 2026-09-30 since 2026-11-18, factors to 2026-09-30 since 2026-11-24), and longtimenos decided that juyuanjuyuan runs the test from there; M4-04.2 row notes it. Tasks, owner, status, dates and dependencies unchanged. |
| 2026-11-28 | juyuanjuyuan (owner; agent session) | modify | M4-04.4 done (PR #241): on the owner's request the event table also holds the development claims, so that Test 1 and Test 2 are written and tested on them; held-out rows stay the only evidence rows. M4-04.2 and .3 set to `done` (ADR-0003 accepted 2026-11-12, the data in the bucket since 2026-11-24, the protocol frozen 2026-11-24); .7 `in-progress`. Current state rewritten. Status, owner, dates and dependencies unchanged. |
| 2026-11-28 | juyuanjuyuan (owner; agent session) | modify | M4-04.9 added, in-progress (PR #242): on the owner's request ("让后面进来的那些claims也进来吧") the event table also holds the development claims of gross margin, capex, non-GAAP, directional and non-numeric (M4-15's table, 18,159 claims with revenue). The 3,168 rows of the first build are unchanged. Not done: their probabilities (M4-15's per-claim predictions are not in shared storage) and any held-out row. Two decisions added for the auditor: the variant to append to section 10, and the held-out read ADR-0043 item 8 reserves for the team. `depends_on` gains M4-15 (index and roadmap rows synced). Status, owner and dates unchanged. |
| 2026-11-28 | juyuanjuyuan (owner; agent session) | follow | M4-04.9 part (b) done (PR #242): longtimenos put the per-claim rolling-fold predictions of run `m415_unified_20261124_b` in the bucket, and the event table now has `p_families` on all 18,159 development claims. Current state, the M4-04.9 row and the variant decision (pooled or within-family terciles) updated. Part (c), status, owner, dates and dependencies unchanged. |
| 2026-11-29 | juyuanjuyuan (owner; agent session) | follow | Calibration of `p_families` stated (PR #244): longtimenos' note with the upload left it to M4-04 ("用哪种校准由你在 M4-04 里说明"). M4-04 reads `p_uni_tpfn35_platt`, the variant M4-15's rule kept and the served bundle is fitted with; a test checks it against M4-15's committed records, and `calibrations.txt` shows how the four calibrations differ in rank and terciles. The table is unchanged. Current state, the M4-04.9 row and the variant decision updated. Status, owner, dates and dependencies unchanged. |
| 2026-11-29 | juyuanjuyuan (owner; agent session) | modify | M4-04.5, .6 and .7 done (PR #246): the owner's "可以跑这两个test了". `src/eval/trading_tests.py` written and tested on development rows, reviewed, then run once on the held-out rows; no interval of V1 to V4 excludes zero. On the owner's decision that the other five families count and are recorded separately, variant V5 is appended (in `docs/experiments/ms4-trading-addendum.md`, because the protocol document's sha256 is pinned by the held-out run records) and run on development rows; its held-out read stays a team decision (ADR-0043 item 8). Current state, the task rows and both decision rows updated. Status (`in-progress`: .8 and .9 (c) open), owner, dates and dependencies unchanged. |
| 2026-11-29 | juyuanjuyuan (owner; agent session) | follow | M4-04.8 done (PR #250): the owner's "写报告". `docs/experiments/ms4-trading.md` is written from the two committed result files, with no new run: the null result of V1 to V4 with its intervals and n, what the sample could detect, the limits, and V5 on development rows as not evidence. Two figures and a test that holds the report to the result files. Current state and the M4-04.6 and .8 rows updated. Status (`in-progress`: only .9 (c) is open, and it waits for the team's decision), owner, dates and dependencies unchanged. |
| 2026-11-29 | juyuanjuyuan (owner; agent session) | modify | Variant V6 added and run on development rows (PR #252): the owner's "合并一下不同类别的试试". The six families of M4-15 in one Test 1 and one Test 2, in two forms (one sort; within family), appended in the addendum's section 3 before its code existed and after V5's results were seen. `results_development.json` gains a block `pooled`; its earlier blocks and the held-out file are unchanged. The report, the results README, Current state, the M4-04.9 row and the decision rows updated. Status (`in-progress`: .9 (c) waits for the team), owner, dates and dependencies unchanged. |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | modify | M4-04.10 added, in-progress: the owner's request to try a regression on the probabilities that appear at one t0 and other strategies. An exploration on development rows, designed before any run (`docs/experiments/ms4-trading-exploration.md`) and declared in the addendum's section 4 as not a variant; no held-out row is read. Plan status stays `in-progress`. |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | modify | M4-04.10 done: three rounds of search (30 families, 138 files), one confirmation batch, the ledger opened once; the one strategy in the corrected family did not replicate and the owner's two questions are nulls (`docs/experiments/ms4-trading-exploration.md` section 7). No variant is added to the addendum. Plan status stays `in-progress` (M4-04.9 is open). |
| 2026-11-30 | juyuanjuyuan (owner; agent session) | modify | M4-04.9 done, and with it the plan (`done`): after the team's held-out read of M4-15's bundle (ADR-0043 item 8, PR #261) and the owner's "你看看可以继续", the held-out claims of four families joined the event table (one logged read of their predicates) and V5 and V6 ran once on them; no interval of twelve excludes zero. Current state, the M4-04.9 row and the three decision rows updated; index and roadmap rows set to `done`. Owner, dates and dependencies unchanged. |
