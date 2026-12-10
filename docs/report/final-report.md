# Claim Ledger: final report (M5-05.6)

Short by design (MS5 split of 2026-12-06): each section states the result and links to the report that holds the detail. Every number
here has an Id in [`numbers.md`](numbers.md) (for example `[H3]`), where its interval, n, source file and commit are. Figures:
[`figures/`](figures/README.md).

**Not investment advice. A company missing its guidance is not an accusation of bad faith.**

## Abstract
Claim Ledger reads the forward-looking statements in SEC filings of 350 Nasdaq companies `[D1]`, turns each into a claim that can be
checked, checks it against what the company later reported, and predicts open claims with an uncertainty range. On held-out claims
issued in 2025-2026, the outcome model predicts the reported revenue better than the company's own guidance midpoint `[H3]` and its
80% range covers 0.78 of outcomes `[H5]`; on 44 claims whose outcomes arrived after that test `[P2]`, its error is again lower `[P3]`
and its range covers 0.91 `[P5]`. Its probability that a guidance is met is **not** better than the base rate at the claim date `[H8]`
`[P6]`. The served dynamic model beats the base rate from 90 days before the release on `[H12]`-`[H14]`, but not the analysts' consensus
`[H15]`; on the 44 later claims it beats the base rate at 90 days `[P9]` and shows no detectable difference at 30 and 7 days `[P10]`
`[P11]`. A registered trading test finds no effect on returns either way `[T1]` `[T3]`. These null results are
part of the result.

## 1. Problem and data
- **Question.** When a company guides (for example "revenue of USD 2.1-2.2 billion next quarter"), did it deliver, and how likely is an
  open guidance to be met?
- **Universe.** The 50 largest Nasdaq companies at 2015-12-31 and 300 more drawn by a fixed rule, delisted ones kept (ADR-0020) `[D1]`;
  everything keyed by CIK; `t0` is EDGAR's acceptance time.
- **Pipeline.** ingest (SEC EDGAR, create-only) -> process -> extract (few-shot LLM, preprocessing only, ADR-0011) -> resolve (first-
  reported XBRL facts first, then the company's own filings; ADR-0032) -> predict -> API and web app on GKE. Map: `docs/architecture.md`.
- **Split.** Development: claims issued before 2025-01-01. Held-out: issued from 2025-01-01, read only through the logged final
  evaluation (`src/resolve/split.py`). The held-out test of M4-02 used outcomes public by 2026-10-29; the prospective set adds those
  first reported from 2026-10-30 to 2026-12-06, under the cut-off label run `[D2]` of the weekly cloud run of 2026-12-07 (ADR-0036).
- **Caveats** (`docs/STATUS.md`): nine CIKs whose SEC `published_at` was Eastern time labelled UTC (fixed by reading the acceptance
  time, ADR-0019); earnings 8-Ks filed under items other than 2.02 were backfilled (ADR-0018); XBRL concepts that change break a series,
  and then the verdict is `indeterminate` (no imputation).

## 2. Methods
- **Extraction** is preprocessing, not a learned task: frozen prompts, examples and schema (`ext_doc_v1`), with schema, quote-grounding
  and verifier checks; no accuracy is claimed (team decision 2026-11-12: no human checks). On the inputs of the frozen label run, every
  record passes the schema `[E2]` `[E6]`, and all but one quote per period are found in the filing `[E3]` `[E7]`, out of `[E1]`
  development and `[E5]` held-out-period records. The verifier call added `[E4]` and `[E8]` of them (`docs/experiments/ms4-heldout.md`
  section 10).
- **Resolution** turns a claim into one of fulfilled, not fulfilled, withdrawn, indeterminate, each with its source (`docs/experiments/
  ms3-resolver-counts.md`).
- **Outcome models** (the only trained task): A0, a quantile LightGBM at t0 for the reported value and P(fulfilled) (M4-01); B2p, a
  dynamic TabPFN model that updates the probability as later filings arrive (M4-11); the family bundle for capex, gross margin and
  direction (M4-15). Baselines: always fulfilled (B1), the development base rate (B2 / B0), the guidance midpoint (B3), the prior
  surprise (B4), gpt-oss-120b zero-shot (ADR-0015), and the analysts' consensus (ADR-0041).
- **Retraining** (M5-03): a Vertex AI pipeline retrains A0 on new data, and a gate with thresholds fixed before the first run (ADR-0047)
  promotes a model only if it is not worse than the current one on development folds.
- **Model cards** ([`model_cards/`](model_cards/)), one per served model: [A0](model_cards/A0.md) (the refit the API serves, written by
  the training pipeline), [B2p](model_cards/B2p.md), [the family bundle](model_cards/families.md), and [the two models on licensed
  data](model_cards/licensed.md) (consensus-only and B2, probabilities only).

## 3. Results
### 3.1 Held-out test (M4-02, frozen protocol, one attempt per candidate; `docs/experiments/ms4-heldout.md`)
- Value: A0's error is lower than the guidance midpoint's `[H3]` and the prior surprise's `[H4]`; gpt-oss-120b is worse than A0 `[H9]`.
- Interval: coverage 0.78 against the target 0.80 `[H5]`; by issue year `[H5a]` `[H5b]` (figure `coverage.png`).
- Probability at t0: A0 is worse than the base rate `[H6]`-`[H8]`; it is under-confident (figure `reliability.png`).
- Dynamic probability: B2p beats the base rate from 90 days before the release on `[H12]`-`[H14]`, not at t0 `[H11]` (figure
  `dynamic_vs_base_rate.png`). Against the analysts' consensus at 30 days, no model is better `[H15]` `[H16]`.
- Families (M4-15): pooled no better than the base rate `[F1]`; capex better `[F4]`; revenue not `[F2]`.

### 3.2 Prospective set (MS5, frozen protocol `docs/experiments/ms5-final-protocol.md`; `docs/experiments/ms5-prospective.md`)
One attempt per candidate on 2026-12-09, all on the same 122-row window `[P1]`; tables in `docs/experiments/ms5-prospective.md`.
- Value: on 44 revenue claims `[P2]`, A0's error is lower than the guidance midpoint's `[P3]` and the prior surprise's `[P4]`; the 80%
  interval covers 0.91 `[P5]` (figure `coverage.png`). The LLM baseline answered none of these claims `[P7]`.
- Probability at t0: A0 is worse than the base rate `[P6]`, as in M4-02.
- Dynamic probability: B2p beats the base rate at 90 days `[P9]`; at t0, 30 and 7 days there is no detectable difference `[P8]` `[P10]`
  `[P11]`. No prospective claim has an analysts' consensus at 30 days `[P12]` (the I/B/E/S pull ends on 2026-08-20), so the consensus
  comparison has no sample.
- Families: pooled no better than the base rate `[P13]`; revenue worse `[P19]`; the other families are below 30 claims `[P14]`-`[P18]`.
- Pooled with M4-02 (labelled POOLED, never instead of either part; disjoint claims): A0 against B3 `[Q2]`, coverage `[Q4]`, A0 against
  the base rate `[Q5]`; B2p against B0 at t0 `[Q6]` and at 90, 30 and 7 days `[Q7]`-`[Q9]`. Pooled numbers are dominated by M4-02's
  561 claims `[Q1]`.

### 3.3 Selection bias (M4-03 on development, M5-05.4 on held-out; `docs/experiments/ms5-selection.md`)
Specific guidance is met more often than vague guidance `[S6]`-`[S8]` (figure `ladder.png`), and specific claims are scored more often.
Reweighting by what we observe barely moves the rate: naive `[S3]`, IPW `[S4]`. Without assumptions the rate over all claims is only
bounded `[S5]`. The development rows did not change through the cut-off label run, so this result stands.
On the held-out claims (one attempt, protocol `ms5_selection_v1`) the result repeats: naive `[S12]`, IPW `[S13]`. IPW cannot help
there, because almost every checkable claim has an outcome. The gap is the claims this method cannot verify `[S11]`, mostly
non-GAAP, and only the bounds speak to them `[S14]`.

### 3.4 Trading test (M4-04, owner juyuanjuyuan; go by ADR-0031; `docs/experiments/ms4-trading.md`)
Does the probability that a revenue guidance is met, known at the claim date, add information beyond prices? Two tests were
registered before any probability was joined to a return (protocol `docs/experiments/ms4-heldout-protocol.md` section 10). Each
variant ran once on its held-out rows. Prices come from CRSP (licensed), so only these statistics are reported.
- Test 1, the 3-day abnormal return at the release that resolves the claim: +1.03 points per 0.1 of probability `[T1]`, from 550
  claims; with market-adjusted returns (V2) `[T2]`.
- Test 2, long the top third of probabilities and short the bottom third: alpha before costs `[T3]`; net of 10 bps `[T4]` and 25 bps
  (V3) `[T5]`; on FF5 plus momentum (V4) `[T6]` `[T7]`.
- V5 and V6, M4-15's probability on 928 held-out claims of four families `[T8]`: the Test 1 slope is negative pooled `[T9]` `[T10]`.
  None of the 12 intervals excludes zero `[T11]`.
- **A null result.** No interval excludes zero, and with the two probabilities the slopes have opposite signs. The sample (20 months,
  96 companies) can detect only large effects, as the protocol said in advance. This is not evidence that the probability predicts
  returns, nor that it does not.

## 4. Limitations
- Small samples: the prospective set has 44 revenue claims `[P2]` and only 2 misses; most of its cells are below the minimum of 30.
- Probabilities at the claim date carry little information beyond the base rate; the product shows them with n and an interval.
- LLM baselines may have seen outcomes before their documented cutoff could rule it out (ADR-0013); no knowledge probe was run.
- Licensed I/B/E/S and CRSP data feed B2 and the consensus model; only Brier scores are reported, never a consensus value or price.
- Wording rules (AGENTS.md section 5): no single company-level score; every rate is shown per company, metric family and horizon with
  n, an interval and the peer base rate; not investment advice, and a miss is not an accusation of bad faith.

## 5. Costs
No figure here comes from the GCP billing console. Each amount is the one a document recorded at the time. The ledger
[`costs.csv`](costs.csv) names that file, and `build_numbers.py` checks that the amount is in it.

| What | Ids | Basis |
|---|---|---|
| LLM extraction of the D25, returned and new filings (Claude Code) | `[C1]`-`[C9]` | list price |
| LLM verdicts for non-GAAP and non-numeric claims (M4-12, M4-13) | `[C10]` `[C11]` | list price |
| **All LLM items** | `[C20]` | list price |
| gpt-oss-120b baseline on Vertex AI; Vertex AI training (MS3) | `[C12]`-`[C14]` | estimate, billed to the project |
| GCP VMs for the TabPFN, data and weekly-run test runs | `[C15]`-`[C18]` | estimate, billed to the project |
| GKE from 2026-12-08 to the teardown on 12-16 | `[C19]` | estimate, billed to the project |
| **All GCP items** | `[C21]` | estimate, billed to the project |

- **The LLM amounts are Claude Code's list prices.** The calls ran on team members' Claude subscriptions, so they used plan quota and
  were not billed to the project (`docs/experiments/m4-13-non-numeric-full.md`, "Cost").
- **Left out:** the MS2 extraction `ext_doc_v1` (no total recorded; per-shard amounts in ADR-0017), pilots and small reruns, the
  M4-10 explanations and the M5-03 retraining (no amount recorded), and running costs that are rates rather than totals (Artifact
  Registry storage, Secret Manager; `docs/deployment.md` section 13). Cloud Run costs nothing when idle.
- **Caps:** D5 (ADR-0039) caps LLM calls billed to the project; D10 caps Vertex AI (ADR-0026), MS4 training jobs (ADR-0039) and GKE
  (`docs/deployment.md`); ADR-0017 caps each weekly run. The VMs ran under round caps the owner set in the work log
  (`docs/worklog/longtimenos/1124.md` to `1126.md`), outside ADR-0039's line for MS4 training jobs; no ADR records them.

## 6. Reproduction
Commands and run ids: `docs/experiments/ms4-heldout.md` section 12, `docs/experiments/ms5-final-protocol.md` section 6, and
`docs/runbooks/incremental-update.md`. `python3 docs/report/build_numbers.py --check` confirms `numbers.md` against the run records.
