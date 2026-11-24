# Brief for experiment subagents (analyst-benchmark hill-climb; research, development data only)

Read first: <experiment-skill best_practices.md> and the task: RUNS/task.md
RUNS = <RUNS>

## What exists (do NOT modify RUNS/cache or RUNS/bench; copy bench/ into your experiment dir if you must change it)
- Python: <REPO>/src/predict/.venv/bin/python (pandas, numpy, lightgbm, sklearn, pyarrow).
  Always run with OMP_NUM_THREADS=1 and at most 2 concurrent processes (15 shared cores; other agents run too). macOS: no taskset.
- Cache (development only; all snapshot dates tau < 2025-01-01):
  - cache/snapshots.parquet: one row per snapshot. Keys: sid (row id), i (claim index), tau (snapshot date), point ('t0','180','90',
    '60','30','14','7','1' or None = weekly training snapshot), days_to_release. Features already there: days_since_t0,
    days_to_period_end, frac_elapsed; g_* (later guidance mentions of the SAME target), o_* (own XBRL quarters), pq_* (peers' revenue
    shocks), c_* (analyst consensus, licensed: never export), t0 features (range_width, horizon_q, track_*, last_rev_yoy, ...).
  - cache/claims.parquet: index i; proposition_id, cik, target_label (e.g. FY2019, FY2019Q3), quantity (level | yoy_pct), op,
    guided_low, guided_high, tolerance, side (ge|le), midpoint, t0_date, resolved_at (outcome public date), fulfilled (0/1), year,
    target_is_fy, doc_type. Threshold in the claim's own units = guided_low - tolerance (side ge) else guided_high + tolerance.
    Level claims are in dollars; growth claims in percent.
  - cache/mentions.parquet: every development REVENUE guidance mention (all targets, all bounds): proposition_id, cik, target_label,
    quantity, op, guided_low, guided_high, mid, known (acceptance date of the filing that made it public).
  - cache/quarters.parquet: cik, fy, fq, rev (first-reported quarterly revenue), period_end, known (XBRL filing date), accession, yoy, shock.
  - cache/calendar.parquet: index i; fy, fq (4 for FY), period_start, period_end (nominal), release (earnings release date that ends
    the claim's snapshots), release_basis.
  - cache/dim.parquet: cik, sic, sic2, fye_month.
- Harness: bench/train.py --alias A --years 2019 2020 2021 2022 --models consensus dynamic both dyn+x both+x --extra RUNS/outputs/A/features.parquet
           bench/eval.py --alias A            (selection folds 2019-2022 only)
  An extra block is a parquet with one row per sid (all 119,129 sids, NaN allowed) and your feature columns; add one column named
  <block>_known = the latest information date the row used (NaT if none). The harness stops if any <block>_known > tau.
  'dyn+x' = dynamic features + your block (NO analyst data); 'both+x' = dynamic + your block + consensus.

## Hard rules
1. Point in time: a feature for (claim i, date tau) may use only information public on or before tau (filing acceptance / filed date).
2. Never read the label store, its held-out split, or anything about claims issued from 2025-01-01. Raw sources contain 2025-26 data:
   filter by known/filed date <= tau. Never read RUNS/outputs/*/metrics_confirmation.json and never run eval.py --split confirmation.
3. Licensed data (I/B/E/S consensus columns c_*, CRSP, Compustat, Capital IQ) stays in place: do not copy it anywhere else.
4. No LLM calls. No network except package installs. If anything needs an account or a token, stop and report.
5. Write: your code in RUNS/experiments/<alias>/, outputs in RUNS/outputs/<alias>/, logs in RUNS/logs/<alias>/ (timestamped, flush).
   Finish with RUNS/experiments/<alias>/CHANGES.md (what you built, point-in-time argument, the eval table, runtime, caveats).
6. Baseline on the selection folds (do not re-run it): 30 days, claims with consensus (1,812): consensus 0.0832, dynamic 0.0952,
   both 0.0846. Report your dyn+x and both+x numbers against these, with the intervals the eval prints, for every variant you try.
