# Held-out evaluation of M4-15's family bundle (protocol `m415_heldout_v1`)

Status: see `src/eval/config/m415_heldout.yaml` (`status`, `frozen_at`, `code.commit`). This document and that file are frozen
together and never edited after the held-out read. Decision: ADR-0043 item 8 as amended on 2026-11-30 (the team agreed, relayed by
longtimenos). Uses: M4-15's held-out result, and the probabilities of variant V5 of the trading test
(`docs/experiments/ms4-trading-addendum.md`, M4-04).

## 1. What is evaluated
- **Candidate `unified`:** the served bundle `m415_bundle_20261124_r1` (unified TabPFN 3.5 on all families, one Platt map; ADR-0043
  as amended on 2026-11-24), exactly as `src/predict/families.py predict` serves it. Every file is pinned with its sha256 in the YAML
  file: the bundle, the TabPFN 3.5 weights, `proc_20261122_r1`'s `dim_company` and `fin_periods`, and M4-12/M4-13's evidence tables.
  Nothing is refitted except TabPFN on the stored context, as serving does.
- **Baseline B0:** each family's development base rate stored in the bundle.
- No other variant is run on held-out rows. The development comparison of all variants is M4-15.10's
  (`docs/worklog/longtimenos/1124.md`).

## 2. Held-out claims
- Label run `labels_20261123_r2` (the bundle's training labels; the same file as `ms4_heldout_v1`), read once through
  `src/eval/heldout.py` (`split.read_split(..., "heldout", final_evaluation=True)`, logged). The rows are the main verdict's held-out
  split: a directional claim whose main verdict is still open is not among them.
- Family, verdict and first issue as in development (`families.candidates`, `families.resolve_claims`), applied by
  `src/eval/family_scorers.py`: decided verdicts only (`withdrawn` counts as not fulfilled, ADR-0035); a row whose verdict comes from
  a reader run outside the development mapping is counted, not scored.
- **Four families have held-out verdicts:** revenue, gross margin, capex and directional (the XBRL rule). M4-12's and M4-13's readers
  ran on development claims only (their evidence tables end at t0 2024-12-27; `src/resolve/README.md`), so held-out non-GAAP and
  non-numeric claims have no verdict in this label run and these two families have no scored claim here (n = 0). longtimenos decided on
  2026-11-30 to read now with four families rather than wait for held-out runs of those readers.
- Outcome on or before the cut-off 2026-10-29: scored. Later: the prospective set (ADR-0036), counted and given a probability, not
  scored.

## 3. Metrics (fixed before the read)
Per family and pooled (every claim weighted equally): n, companies, share fulfilled; Brier, ECE, AUC and Murphy decomposition of the
model and of B0; model minus B0 with a company-clustered 95% interval (1,000 bootstrap draws, seed 20261104). Every family is
reported, whatever its result. The display rule (ADR-0043 item 7) is not changed by this result.

## 4. Attempts and outputs
- One attempt (`reruns` empty). A failed attempt counts; a rerun needs a team decision and an entry in `reruns`, committed before it.
- Run on longtimenos' machine under `src/predict`'s environment:
  `uv run --project src/predict --group research --frozen python -m src.eval.heldout run --protocol src/eval/config/m415_heldout.yaml
  --candidate unified --candidate-dir <dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout_m415/unified/`.
- Outputs: `run.json` (metrics, counts, hashes) and `predictions.parquet` (identifiers, family, dates, verdict, outcome, the
  probability and B0) in `docs/evidence/ms4/heldout_m415/unified/`; the ledger records in `gs://claimledger/runs/heldout/m415_heldout_v1/`.
- Before the read, the scorer was rehearsed on development rows only (rows issued in 2024 with every date moved one year later), so
  that each step runs once before the attempt; that rehearsal's numbers are not results.
