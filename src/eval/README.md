# src/eval/: the held-out evaluation (M4-02)

The only code that reads held-out rows for an evaluation (AGENTS.md section 5). It evaluates frozen candidates once on claims issued
from 2025-01-01, under the protocol `docs/experiments/ms4-heldout-protocol.md`, whose machine-readable part is
`config/ms4_heldout.yaml`. Owner: juyuanjuyuan (M4-02; the trading test of M4-04 builds on its outputs: section "Event table of the
trading test" below).

```
uv run --project src/eval python -m src.eval.heldout check --protocol src/eval/config/ms4_heldout.yaml
uv run --project src/eval python -m src.eval.heldout preflight --protocol src/eval/config/ms4_heldout.yaml --candidate <id> \
    --candidate-dir <dir> --labels <labels.parquet>
uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate <id> \
    --candidate-dir <dir> --labels <labels.parquet> --out docs/evidence/ms4/heldout/<id>/
```
`preflight` rehearses what `run` checks before it reserves an attempt (artifact hashes the protocol lists, the scorer's input and model
checks), without the frozen-status and git checks, so it can be used before the freeze; it reads no held-out row, writes nothing, and
prints the sha256 of the labels and of every file in the candidate directory (the `artifacts` block for the freeze).
Run from the repository root. Tests: `uv run --project src/eval python -m pytest tests/eval -q -rs` (offline: synthetic label store,
temporary git repository, local ledger, fake `gcloud`, temporary access log).

## Guards (`heldout.py`)

`check` reads no held-out row; it prints what the protocol still lacks and exits 1 until the protocol is ready. `run` refuses with exit
code 2, before reading anything, unless:

| Guard | How |
|---|---|
| Protocol frozen | `status: frozen`, every freeze field filled (`frozen_at`, `code.commit`, `labels.*`, `outcome_cutoff`, `candidates`) |
| Protocol committed before access | the YAML file and its document are tracked and unchanged in the working tree; the run record keeps the protocol's commit and time |
| Code as frozen | `git diff <code.commit> HEAD -- <code.paths>` is empty (the protocol file and its document excluded) and nothing in those paths is modified locally |
| Inputs as frozen | sha256 of the label file and of every candidate artifact equal the protocol's |
| Scorer preflight | the scorer's own checks (for `quantile_model`: every file it uses is pinned, the model was trained on the frozen label run, its processed tables and extraction records match the training run's sha256, the model loads); a failure is refused before the reservation |
| One attempt per candidate | the ledger holds fewer `attempt_<n>.start.json` for the candidate than 1 plus its entries in `reruns` |

Then: the attempt is reserved create-only (`attempt_<n>.start.json`) before the read, so a failed run still counts; held-out rows are
read once through `src.resolve.split.read_split(..., final_evaluation=True)`, which appends one line to
`ingest_outputs/heldout_access.jsonl` (the run checks it grew by exactly one); rows are sorted into `eval_group` = `scored`,
`indeterminate` (a resolver reason is set), `after_cutoff` (outcome public after `outcome_cutoff`: the prospective set, ADR-0036) and
`out_of_scope` (family or quantity not scored); the candidate's scorer runs; `run.json` and the scorer's tables go to `--out`, and the
record goes create-only to the ledger as `attempt_<n>.result.json` (status `ok` or `failed`). The command has no option that changes
what is computed.

## Reads and writes

| | Where | Notes |
|---|---|---|
| reads | the frozen label run's `labels.parquet` (`--labels`) | held-out rows only, once per attempt, logged |
| reads | the candidate's artifacts (`--candidate-dir`) | checked by sha256 |
| reads | `quantile_model`: the training run's processed tables, extraction records (and macro workbooks for `base+macro`), at the paths its `run.json` records or the candidate's `inputs` | checked against `run.json`'s sha256; the development split for history, B2 and B4 (not logged: not held-out) |
| writes | `--out` (an empty directory; the protocol puts it in `docs/evidence/ms4/heldout/<candidate>/`) | `run.json`, `<table>.parquet` |
| writes | the ledger: `gs://claimledger/runs/heldout/<protocol_id>/<candidate>/` (YAML `ledger`) | **[SIDE EFFECT]** create-only (`gcloud storage cp --if-generation-match=0`); approval: the team's confirmation of the frozen protocol |
| writes | `ingest_outputs/heldout_access.jsonl` (local, gitignored) | through `read_split`; the run record copies the line |

## Scorers

`SCORERS` maps a candidate's `kind` to the label columns it needs and its scoring function.

| Kind | Task | Reads | Writes |
|---|---|---|---|
| `manifest` | M4-02.2: the held-out manifest | identity, dates, group, reason; **no verdict, no realized value** | `manifest.parquet` |
| `quantile_model` (`candidates.py`) | M4-02.6, .7, .8: a frozen t0 value model of M4-01 group A (the frozen candidate; A0), with B1-B4 and the early gpt-oss-120b score on the same claims | the label columns of `src/predict/dataset.py`; the candidate directory: `run.json`, `model/`, optional `reference/` (A0 when the candidate is not A0) and `llm/` (the ADR-0015 responses) | `claims.parquet` (per claim: target, threshold, quantiles q10/q50/q90, p, baselines, LLM), `excluded.parquet` (claims that could not be built, with the reason); metrics in `run.json` |
| `dynamic_model` (`dynamic_scorers.py`) | protocol row B2: the frozen B2 and B2p (M4-11) at t0 and 90, 30 and 7 days before the release, against B0 | the label columns and the withdrawal columns; the candidate directory: `b2/` and `b2p/` (`bundle.json`, `context.parquet`, `run.json` of `freeze.py fit`); I/B/E/S (both pulls) and CRSP on the member's machine | `snapshots.parquet` (per evaluation snapshot: ids, point, outcome, B2, B2p and B0 probabilities; no licensed value), `excluded.parquet`; metrics in `run.json` |
| `analyst_benchmark` (`dynamic_scorers.py`) | ADR-0041 item 4: B2 and B2p against the consensus-only model on claims with a consensus (headline 30 days) | as `dynamic_model`, plus `consensus/` (`freeze.py fit --model consensus`) | as `dynamic_model` (the consensus-only model's probabilities are not written) |

`quantile_model` metrics (`scoring.py`, protocol sections 5-6, definitions as `src/predict/predictor.py`): pinball over the 19 levels,
MAE and RMSE of the median, 80% coverage and width, the insufficient-support share; Brier with the Murphy decomposition, ECE and the
reliability table (10 bins); paired differences candidate minus B3 and B4 (MAE), B2 (Brier), and A0 (pinball, Brier) when given;
1,000 company-clustered bootstrap draws (seed 20261104), 95% percentile intervals; pooled, by claim kind, by issue year and in the three
ADR-0020 columns (the 50; the 300 weighted by 1 / `inclusion_prob`; the 350 unweighted); cells under 30 claims show counts only. The
LLM is reported on its common set with the candidate and on its full set, separately (section 8). The product rule (Brier minus B2 below
zero) is reported, not applied. Withdrawn claims count as not fulfilled in probability metrics and follow
`claims.withdrawn_in_value_metrics` (M4-01 D-2) in value metrics. A held-out claim that cannot be built is excluded and listed, not
raised; a feature dated after t0 stops the run (the attempt counts as failed). The development claims used as history, B2 and B4 are
built with the training run's withdrawn handling (`run.json` `withdrawn.handling`; A0 of M4-01: `reported_value`).

`dynamic_model` and `analyst_benchmark` (`dynamic_scorers.py`; its docstring has the full rule):
- **Snapshots:** the development definitions of M4-01 group B (`points.development_tables`) applied to the scored held-out revenue claims:
  `candidates.heldout_claims`, withdrawn claims as not fulfilled and open only before the withdrawal, `features.build` with the
  development claims as history, `dynamic.build`, `xguide.block`, `price.price_block` (NaN after CRSP's last day) and
  `consensus.consensus_block` over the I/B/E/S development and held-out pulls. A claim without a release date is excluded and listed.
- **Metrics:** `dynamic_model` uses `groupb.evaluate`, `breakdowns` and `counts` (B0: the 2025 fold's development base rate).
  `analyst_benchmark` uses `points.metrics` on claims with a consensus, then reports the ADR-0041 headline (30 days: B2 and B2p minus
  the consensus-only model, company-clustered 95% intervals), claims without a consensus against the base rate, and the share with a
  consensus at each point.
- **Run it** on the member's machine that holds I/B/E/S and CRSP, under `src/predict`'s environment, because B2 and B2p need TabPFN:
  `uv run --project src/predict --group research --frozen python -m src.eval.heldout run ...`. The consensus-only model (LightGBM) is
  applied in a child process: on macOS one process with LightGBM and torch crashes or hangs.
- **Protocol:** each candidate's `inputs` pins `processed_sha256` (`filing_context.parquet`, `sentences.parquet`), `ibes_heldout_sha256`,
  `ibes_links_sha256` and `crsp_digest`; `preflight` prints them under `inputs_to_pin`. The rest is checked against `b2/run.json`.
- **Rehearsal on development rows:** `docs/evidence/ms4/dynamic_scorers/` (no held-out row and no row of the I/B/E/S held-out pull read).

## Preprocessing checks (`preprocessing.py`, M4-02.4)

```
uv run --project src/eval python -m src.eval.preprocessing --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \
    --sentences ingest_outputs/processed_gcs/proc_20261104_r1/sentences.parquet \
    --run-logs 'ingest_outputs/extractions_gcs_runlogs/ext_doc_v1*/shard_*/*.json' --out docs/evidence/ms4/preprocessing
```
Protocol section 9: per extraction run, period (`development`, `heldout_period` from 2025-01-01) and source type, the records that pass
the schema (`src/extract/schema.py`), carry their run's single provenance (version, config, prompt, verifier prompt, examples, schema
sha256), whose quote is found in the processed run's sentences over its character range (the extractor's normalisation), and the
verifier's outcome per record; from per-filing run logs, when given, the extraction and verifier call attempts, verified chunks, the
verifier's totals and rejected propositions, and whether the logs cover the records (`run_log_coverage`: filings with records but no
log, logs whose record count differs from the records files). The run logs are the per-filing JSON files of every shard, read-only from
`gs://claimledger/extractions/<run>/shard_<k>/shard_<k>/` (about 24,000 files, 500 MB; `limit_events*.jsonl` there are not filing
logs). Writes `checks.json`, `checks_by_group.csv` and `records_not_passing.csv`. It reads no label
store row and no outcome; no number is an accuracy (no human check).

## Event table of the trading test (`trading_events.py`, `sessions.py`, M4-04.4 and M4-04.9)

```
uv run --project src/eval python -m src.eval.trading_events \
    --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet \
    --predictions ingest_outputs/predict_m401/m401_A0_frozen_20261123_r1/predictions.parquet \
    --heldout-claims docs/evidence/ms4/heldout/a0/claims.parquet \
    --processed ingest_outputs/processed_local/proc_20261122_r1 \
    --crsp-dir ingest_outputs/raw_cache/raw/crsp --factors-dir ingest_outputs/raw_cache/raw/kenfrench/factors-daily \
    --protocol src/eval/config/ms4_heldout.yaml --freeze-manifest docs/evidence/ms4/freeze_20261123/A0/manifest.json \
    --non-numeric docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv.gz docs/evidence/m4/non_numeric_pilot/v3_d25c/verdicts.csv \
                  docs/evidence/m4/non_numeric_pilot/v3_d25d/verdicts.csv \
    --nongaap-full docs/evidence/m4/nongaap_full/v1/verdicts.csv.gz docs/evidence/m4/nongaap_full/v1_d25c/verdicts.csv \
                   docs/evidence/m4/nongaap_full/v1_d25d/verdicts.csv \
    --nongaap-direction docs/evidence/m4/nongaap_direction/v1/verdicts.csv docs/evidence/m4/nongaap_direction/v1_d25c/verdicts.csv \
    --family-predictions ingest_outputs/predict_local/m415_unified_20261124_b/predictions.parquet \
    --family-run docs/evidence/m4/multi_family/m415_unified_20261124_r1/run.json \
    [--heldout-families docs/evidence/ms4/heldout_m415/unified/predictions.parquet \
     --heldout-families-run docs/evidence/ms4/heldout_m415/unified/run.json] \
    --out <a new directory>
# the two bracketed arguments (M4-04.9 (c)) add the held-out claims of M4-15's bundle and read the label run's held-out predicates
# once (a logged final-evaluation read); the table with them is docs/evidence/ms4/trading/families_heldout/ (built 2026-11-30)
# the predictions file first, into the gitignored local folder (it holds development outcomes: never commit it):
#   gcloud storage cp "gs://claimledger/runs/m415/m415_unified_20261124_b/*" ingest_outputs/predict_local/m415_unified_20261124_b/
```
Protocol section 10. One row per claim (first issue), development and held-out in one table (`split`): the guidance filing's
acceptance time, the entry day of Test 2, the resolving release, day 0 to day +2, the beta window, the probabilities and a coverage
reason per test. Development rows are the claims of M4-15's table (six families) issued 2019 to 2024; without the three evidence
arguments they are the claims group A scored (revenue), as the first build. Output, columns and the event rule per family:
`docs/evidence/ms4/trading/README.md`.

| | Where | Notes |
|---|---|---|
| reads | the frozen label run's `labels.parquet` | development rows (`read_split(..., "development")`, also inside `src.predict.families.build_table`); `--protocol` checks its sha256. With `--heldout-families`, one final-evaluation read of the held-out rows' **predicate columns** (`HELDOUT_PREDICATE_COLUMNS`; no verdict, realized value or outcome date is kept), logged |
| reads | `docs/evidence/ms4/heldout_m415/unified/predictions.parquet` (`--heldout-families`, optional; PR #261) | the claim id, CIK, family, t0 date and `p_fulfilled` only (the file also holds outcomes); `--heldout-families-run` checks its sha256 and the label file against that evaluation's `run.json` |
| reads | the M4-12 and M4-13 evidence tables (`--non-numeric`, `--nongaap-full`, `--nongaap-direction`; the files M4-15's run read) | which label row is a non-GAAP or non-numeric claim's first issue, and M4-12's quantity and bounds; no verdict of theirs is used. The first file is the gzip of the merged table M4-15 read (the same bytes when unzipped) |
| reads | `predictions.parquet` of the M4-15 run that fitted the kept model (`--family-predictions`, optional; `gs://claimledger/runs/m415/m415_unified_20261124_b/`, copied to `ingest_outputs/predict_local/`) | the claim id, family, fold and the column `p_uni_tpfn35_platt` only (the file also holds outcomes); stops unless it covers exactly the development claims, each in its issue year's fold; `--family-run` checks its sha256 against M4-15's run record |
| reads | `predictions.parquet` of the frozen group A run | split `development` only; stops unless every probability is its issue year's fold; `live` rows are not read; `--freeze-manifest` checks its sha256 |
| reads | `docs/evidence/ms4/heldout/a0/claims.parquet` | the held-out claims and `candidate_p`, written by the one allowed A0 run; no outcome column is read |
| reads | the processed run's `filings.parquet`, `fin_periods.parquet`, `dim_company.parquet` | acceptance times, earnings 8-Ks by fiscal period, first-reported accessions, fiscal year ends |
| reads | local copies of `raw/crsp/` and `raw/kenfrench/factors-daily/` (optional) | **dates only**, and whether a return is missing: coverage reasons, the last date of each source, the session check. CRSP rows are licensed (ADR-0003): no value is read into the table |
| writes | `--out` (refused when it already holds a table) | `events.parquet`, `manifest.json`; a rebuild of the same inputs is byte-identical |

- **Held-out label rows: predicates only, once.** Without `--heldout-families` the build reads no held-out label row and stops if
  `ingest_outputs/heldout_access.jsonl` grew. With it (M4-04.9 (c); ADR-0043 item 8, amendment of 2026-11-30, names V5), the one
  final-evaluation read in `heldout_family_claims` takes the predicates of the bundle's held-out claims, and the build stops unless the
  log grew by exactly that read. The module is in the reader allow-list of `tests/resolve/test_split.py` under ADR-0043. A claim A0
  also scored keeps A0's row (its fields must be equal) and gains `p_families`; every earlier row is unchanged.
- **Development rows are not evidence.** They exist so that Test 1 and Test 2 are written and tested before held-out returns are
  joined; only claims issued from 2025-01-01 are evidence rows (section 10).
- **Two probabilities.** `p` is the registered one (the frozen group A candidate, revenue; section 10, V1 to V4). `p_families` is
  M4-15's kept model for every family. On development rows, of the four calibrations of the unified TabPFN 3.5 model in M4-15's
  file it is `platt` (`FAMILY_MODEL`), the one M4-15's rule kept and the served bundle is fitted with. M4-04 does not choose a
  calibration; a test checks the constant against M4-15's records, and `docs/evidence/ms4/trading/calibrations.py` shows how the
  four differ (`PYTHONPATH=. uv run --project src/eval --frozen python docs/evidence/ms4/trading/calibrations.py <predictions.parquet>`).
  On held-out rows `p_families` is the bundle's probability from its one held-out evaluation (`heldout_m415`; PR #261): revenue,
  gross margin, capex and directional. Non-GAAP and non-numeric have none (their readers ran on development claims only). The
  variants on them (V5, V6) are appended in `docs/experiments/ms4-trading-addendum.md`; section 5 says how their held-out rows are built.
- **A non-numeric claim's event** is the evidence its verdict cites (a filing's acceptance time, or only a date). That rule is not in
  section 10.
- **Sessions** (`sessions.py`): NYSE sessions by rule (weekends, the exchange's holidays, the days of mourning of 2018-12-05 and
  2025-01-09), 2013 to 2029, no dependency. The build stops unless the rule equals the dates of the price files and of each factor
  file, so an unknown closure cannot shift an event by a day.
- **Resolving release:** the first earnings 8-K (`8-K-2.02`, `8-K-earnings`; period not ambiguous, as `dynamic.release_dates`) of the
  target fiscal period accepted after the guidance filing and after the period's nominal end; else the filing that first reported the
  fact (`fact_accession`; for held-out rows the processed run's first-reported accession, equal to `fact_accession` on all 2,603
  development rows that have one); else `no_resolving_release`, counted, the row kept.

## Test 1 and Test 2 of the trading test (`trading_tests.py`, M4-04.5 and M4-04.6)

```
uv run --project src/eval --frozen python -m src.eval.trading_tests --split development \
    --events docs/evidence/ms4/trading/events.parquet \
    --frozen-run ingest_outputs/predict_m401/m401_A0_frozen_20261123_r1 \
    --crsp-dir ingest_outputs/raw_cache/raw/crsp --factors-dir ingest_outputs/raw_cache/raw/kenfrench/factors-daily \
    --out docs/evidence/ms4/trading/tests --local-out ingest_outputs/trading_local/<run>
python3 docs/evidence/ms4/trading/tests/tables.py docs/evidence/ms4/trading/tests/results_development.json
```
Protocol section 10 and its addendum `docs/experiments/ms4-trading-addendum.md` (variants V5 and V6, and how each open point of section 10
is implemented). Results and their reading: `docs/evidence/ms4/trading/tests/README.md`. **The write-up (M4-04.8):**
`docs/experiments/ms4-trading.md`; its tables are printed by `tables.py` and its figures drawn by `figures.py` in that directory,
from the three result files only, and `tests/eval/test_trading_report.py` holds the report to them.

| | Where | Notes |
|---|---|---|
| reads | `events.parquet` and its `manifest.json` | the table's sha256 must be the manifest's; the tercile breakpoints of `p` come from the manifest (development rows) |
| reads | the frozen candidate's training run (`--frozen-run`: `run.json`) | its label file and extraction records, each checked against the sha256 in `run.json`: the **development** claims, as the history of the track-record control (`dataset.development_claims`, the run's withdrawn handling) |
| reads | the processed run's `fin_periods.parquet` | the size control as of t0 (`src.process.xbrl.as_of`); its sha256 must be the event table's |
| reads | local copies of `raw/crsp/` and `raw/kenfrench/factors-daily/` | daily returns (licensed, ADR-0003) and the factor files; the factor snapshot must be the event table's |
| writes | `--out` | `results_<split>.json`, or `results_<split>_families.json` with `--families-only`: statistics only (coefficients, intervals, counts). A rerun of the same inputs writes the same bytes |
| writes | `--local-out` (refused inside the repository unless git ignores it) | per-claim abnormal returns and daily portfolio returns |

- **`--split heldout` runs once.** It is refused with uncommitted changes under `src/` and when `results_heldout.json` exists. It reads
  no label row of a held-out claim (no `read_split` call; the held-out access log must not grow): a probability, an event and
  returns are enough. V1 to V4 ran on 2026-11-29.
- **`--families-only`** (M4-04.9 (c)) runs V5 and V6 alone, without the registered rows, and writes `results_<split>_families.json`. On
  held-out rows (`--events docs/evidence/ms4/trading/families_heldout/events.parquet`) it is the one run of V5 and V6, refused when
  that file exists; V1 to V4 do not run again. On development rows it reproduces the V5 and V6 blocks of `results_development.json`.
- **Rows.** The registered tests (V1 to V4) use the rows with `p`. V5 runs each family on its own on `p_families`, with that family's
  development terciles and one control. V6 runs all the families in one test (results block `pooled`): `one_sort` with one pair of
  breakpoints for all the claims, `within_family` with a family indicator in Test 1 and each family's own breakpoints in Test 2.
  Their held-out rows are the bundle's held-out claims of four families (addendum section 5).
- **No regression package.** The clustered and the Newey-West errors are a few lines of numpy, each tested against a second
  computation; `scipy.stats` (a dependency of scikit-learn, in `uv.lock`) gives the quantiles.

## A lab for exploring strategies on development rows (`trading_lab.py`, M4-04.10)

Not a test and not evidence: a controlled search for strategies on development claims, after the registered tests showed
nothing conclusive. Design and rules: `docs/experiments/ms4-trading-exploration.md`; the authors' guide, the strategy files, the
trial log and the report: `docs/evidence/ms4/trading/exploration/`.
Result (2026-11-30): three rounds of search and one confirmation batch; nothing replicated (section 7 of the design document).

```bash
uv run --project src/eval --frozen python -m src.eval.trading_lab build [--search-only]   # the local caches (licensed returns: gitignored)
uv run --project src/eval --frozen python -m src.eval.trading_lab check                   # the full cache against the committed V6b numbers
TRADING_LAB_AGENT=<who> uv run --project src/eval --frozen python -m src.eval.trading_lab search <strategy files>
uv run --project src/eval --frozen python -m src.eval.trading_lab trials                  # the search runs so far
uv run --project src/eval --frozen python -m src.eval.trading_lab confirm                 # the committed submissions.json, once
uv run --project src/eval --frozen python -m src.eval.trading_lab report --open-ledger    # once, after the batch
```

- **Two modes.** `search` reads a cache cut on disk at 2022-12-30 (claims issued to 2022-12-31, nothing later of any kind).
  `confirm` reads everything to 2024-12-31 and counts only what the search could not see: for a slope the rows whose outcome
  was realised after the cut, for an alpha the sessions after it. No mode holds a day from 2025-01-01 on (`all`, for `check`
  only, excepted), and the lab stops on a claim that is not a development claim: no held-out row is read.
- **A strategy** is one file with `NAME`, `FAMILY`, `KIND`, `SEEN`, `DESCRIPTION` and `run(lab)`. It reads data only through the
  lab (a code check refuses anything else) and returns one primary result of `lab.slope` (Test 1's estimator) or
  `lab.long_short` (Test 2's), or, for a description of the release that no position can trade, `lab.reaction` (KIND `event`,
  outside the corrected family) and its secondary results; every measure result must be returned, unchanged, so that every
  statistic is in the trial log.
- **Mechanical checks.** Each search run is repeated on labs cut at 2021-08-17 and 2020-10-13; signals, rows, measure calls, the
  primary and each position's last day must be the same for the rows dated before a cut. An outcome is accepted only on the day
  it became public and with the lab's own values. The confirmation batch first repeats every search run (all must reproduce),
  then runs each strategy once, silenced, into a sealed ledger, and repeats the look-ahead check inside the confirmation period.
- **Reading.** One-sided p in the direction of the search estimate, Holm over at most 12 strategies; strategies that relate to a
  result already seen on all development rows (V5, V6), the placebos and the reference line are confirmed outside that family,
  without a verdict.
- **Tests.** `tests/eval/test_trading_lab.py` (64 tests, offline, synthetic). One of them (`check` against the committed V6b
  numbers) needs the full local cache and skips without it; the cache is removed while a search runs.

## Not here

- No Dockerfile: the held-out run is a one-off local run, not a service.
- The library versions in `pyproject.toml` are those of `src/predict/uv.lock`, so a frozen predictor loads with the library it was built
  with. Change them only together with `src/predict`, before the freeze.
- `src/eval/heldout.py` is in the held-out reader allow-list of `tests/resolve/test_split.py` (decision `M4-02`).
