# Experiment T1-4 `textevt`: text changes (Lazy Prices) and 8-K events, no analyst data, no LLM

Hypothesis: markets and analysts under-react to changes in periodic-filing language (Cohen, Malloy & Nguyen, "Lazy Prices", JF 2020) and
to material 8-K events between issue and release, so these should flag the claims that will miss.
**Result: rejected on the selection folds.** No variant beats the consensus without analyst data, and none improves on `dynamic` or
`both`. The 8-K block is neutral. The text block hurts.

## What was built (all under RUNS/experiments/textevt/; bench/ and cache/ untouched)
- `build_events.py` reads the SEC bulk submissions zip with zipfile/json only, run under `python -I`, and reads only the 155 claim
  CIKs: `filings.recent` plus every older page that reaches past 2014. It keeps 8-K/8-K/A (31,618 rows up to 2024-12-31; 30,787 are
  8-K). acceptanceDateTime is UTC and is converted to the US Eastern date, as the processed layer does for t0.
  Validation: for 5,448 of the 5,449 accessions also in `processed/filings.parquet`, the ET date equals `t0_date`. The single
  mismatch is one day later on our side (conservative). The 2015-2024 item strings are identical to `sec_bulk/8k_items.parquet`
  (16,645 rows each). Output: `outputs/textevt/events_8k.parquet`.
- `build_text.py` streams `sentences.parquet` with column selection and filters.
  Sections found: for 10-K/10-Q the processed layer has only `mdna` (1.84M sentences in 10-Ks, 4.11M in 10-Qs) and `safe_harbor`
  (the forward-looking-statements caution); for 8-K it has `press_release`, `press_release_outlook`, `safe_harbor` and `body_only`.
  **Risk Factors (Item 1A) are not in the processed layer**, so `safe_harbor` serves as a weak stand-in for risk language.
  Only paragraph sentences are used (table rows and headings dropped, tokens letters-only), so changing numbers do not move the measures.
  Pairing: same company, form and fiscal quarter, fiscal year minus one (10-Q Qk vs prior-year Qk; 10-K vs prior 10-K), accepted
  250-500 days earlier. That gives 4,278 of 4,903 filings matched; the unmatched ones are mostly 2016, because the corpus starts on
  2016-01-06.
  Measures per filing:
  - `cos`: raw term-count cosine (Lazy-Prices Sim_Cosine).
  - `cos_idf`: TF-IDF cosine with an expanding IDF over MD&A documents accepted on or before that filing's date.
  - `jac`: Jaccard similarity of word sets.
  - `new` / `del`: share of digit-masked sentences added / removed.
  - `dlen`: log length change.
  - `d_netdown`: change in the share of "decrease" minus "increase" direction cues.
  - `sh_cos`, `sh_new`, `sh_dlen`: the same measures on the safe-harbor section.

  MD&A measures are blanked when either filing carries the processed layer's `mdna_flag == short` (66 pairs). That flag is a fixed
  character-span threshold on the filing itself (`src/process/mdna.py`). Output: `outputs/textevt/text_filings.parquet`.
- `build_features.py` builds one row per sid (all 119,129). It writes `outputs/textevt/features.parquet` (40 `tx_*` columns plus
  `textevt_known`) and the variant files `features_{compact,text,events,textdev}.parquet`.
  - Text columns: the measures of the latest matched 10-K/10-Q accepted by tau, plus `tx_cos_idf_dev` and `tx_new_dev` (minus the
    mean of the company's strictly earlier same-form filings), `tx_is10k` and `tx_days_filing`.
  - 8-K counts, in (t0, tau] and (tau-90, tau]: items 1.01, 1.02, 2.01, 2.03, 2.05, 2.06, 4.02, 5.02, 7.01 and 8.01; the bad-news
    item count (1.02, 2.05, 2.06, 4.02, 5.02); any-8-K counts; and `tx_days_last_8k`.
  - Two additions beyond the brief: `tx_i202_t0` (earnings-release 8-Ks since issue) and `tx_n8k_*` (any-8-K counts).
- `peek_zip.py` was a one-off look at the zip layout (zipfile/json, `-I`). `results_table.md` is generated from the metrics JSONs.
- `eval_variant.py` uses the same harness code path as bench/eval.py, on the selection folds only, and keeps ablation outputs under
  textevt. `run_variants.sh` runs at most two variants at a time, each with OMP_NUM_THREADS=1.

## Point-in-time argument
- A filing or 8-K enters a snapshot only if its ET acceptance date is <= tau. This is the harness's own day-level rule
  (`searchsorted(..., side="right")`).
- A text measure compares a filing with an earlier filing of the same company. It is therefore public at the later filing's
  acceptance date.
- The IDF at each filing uses only MD&A documents accepted on or before that filing's date. The CountVectorizer vocabulary is a term
  index fitted on documents up to 2024; it carries no weights and no outcome.
- Company-history deviations average only strictly earlier filings. The pairing uses the 10-K/10-Q's own fiscal labels
  (`period_basis = report_date`, from the filing header).
- Windows: (t0, tau], where t0 is the claim's acceptance date, so the issuing filing itself is excluded; and (tau-90, tau].
- Sources are truncated at 2024-12-31 at load. The latest development snapshot is 2024-12-10.
- `textevt_known` is the latest acceptance date among the filing and 8-Ks a row used. In the ablation files it is the maximum over
  both sources, which is conservative.
- `harness.load` asserts `textevt_known <= tau` and passed for every run.
- Labels, the held-out split, confirmation metrics, analyst data and LLMs were not used. No network access.

## Coverage
- Text non-missing at point 30 / 90 over all development snapshots: 89.0% / 89.1%. 2016 claims are 7% covered (no prior-year
  filing); claim years 2017-2024 are 98-100%.
- On the selection-fold evaluation rows with a consensus: text 99.8% (30) / 99.7% (90); safe harbor 100%; 8-K 100%.

## Results (selection folds 2019-2022; Brier, then difference vs consensus-only with a company-clustered 95% CI)
Baseline from the shared base run (not re-run; the textevt full run reproduces it exactly): at 30 days, all claims with a consensus
(n=1,812): consensus 0.0832, dynamic 0.0952, both 0.0846.

| variant | model | all t0 | all 90 | all 30 | all 7 | single_quarter 30 |
|---|---|---|---|---|---|---|
| baseline | dynamic | 0.1616 (-0.0054 [-0.0124, +0.0015]) | 0.0969 (+0.0021 [-0.0064, +0.0103]) | 0.0952 (+0.0120 [+0.0059, +0.0191]) | 0.0957 (+0.0166 [+0.0103, +0.0237]) | 0.1145 (+0.0097 [+0.0024, +0.0170]) |
| baseline | both | 0.1665 (-0.0004 [-0.0059, +0.0051]) | 0.0897 (-0.0052 [-0.0112, +0.0006]) | 0.0846 (+0.0015 [-0.0031, +0.0066]) | 0.0843 (+0.0052 [+0.0005, +0.0101]) | 0.1112 (+0.0063 [+0.0002, +0.0128]) |
| full (40) | dyn+x | 0.1692 (+0.0022 [-0.0049, +0.0100]) | 0.1019 (+0.0071 [-0.0013, +0.0158]) | 0.1000 (+0.0168 [+0.0098, +0.0246]) | 0.1004 (+0.0214 [+0.0145, +0.0292]) | 0.1157 (+0.0108 [+0.0028, +0.0195]) |
| full (40) | both+x | 0.1734 (+0.0065 [+0.0003, +0.0136]) | 0.0952 (+0.0004 [-0.0054, +0.0064]) | 0.0879 (+0.0047 [-0.0004, +0.0105]) | 0.0878 (+0.0087 [+0.0038, +0.0147]) | 0.1121 (+0.0073 [-0.0002, +0.0149]) |
| compact (14) | dyn+x | 0.1688 (+0.0019 [-0.0057, +0.0098]) | 0.1023 (+0.0075 [-0.0009, +0.0160]) | 0.0998 (+0.0166 [+0.0095, +0.0246]) | 0.1001 (+0.0211 [+0.0144, +0.0291]) | 0.1150 (+0.0102 [+0.0022, +0.0175]) |
| compact (14) | both+x | 0.1735 (+0.0066 [+0.0005, +0.0132]) | 0.0947 (-0.0002 [-0.0066, +0.0059]) | 0.0871 (+0.0039 [-0.0013, +0.0097]) | 0.0870 (+0.0080 [+0.0031, +0.0137]) | 0.1104 (+0.0056 [-0.0012, +0.0121]) |
| text only (14) | dyn+x | 0.1691 (+0.0022 [-0.0049, +0.0100]) | 0.1038 (+0.0090 [+0.0006, +0.0179]) | 0.1012 (+0.0180 [+0.0107, +0.0262]) | 0.1018 (+0.0227 [+0.0156, +0.0309]) | 0.1159 (+0.0110 [+0.0029, +0.0195]) |
| text only (14) | both+x | 0.1730 (+0.0061 [-0.0001, +0.0130]) | 0.0948 (-0.0001 [-0.0065, +0.0060]) | 0.0873 (+0.0041 [-0.0010, +0.0100]) | 0.0870 (+0.0079 [+0.0028, +0.0139]) | 0.1112 (+0.0064 [-0.0009, +0.0140]) |
| events only (26) | dyn+x | 0.1626 (-0.0043 [-0.0114, +0.0027]) | 0.0972 (+0.0024 [-0.0061, +0.0109]) | 0.0959 (+0.0127 [+0.0065, +0.0198]) | 0.0960 (+0.0170 [+0.0107, +0.0237]) | 0.1154 (+0.0106 [+0.0038, +0.0178]) |
| events only (26) | both+x | 0.1662 (-0.0008 [-0.0064, +0.0047]) | 0.0901 (-0.0047 [-0.0104, +0.0008]) | 0.0847 (+0.0016 [-0.0032, +0.0065]) | 0.0847 (+0.0057 [+0.0010, +0.0105]) | 0.1109 (+0.0061 [+0.0000, +0.0129]) |
| textdev (4, post hoc) | dyn+x | 0.1638 (-0.0032 [-0.0110, +0.0046]) | 0.0997 (+0.0049 [-0.0033, +0.0132]) | 0.0982 (+0.0150 [+0.0083, +0.0225]) | 0.0985 (+0.0195 [+0.0128, +0.0268]) | 0.1149 (+0.0100 [+0.0026, +0.0172]) |
| textdev (4, post hoc) | both+x | 0.1669 (-0.0001 [-0.0061, +0.0067]) | 0.0914 (-0.0034 [-0.0094, +0.0023]) | 0.0866 (+0.0034 [-0.0012, +0.0087]) | 0.0863 (+0.0072 [+0.0022, +0.0126]) | 0.1107 (+0.0059 [+0.0000, +0.0118]) |

Consensus-only Brier: t0 0.1670 (n=1,797), 90 0.0948 (1,468), 30 0.0832 (1,812), 7 0.0790 (1,813), single_quarter 30 0.1048 (814).
`results_table.md` adds full_year 30 and not_revised 30. The smoke test (fold 2019 only, 30 days, n=479) gave consensus 0.0931 and
dyn+x 0.1103.

How to read these results:
- **Resolution.** At 30 days dyn+x has resolution 0.0652 (full) and 0.0638 (text), against 0.0717 for dynamic. The extra columns
  remove information rather than add it.
- **By fold.** The full block is worse than dynamic in every fold at 30 days (2019 +0.0020, 2020 +0.0030, 2021 +0.0009,
  2022 +0.0125).
- **Encompassing at 30 days.** The dyn+x weight is 0.41 [0.20, 0.62], against 0.44 for dynamic. The block adds nothing to what
  the consensus already carries.
- **The univariate signs agree with Lazy Prices.** On claims issued 2016-2018, which are training-only for every selection fold,
  the AUC at 30 days is 0.60 for `tx_cos`, 0.57 for `tx_cos_idf` and 0.40 for `tx_d_netdown`. None of this carries over out of
  sample.
- **A partial explanation (post hoc).** The similarity levels are partly company fingerprints: the between-company share of
  variance is 0.40-0.60 for cos/jac/new, against 0.05-0.20 for the change measures. Dropping the levels (`textdev`) reduces the harm
  (0.0982 vs 0.1000-0.1012), but the result still does not reach dynamic.

## Runtime (CPU, OMP_NUM_THREADS=1, at most 2 processes)
| step | time |
|---|---|
| build_events | 3 s |
| build_text | 18 s (3.6 GB peak RSS) |
| build_features | under 1 s per variant |
| smoke test | 6 s |
| full train (5 models x 4 folds) | 112 s |
| each ablation train (3 models) | 54-60 s |
| each eval | 2-5 s |

Total compute is about 7 minutes.

## Caveats and doubts
- Risk Factors are missing from the processed layer. `safe_harbor` is only a stand-in.
- 8-K items carry no content. 5.02 mixes routine appointments with departures; 7.01 and 8.01 are catch-alls; 4.02 occurs once in the
  sample.
- The `(t0, tau]` counts grow with elapsed time. The models also see `days_since_t0`, so the incremental signal is a rate.
- The 2020 COVID language shift lowered similarity for nearly every company at once, and it sits in the training data of the later
  folds.
- Five variants were tried on the same selection folds; `textdev` was designed after seeing the other four. Any small gain would
  have needed the confirmation folds, which were not read.
- The `tx_*` columns get no monotone constraint in the full-year model (`MONO.get(c, 0)`).

## How to run
```
RUNS=<RUNS>
PY=<REPO>/src/predict/.venv/bin/python
cd $RUNS/experiments/textevt
OMP_NUM_THREADS=1 $PY -I build_events.py --zip <REPO>/ingest_outputs/sec_bulk/submissions_20261104.zip --runs $RUNS
OMP_NUM_THREADS=1 $PY build_text.py --runs $RUNS
OMP_NUM_THREADS=1 $PY build_features.py --runs $RUNS            # plus --variant compact|text|events|textdev
# smoke test (one fold, two models)
cd $RUNS/bench && OMP_NUM_THREADS=1 $PY train.py --alias textevt --years 2019 --models consensus dyn+x --extra $RUNS/outputs/textevt/features.parquet --output-dir $RUNS/outputs/textevt/smoke
# full selection-fold run and eval
OMP_NUM_THREADS=1 $PY train.py --alias textevt --years 2019 2020 2021 2022 --models consensus dynamic both dyn+x both+x --extra $RUNS/outputs/textevt/features.parquet
OMP_NUM_THREADS=1 $PY eval.py --alias textevt --encompass dyn+x both+x
# ablations
$RUNS/experiments/textevt/run_variants.sh compact text events textdev
```
Logs: `RUNS/logs/textevt/`. Predictions and metrics: `RUNS/outputs/textevt/` (the full run) and `RUNS/outputs/textevt/<variant>/`.
