# MS5 final evaluation on the prospective set: protocol (M5-05.1, draft)

Plan: `docs/plans/milestone5/05-final-evaluation-and-report.md` (M5-05) and `04-incremental-ingest-and-rescoring.md` (M5-04.7).
Machine-readable parts: `src/eval/config/ms5_prospective.yaml` (protocol `ms5_prospective_v1`: the manifest and the revenue
candidates of M4-02) and `src/eval/config/ms5_prospective_families.yaml` (protocol `ms5_prospective_families_v1`: M4-15's bundle).
Entry point: `src/eval/heldout.py`. Decision: ADR-0036 (D13).

**Status: draft, not frozen** (written 2026-12-05 by longtimenos, agent session, for team review). No outcome reported after
2026-10-29 has been read for this protocol. `heldout.py` refuses to read held-out rows until both YAML files say `frozen`, their freeze
fields are filled (section 7) and they are committed with this document on `main`.

Not investment advice. A guidance miss is not an accusation of bad faith.

## 1. What this protocol fixes
The M4-02 held-out result stays as it is (`docs/experiments/ms4-heldout.md`; M4-15's in `docs/evidence/ms4/heldout_m415/`). This
protocol fixes, before any access, how the claims whose outcomes arrived after it (the prospective set) are evaluated: once per frozen
candidate, with the same scorers, metrics and breakdowns, and reported on their own (ADR-0036: never merged into the M4-02 score).

## 2. What is evaluated

| Protocol | Candidate | Kind (scorer) | What | Same files as |
|---|---|---|---|---|
| `ms5_prospective_v1` | `manifest` | `prospective_manifest` (`src/eval/prospective.py`) | the prospective set's manifest (M5-04.7); no model | - |
| `ms5_prospective_v1` | `a0` | `quantile_model` | frozen A0 with B1-B4 and the gpt-oss-120b responses | `ms4_heldout_v1` `a0` (580 files) |
| `ms5_prospective_v1` | `b2` | `dynamic_model` | B2 and B2p against B0 at t0, 90, 30 and 7 days before the release | `ms4_heldout_v1` `b2` |
| `ms5_prospective_v1` | `analyst` | `analyst_benchmark` | B2 and B2p against the consensus-only model (ADR-0041 item 4) | `ms4_heldout_v1` `analyst` |
| `ms5_prospective_families_v1` | `unified` | `families_bundle` | M4-15's served bundle, every family, against each family's B0 | `m415_heldout_v1` `unified` |

- **Same frozen files.** Every candidate artifact keeps the sha256 frozen in M4-02 or M4-15 (`tests/eval/test_prospective.py` checks
  the YAML files against `ms4_heldout.yaml` and `m415_heldout.yaml`). These models were trained on `labels_20261123_r2`
  (`training_labels`); the scorers check them against that file and read development rows (track records, base rates) from it.
- **Models promoted by M5-03 are not candidates.** The pointers under `models/_pointers/predictor/` name refits of A0's specification
  (`m503_ci_*`), whose files have other hashes. Adding one needs an ADR and a candidate entry committed before the freeze.
- **What stays stale (point in time, never leaky):** the candidates read the processed tables of their training run
  (`proc_20261122_r1`, filings to 2026-10-29), and B2 and the analyst benchmark read the M4-02 I/B/E/S pull and CRSP files (open question
  1). A snapshot taken after those data end sees no newer value. This can only hurt the models.
- **LLM baseline:** the pinned gpt-oss-120b responses cover M4-02's claims; a prospective claim has a response only if one of its earlier
  mentions was asked. The LLM n is reported, probably near 0 (open question 2).
- **Families without held-out verdicts:** M4-12's and M4-13's readers ran on development claims only, so non-GAAP and non-numeric claims
  have no verdict here (n = 0 expected), as in M4-15.11.

## 3. Data
- **Evaluation label run (`labels`):** the first label run whose processed run holds every filing accepted by 2026-12-04; expected the
  weekly run of Monday 2026-12-07 (M5-04.9). Its run id and sha256 are filled at the freeze. Its development and purged rows must equal
  `labels_20261123_r2`'s (the weekly run's `label_gate.py` checks this).
- **Held-out rows:** `split == "heldout"` (issued from 2025-01-01, outcome public), read only through `heldout.py`
  (`read_split(..., final_evaluation=True)`, one logged read per attempt). Never from the API, the frontend or `out/api_bundle`.
- **The prospective set:** held-out rows whose outcome was first reported **after 2026-10-29** (`outcome_after`, the M4-02 cut-off) and
  **on or before 2026-12-04** (`outcome_cutoff`, the final cut-off). Rows public by 2026-10-29 are M4-02's (`before_window`: counted,
  never scored again). Later rows are counted (`after_cutoff`). Rows with an indeterminate outcome are counted by reason.
- **Claims:** as in M4-02 and M4-15. `ms5_prospective_v1` scores revenue `level` and `yoy_pct` claims (one per guidance, its first
  issue; withdrawn counts as not fulfilled in probability metrics, ADR-0035; value metrics as M4-01 D-2). The families protocol scores
  every family as `family_scorers.py` builds it. A claim that cannot be built (for example, no extraction record among the candidate's
  training records) is excluded and listed.
- **Expected size:** small. Between 2026-10-30 and 2026-11-20, 104 live claim mentions became resolved, 63 of them A0 revenue rows
  (`docs/experiments/ms5-increment-20261124.md`); after collapsing mentions to claims, and adding 2026-11-21 to 12-04, we expect tens of
  revenue claims. Every table gives n next to each number.

## 4. Metrics, breakdowns and intervals
- **Identical definitions:** each candidate is scored by its M4-02 / M4-15 scorer at the frozen commit, so every metric means what it
  meant there: value (pinball over 19 levels, MAE, RMSE), 80% interval coverage and width, Brier with Murphy decomposition, ECE with 10
  bins, AUC for the families; paired differences against the same baselines (B1-B4, B0, the consensus-only model).
- **Breakdowns:** as M4-02 (claim kind, issue year, company group in ADR-0020's three columns; group B by horizon) and M4-15 (family).
- **Intervals:** company-clustered bootstrap, 1,000 draws, seed 20261104, 95% percentile intervals.
- **Minimum cell size: 30 scored claims.** A smaller cell, the pooled one included, shows its claim count and verdict counts only. The
  run records keep every computed number; the report and `docs/report/numbers.md` apply the rule.

## 5. Reporting rules
- Every candidate, baseline, family and failed attempt is reported, including n = 0 and counts-only cells.
- **Null results:** an interval that contains 0 is reported as "no detectable difference" with its n, and it goes in the report's
  abstract (M5-05 default). No subset is chosen after the read.
- **Pooled view (M5-05.3):** the M4-02 result and the prospective result side by side; a pooled total from the two runs' committed
  prediction tables is labelled "pooled", shown with its two parts and never replaces either.
- The display rule of the app (ADR-0028, ADR-0043 item 7) is not changed by this result.

## 6. Procedure
1. **Freeze** (section 7), team review, merge to `main`. The freeze commit is older than the first access-log line of MS5.
2. **The manifest first:** `uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms5_prospective.yaml
   --candidate manifest --labels <evaluation labels.parquet> --training-labels <labels_20261123_r2 labels.parquet>
   --out docs/evidence/ms5/prospective/manifest/`. It writes the identity, dates and group of every row in the window, for every family,
   never a verdict or a value, and `window_ids_sha256`. This is M5-04.7's frozen manifest.
3. **One attempt per candidate**, same command with `--candidate a0 | b2 | analyst` (and `--candidate-dir`), and the families protocol
   with `--candidate unified`, under `uv run --project src/predict --group research --frozen` where the scorer needs TabPFN, as in M4-02 and
   M4-15. Out: `docs/evidence/ms5/prospective/<candidate>/`.
4. **Same set check:** every run record holds `window.window_ids_sha256`; each must equal the manifest's. A difference is reported, not
   fixed.
5. **Ledger:** create-only attempt records under `gs://claimledger/runs/heldout/<protocol_id>/<candidate>/` (**[SIDE EFFECT]**; the
   team's review of the frozen protocol is the approval). A reserved attempt counts even if it fails; a rerun needs an entry in `reruns`,
   committed before it.

## 7. Filled at the freeze

| Field (both YAML files) | Value | From |
|---|---|---|
| `labels.label_run_id`, `labels.sha256` | _empty_ | the evaluation label run (section 3) |
| `code.commit` | _empty_ | the commit that holds this protocol's code (`heldout.py` window fields, `prospective.py`) |
| `frozen_at`, `status` | _empty_, `draft` | the freeze |
| `b2`, `analyst` `inputs` | M4-02's values | changed only if the team decides on a newer I/B/E/S and CRSP pull (open question 1) |

Before the freeze, `python -m src.eval.heldout preflight` runs for every candidate with `--training-labels` (no held-out row read).

## 8. Open questions for the team
1. **Licensed data for B2 and the analyst benchmark:** keep M4-02's pulls (made before its freeze; even the newest pulls in the bucket
   end 2026-08-20 for I/B/E/S and 2026-09-30 for CRSP, PR #232), so most prospective snapshots have no recent consensus or price; or
   make a new WRDS pull on a member's machine before the freeze (the D27 row of M5-05 asks for a pull dated after the cut-off)?
2. **LLM baseline:** report the pinned responses only (n near 0), or rerun gpt-oss-120b with the frozen setup on the prospective claims
   (ADR-0015; small cost; the responses are pinned before the freeze)?
3. **Promoted M5-03 models:** leave them out (default), or add one by ADR?
4. **Owner of M5-05:** the plan lists none.

## 9. Change log

| Date | Who | Change | Reason |
|---|---|---|---|
| 2026-12-05 | longtimenos (agent session) | First version (draft), before any read of an outcome reported after 2026-10-29 | M5-05.1, M5-04.7 |
