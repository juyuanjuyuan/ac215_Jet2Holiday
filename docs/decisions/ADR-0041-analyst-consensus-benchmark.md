# ADR-0041: The outcome predictor aims to beat the analysts' consensus, and may use I/B/E/S and CRSP

- Status: accepted 2026-11-23 (proposed 2026-11-17, revised 2026-11-18). It changes AGENTS.md section 5 in the same PR, which
  needs a reviewer other than the author. Addendum of 2026-11-24 accepted 2026-11-27 (juyuanjuyuan reviewed PR #232).
- Date: 2026-11-17
- Raised by: longtimenos, in `docs/worklog/longtimenos/1117.md` ("Beat the analysts' consensus: ADR (proposed) and a development
  comparison with I/B/E/S")
- Decided by: longtimenos, 2026-11-23 (terminal), after asking the team for its views. longtimenos decided on 2026-11-17 that this is
  the goal and that I/B/E/S may be used for this research. On 2026-11-18 longtimenos decided that licensed data may feed every model,
  including the served one (addendum of 2026-11-18).
- Related: AGENTS.md section 5 (baselines, held-out use); D24; ADR-0003 (licensed data); ADR-0015; ADR-0036 (prospective set, D13);
  M4-01, M4-02, M4-11, M5-05

## Context
- **No analyst baseline today.** The outcome predictor's required baselines (AGENTS.md section 5, D24) are the base rate per metric
  family, the zero-shot LLM and, for a text-aware predictor, the structured-feature predictor. Analysts' forecasts are not among them,
  and I/B/E/S is not a project source.
- **The new goal.** longtimenos, 2026-11-17: the project is research, and the goal is to beat the professional analysts' consensus.
- **Evidence so far** (research branch `longtimenos/predict-asof-research`, results sections 4.9 and 5):
  - development: company information adds to the consensus only for full-year claims, 180 and 90 days before the release;
  - one held-out evaluation, 2026-11-06, 30 days before the release, Brier of the dynamic model minus the consensus-only model:
    - single-quarter claims: +0.020 [+0.007, +0.036], the consensus is better;
    - current guidance: +0.017 [+0.006, +0.031], the consensus is better;
    - full-year claims: -0.006 [-0.033, +0.015], tied.
- **Licence.** I/B/E/S comes from WRDS under Harvard's subscription: authorised users only, never redistributed
  (`ingest_outputs/ibes_local/LICENSE_NOTE.txt`). The repository and the API are public.
- **The held-out set is no longer clean for this goal.** It was read for this model family by the research branch (2026-11-04 and
  2026-11-06), so it cannot fairly test a model built to beat the consensus.

## Options
1. Keep the current baselines and report no consensus.
2. **The analysts' consensus as the benchmark, for research only.** The comparison is fixed before it is run and tested on claims
   not yet seen.
3. As option 2, plus licensed features (consensus, CRSP prices) in the served model. The API is public and the licences forbid
   redistributing the data, so the app shows only the model's probability, never a licensed value.

## Decision
**Option 3** (option 2 until 2026-11-18, see the addendum of that date).
1. **Goal.** The outcome predictor (t0 and dynamic) is compared with the analysts' consensus, next to the required baselines, which
   stay. Beating the consensus is the research goal.
2. **Data.**
   - I/B/E/S revenue summary statistics (median estimate, number of analysts, dispersion, revisions), via WRDS under members'
     academic access.
   - Stored in `ingest_outputs/ibes_local/` on that member's machine. Never in git, the bucket, the API or the frontend.
   - Evaluation results in the repository are aggregates only.
   - A model that uses licensed features may be served. The API and the app show only its probability, never a consensus or price
     value (ADR-0003 takes the same view of CRSP: derived statistics only). Before the app shows such a probability, the team
     confirms this reading of the WRDS terms; if it does not hold, the served model is the best one without licensed features.
3. **Point in time.** A snapshot uses the latest consensus with `statpers` on or before its date. A prior period's actual counts only
   after its announcement date.
4. **Protocol.**
   - **Development** (rolling folds 2019-2024, `dataset.folds`): models are built and chosen here, and every variant is reported.
   - **The consensus-only model** turns the consensus into a probability that the claim is met. It is fitted on the same folds,
     with the same calibration, as our models.
   - **Headline comparison,** fixed by this ADR:
     - the measure is the Brier score of the probability that the claim is met, ours minus the consensus-only model, with a
       company-clustered 95% interval;
     - the claims are those with a consensus at the snapshot, 30 days before the company's release for the target period;
     - "beat" means the interval's upper end is below 0.
   - **Secondary results** are descriptive:
     - 90 days before the release;
     - full-year, single-quarter, and guidance not yet revised;
     - the error of the predicted value against the consensus median;
     - claims with no consensus, against the base rate.
   - **Final test:** the prospective set (D13, ADR-0036). Its manifest is frozen before it is read.
     - It holds tens of claims, so n is stated next to every number.
     - It needs a WRDS pull dated after the cut-off. If WRDS lags, the missing coverage is reported.
   - **The held-out comparison** (M4-02) is reported with the disclosure that this model family's held-out set was read before.
5. **AGENTS.md.** Section 5 adds the consensus as a benchmark of the outcome predictor once this is accepted.

## Consequences
- **M4-11 and M4-01:** development experiments add the consensus-only model and the combination. The dynamic probability (protocol
  row B2) is chosen on development among models with and without licensed features (M4-11.4). The freeze also compares candidates
  with the consensus.
- **M4-02:** reports the consensus comparison, with the disclosure.
- **M5-05:** the prospective-set comparison is the headline, against the stronger consensus-only model B1, with B0 also reported
  (addendum of 2026-11-18).
- **Serving:** a served model with licensed features needs current consensus and prices for open claims. Only members with WRDS
  access can refresh them, so its predictions are computed on such a member's machine and only the probabilities are published.
- **Reproduction:** members without WRDS access can run the code but not reproduce the consensus numbers; the data does not travel.
- **Small final test:** a clear "beat" may not be reachable on the prospective set. The report then says so, and pads nothing.

## Addendum, 2026-11-17: development hill-climb (for the team)
- **The consensus-only model defined above is a weak benchmark.** TabPFN v2, fitted per evaluation point on the same time and
  consensus features, is better 30 days before the release: Brier 0.0770 against 0.0832 on the selection folds 2019-2022, and
  0.0807 against 0.0899 on the confirmation folds 2023-2024. The gain is mostly calibration
  (`docs/experiments/analyst-benchmark.md`, section "Hill-climb on development").
- **The headline above is unchanged.** The development write-up reports every result against both consensus-only models.
- **For the team:** should the prospective-set comparison (M5-05) use the stronger consensus-only model as its benchmark? It runs
  TabPFN, which longtimenos approved on 2026-11-17 as a research dependency of `src/predict` (group `research`, AGENTS.md
  section 6.3; `src/predict/points.py`).

## Addendum, 2026-11-18: longtimenos' decisions (for the team)
- **Prospective-set benchmark** (the question of the addendum above). The headline on the prospective set is measured against B1,
  TabPFN v2 fitted per evaluation point on the time and consensus features (`src/predict/points.py`, model `tpf_cons`). The
  comparison against B0, the consensus-only model defined above, is also reported. The measure, the claims and "beat" are those of
  the headline comparison. This was fixed before the prospective set was built or read.
- **Licensed data may be served.** longtimenos: this is a non-commercial course project, so all data may be used, including in the
  model the app shows. The proposal therefore moved from option 2 to option 3; the title, Options, Decision item 2, Consequences and
  Rollback plan changed with it. Raw licensed values still never leave the member's machine.
- **The dynamic probability is shown at every horizon** (D-4 of the M4-01 protocol). longtimenos: the app shows the model's result
  everywhere, not the base rate. The frozen B2 (or B2p) is shown at t0 and at 90, 30 and 7 days before the release, next to the base
  rate with its interval and n; its Brier and ECE against the base rate are reported at each horizon. On development B2 beats the base
  rate in Brier at all four points; at t0 its ECE is 0.045 against the base rate's 0.022. The served probability is then B2's at every
  horizon, and group A gives the value and its interval. If the team confirms, this replaces ADR-0028's rule (the product shows the base
  rate while p does not beat it) for the served probability.
- **A1 and B2 stay eligible for the freeze** (D-3 of the M4-01 protocol).
- **I/B/E/S and CRSP are used as pulled.** The frozen model needs no new download: the development I/B/E/S pull for fitting, the
  held-out pull of 2026-11-06 only inside the final evaluation (M4-02), and CRSP to 2026-09-30 (refreshed 2026-11-18). A snapshot after CRSP's last trading
  day has no price features (NaN) instead of reusing the last close.

## Acceptance, 2026-11-23
- Accepted by longtimenos after asking the team for its views, with both addenda.
- Item 5: AGENTS.md section 5 now names the consensus as a benchmark of the outcome predictor.
- The addendum of 2026-11-18 replaces ADR-0028's display rule for the served probability; ADR-0028's status line says so.
- Item 2's condition is met: the team discussed the licence and confirmed that licensed data may be used, including for the
  probability the app shows (relayed by longtimenos, 2026-11-23). Raw licensed values still never leave members' machines.

## Addendum, 2026-11-24: licensed data in the cloud run, three probabilities (accepted 2026-11-27)
longtimenos' decisions (terminal, 2026-11-24; plan task M4-11.6, work log `docs/worklog/longtimenos/1124.md`, entry "M4-11.6"):
- **Where the data lives.** The whole chain runs in the cloud ("全上云"). The I/B/E/S pulls, Compustat daily prices, CRSP (already
  there, ADR-0003) and the models fitted on them may be stored in the private bucket `gs://claimledger` (create-only, readable only by
  the team's accounts and the weekly run's service account `claimledger-refresh`), as ADR-0003 already does for CRSP. They stay out of
  git, images, public artifacts, the API and the frontend. The WRDS login of the weekly run is in Secret Manager, typed in by
  longtimenos; no person's credential is on a VM.
- **What the API shows.** For each live revenue claim, three probabilities side by side: B2p (no licensed data), the consensus-only
  model's probability (the analysts' implied view), and the combined model. Still never a consensus or price value. The analyst
  probability is a model output, not the consensus itself; it is "not available" when the consensus is older than a threshold set on
  development (the freshness gate; WRDS's I/B/E/S ended at 2026-08-20 when checked on 2026-11-24).
- **Prices.** B2's price features come from Compustat daily (`comp.secd`), which is current; CRSP's quarterly file ends
  2026-09-30. On 821,837 company-days both give the same daily returns within 1e-4 on 99.9% of days.
- **Combined model while the consensus is stale.** Chosen on development by a rule fixed before the result
  (`docs/evidence/m4/analyst_serving/staleness.py`): B2 with an old consensus, B2 without the consensus (prices only), or "not
  available".
- AGENTS.md section 5 changes with this addendum (I/B/E/S no longer "stays on members' machines"); a teammate other than the author
  reviews both before merge (AGENTS.md section 9).
- **Review and acceptance.** PR #232 (this addendum and the AGENTS.md change) was merged by juyuanjuyuan on 2026-11-27 22:20 UTC;
  juyuanjuyuan approved it on GitHub on 2026-11-28 03:17 UTC, after the merge. With that review the addendum is accepted.

## Rollback plan
Mark this ADR rejected or superseded; the required baselines do not change. If the team rejects the use of I/B/E/S, members delete
their local copies. If the team rejects serving licensed features, the served dynamic probability is the best model without them
(a variant M4-11.4 reports).
