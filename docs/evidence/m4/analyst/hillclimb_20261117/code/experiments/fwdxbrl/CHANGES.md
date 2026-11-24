# Experiment T1-3 `fwdxbrl`: forward-looking XBRL indicators (no analyst data)

Research only, development data, **selection folds 2019-2022 only** (`train.py --years 2019 2020 2021 2022`). The confirmation
split was never evaluated or read. No LLM calls, no network. Licensed columns are not in any file I wrote (the harness's
`pred.parquet` carries its usual `c_*` KEEP columns inside RUNS/outputs, the same as `base`).

**Verdict:** the hypothesis is not supported in this harness. Every variant makes the no-analyst model worse (dyn+x 30 d all
0.0992-0.1021 against dynamic 0.0952), and none beats the consensus model with or without analyst data. A placebo block (each
company gets another company's facts) does exactly the same damage (0.1019), so the loss comes from adding features to the
full-year model, not from what these features say. The only sign of real information is an in-sample residual signal for
single-quarter claims at 30 days, and that signal did not carry over to out-of-fold Brier (v5).

## What I built (RUNS/experiments/fwdxbrl/)
- `extract_facts.py`: reads `ingest_outputs/sec_bulk/companyfacts_20261104.zip` **in place** (zipfile + json only, `python -I`,
  scripts kept outside the data directory, nothing extracted to disk or into the repo). It reads only the 155 CIKs in
  `cache/claims.parquet` (504 MB of JSON, 2 s), checks that each file's `cik` field matches its name, and writes
  `facts_all.parquet` (46,502 instant USD rows; one EUR row dropped; no duration rows) and `facts_first.parquet` (23,310 rows): the
  **first-filed** value per (cik, tag, period end), i.e. min `filed`, with ties going to the non-amended form and then the smallest
  accession. There were 0 same-day value conflicts. `known` = that filed date.
- `features.py`: the per-snapshot block (119,129 sids). It writes `diag.parquet` (every column plus the known date of each
  component) and the feature blocks below. `--placebo-seed` builds the placebo control and `--limit-claims` is for the smoke test.
- `subset_eval.py`: results on companies that report RPO or contract liabilities (point in time), from `pred.parquet` joined to `diag`.
- `diagnostics.py`: Brier per fold and kind, block-in-single-quarter-model-only results derived without refitting, and residual information.
- `summary.py`: prints the table below from `metrics_selection.json`.

### Tags found (us-gaap, companies among the 155 with any first-filed fact)
AccountsReceivableNetCurrent 138, InventoryNet 121, DeferredRevenueCurrent 92, ContractWithCustomerLiabilityCurrent 82,
ContractWithCustomerLiability 69, DeferredRevenueNoncurrent 48, DeferredRevenue 47, RevenueRemainingPerformanceObligation 46,
ContractWithCustomerLiabilityNoncurrent 41 (added so that current and noncurrent can be summed). CWCL and RPO facts start
2018-04 (ASC 606). Revenue for ratios comes from `cache/quarters.parquet` (first-reported quarters with known dates), not from companyfacts.

### Features (`fx_*`; growth = 100 ln(x_t / x_t-1), so a gap between two growths = the log change of their ratio)
- Contract liabilities (CL). The candidate series, in priority order: CWCL total; CWCL current+noncurrent (summed only where both
  exist for the same end); CWCL current; DeferredRevenue total; DR current+noncurrent; DR current. At each tau the series with the
  latest period end known by tau wins; a tie goes to the series that also has a year-earlier value known by tau, then to priority.
  Level and YoY always come from the same series. Features: `fx_cl_to_rev` (CL / revenue of the quarter ending at the same date,
  falling back to the latest quarter known), `fx_cl_yoy`, `fx_cl_gap` (CL growth − revenue growth of the matched quarter).
- RPO: `fx_rpo_to_rev`, `fx_rpo_yoy`, `fx_rpo_to_thr` (RPO / threshold per quarter for level claims, i.e. threshold/4 for full-year claims).
- `fx_ar_gap`, `fx_inv_gap`: receivables or inventory growth − revenue growth of the matched quarter (Lev-Thiagarajan style).
- `fx_has_cl/rpo/ar/inv`: the company has reported the tag **by tau** (point in time, not "ever").
- `fx_cl_req`, `fx_rpo_req`: CL or RPO growth − the growth the claim still needs (cache `o_req_growth`, in log units).
- The year-earlier value is the same series' end within 20 days of end − 365, known by tau. Revenue quarters match within 10
  days (98% of balance-sheet ends match a revenue quarter exactly). Values older than 400 days at tau are stale and become NaN
  (the flag stays 1).
- Variants: **v1** `features.parquet` (the brief's list: 4 flags + 8 values); **v2** = v1 + `fx_cl_req`, `fx_rpo_req`; **v3** CL/RPO
  only; **v4** changes only (no flags, no level ratios: a test of whether stable company characteristics make the model overfit); **v5**
  post hoc, **selected on these same folds** from the residual diagnostic (`fx_has_rpo`, `fx_cl_yoy`, `fx_cl_gap`, `fx_ar_gap`), so
  optimistic by construction; **placebo** = v1 built from another company's facts and revenue (a derangement of the 155 CIKs, seed 7).

### Coverage (point in time)
Share of the selection-fold evaluation snapshots that have a consensus (30 d: n=1,812; 90 d: n=1,468):

| point | has CL | CL value | CL YoY | has RPO | RPO value | RPO YoY | AR gap | inventory gap |
|---|---|---|---|---|---|---|---|---|
| 30 | 79.0% | 69.2% | 62.3% | 31.6% | 26.2% | 20.9% | 84.9% | 68.4% |
| 90 | 78.8% | 69.1% | 61.4% | 32.1% | 26.7% | 22.0% | 83.7% | 70.2% |

Over all 3,926 development claims at 30 d: has CL 73.8%, CL value 64.5%, has RPO 22.4%, RPO value 18.1%. RPO is 0% before 2018. The
point-in-time flags differ a lot from "ever reported" flags: for example, 28.5% of claims had a CWCL fact known by t0, but 48.1% of claims belong to a company that reports CWCL at some date.

## Point-in-time argument
1. Every fact's `known` is the EDGAR **filing date of the first filing that reported that value** (min `filed` over all filings
   listing the (tag, end)). EDGAR stamps a filing accepted after 17:30 ET with the next business day, so `filed` is on or after the
   acceptance date and never before the value became public. This is the same date convention as the cache (`quarters.known` =
   XBRL filing date, compared with `<= tau`).
2. At snapshot tau only facts with known <= tau are used: the latest value, its year-earlier value, the matched revenue quarter
   and that quarter's prior-year quarter each need known <= tau. Later restatements are ignored (first-filed values only). Facts
   filed after tau, including the 2025-26 facts in the 2026-11-04 snapshot, never reach a feature. I spot-checked Cisco at
   tau 2023-01-16: the block uses the 2022-10-29 balance sheet (filed 2022-11-22) and not the 2023-01-28 one (filed 2023-02-21).
3. Missingness flags are "reported by tau", not "ever reported". Using "ever" would leak future disclosure: CWCL and RPO appear only from 2018.
4. `fwdxbrl_known` = the latest known date of every component a row's features used (NaT if none). `features.py` asserts all
   component known dates are <= tau, and the harness asserted `fwdxbrl_known <= tau` for all 119,129 sids in every run.
5. The `frame` and `fy/fp` fields of companyfacts are not used, because they are assigned with hindsight or describe the filing.
   Periods come from the fact's own `end` date. Only development claims' CIKs are read, and no label store or held-out file is touched.

## Results: selection folds 2019-2022, snapshots with a consensus (eval.py, 1000 company-cluster bootstraps)
The baseline was reproduced exactly in every run (30 d all: consensus 0.0832, dynamic 0.0952, both 0.0846).

| alias (variant) | group, days | n | cons | dynamic | dyn+x | dyn+x − cons [95% CI] | both | both+x | both+x − cons [95% CI] |
|---|---|---|---|---|---|---|---|---|---|
| fwdxbrl (v1) | all t0 | 1797 | 0.1670 | 0.1616 | 0.1632 | -0.0038 [-0.0121, +0.0039] | 0.1665 | 0.1715 | +0.0045 [-0.0027, +0.0121] |
| fwdxbrl (v1) | all 90 | 1468 | 0.0948 | 0.0969 | 0.1043 | +0.0095 [+0.0005, +0.0179] | 0.0897 | 0.0923 | -0.0025 [-0.0084, +0.0037] |
| fwdxbrl (v1) | all 30 | 1812 | 0.0832 | 0.0952 | 0.1019 | +0.0187 [+0.0125, +0.0262] | 0.0846 | 0.0865 | +0.0034 [-0.0012, +0.0084] |
| fwdxbrl (v1) | all 7 | 1813 | 0.0790 | 0.0957 | 0.1024 | +0.0234 [+0.0171, +0.0304] | 0.0843 | 0.0862 | +0.0072 [+0.0028, +0.0119] |
| fwdxbrl (v1) | single_quarter 30 | 814 | 0.1048 | 0.1145 | 0.1146 | +0.0097 [+0.0031, +0.0172] | 0.1112 | 0.1105 | +0.0057 [-0.0001, +0.0123] |
| fwdxbrl (v1) | full_year 30 | 998 | 0.0655 | 0.0795 | 0.0915 | +0.0260 [+0.0152, +0.0374] | 0.0630 | 0.0670 | +0.0015 [-0.0064, +0.0095] |
| fwdxbrl_v2 | all t0 | 1797 | 0.1670 | 0.1616 | 0.1635 | -0.0035 [-0.0118, +0.0046] | 0.1665 | 0.1726 | +0.0056 [-0.0018, +0.0131] |
| fwdxbrl_v2 | all 90 | 1468 | 0.0948 | 0.0969 | 0.1049 | +0.0101 [+0.0012, +0.0185] | 0.0897 | 0.0933 | -0.0015 [-0.0077, +0.0047] |
| fwdxbrl_v2 | all 30 | 1812 | 0.0832 | 0.0952 | 0.1021 | +0.0189 [+0.0126, +0.0265] | 0.0846 | 0.0872 | +0.0041 [-0.0004, +0.0091] |
| fwdxbrl_v2 | all 7 | 1813 | 0.0790 | 0.0957 | 0.1027 | +0.0236 [+0.0174, +0.0306] | 0.0843 | 0.0867 | +0.0077 [+0.0033, +0.0123] |
| fwdxbrl_v2 | single_quarter 30 | 814 | 0.1048 | 0.1145 | 0.1152 | +0.0103 [+0.0033, +0.0177] | 0.1112 | 0.1109 | +0.0060 [+0.0004, +0.0125] |
| fwdxbrl_v3 | all t0 | 1797 | 0.1670 | 0.1616 | 0.1629 | -0.0041 [-0.0117, +0.0036] | 0.1665 | 0.1679 | +0.0009 [-0.0052, +0.0078] |
| fwdxbrl_v3 | all 90 | 1468 | 0.0948 | 0.0969 | 0.1021 | +0.0073 [-0.0015, +0.0154] | 0.0897 | 0.0923 | -0.0026 [-0.0088, +0.0037] |
| fwdxbrl_v3 | all 30 | 1812 | 0.0832 | 0.0952 | 0.0992 | +0.0161 [+0.0097, +0.0228] | 0.0846 | 0.0860 | +0.0028 [-0.0019, +0.0075] |
| fwdxbrl_v3 | all 7 | 1813 | 0.0790 | 0.0957 | 0.0996 | +0.0205 [+0.0143, +0.0271] | 0.0843 | 0.0861 | +0.0071 [+0.0020, +0.0120] |
| fwdxbrl_v3 | single_quarter 30 | 814 | 0.1048 | 0.1145 | 0.1152 | +0.0104 [+0.0038, +0.0170] | 0.1112 | 0.1107 | +0.0059 [+0.0006, +0.0120] |
| fwdxbrl_v4 | all t0 | 1797 | 0.1670 | 0.1616 | 0.1631 | -0.0039 [-0.0119, +0.0036] | 0.1665 | 0.1723 | +0.0054 [-0.0018, +0.0125] |
| fwdxbrl_v4 | all 90 | 1468 | 0.0948 | 0.0969 | 0.1042 | +0.0094 [-0.0001, +0.0184] | 0.0897 | 0.0924 | -0.0024 [-0.0086, +0.0038] |
| fwdxbrl_v4 | all 30 | 1812 | 0.0832 | 0.0952 | 0.1012 | +0.0181 [+0.0116, +0.0257] | 0.0846 | 0.0867 | +0.0035 [-0.0010, +0.0086] |
| fwdxbrl_v4 | all 7 | 1813 | 0.0790 | 0.0957 | 0.1018 | +0.0227 [+0.0164, +0.0297] | 0.0843 | 0.0860 | +0.0069 [+0.0025, +0.0114] |
| fwdxbrl_v4 | single_quarter 30 | 814 | 0.1048 | 0.1145 | 0.1150 | +0.0102 [+0.0035, +0.0178] | 0.1112 | 0.1110 | +0.0062 [+0.0009, +0.0127] |
| fwdxbrl_v5 (post hoc) | all t0 | 1797 | 0.1670 | 0.1616 | 0.1635 | -0.0035 [-0.0112, +0.0042] | 0.1665 | 0.1709 | +0.0039 [-0.0022, +0.0105] |
| fwdxbrl_v5 (post hoc) | all 90 | 1468 | 0.0948 | 0.0969 | 0.1047 | +0.0099 [+0.0005, +0.0184] | 0.0897 | 0.0923 | -0.0025 [-0.0088, +0.0039] |
| fwdxbrl_v5 (post hoc) | all 30 | 1812 | 0.0832 | 0.0952 | 0.1010 | +0.0179 [+0.0115, +0.0246] | 0.0846 | 0.0863 | +0.0031 [-0.0014, +0.0079] |
| fwdxbrl_v5 (post hoc) | all 7 | 1813 | 0.0790 | 0.0957 | 0.1011 | +0.0221 [+0.0154, +0.0287] | 0.0843 | 0.0858 | +0.0068 [+0.0022, +0.0113] |
| fwdxbrl_v5 (post hoc) | single_quarter 30 | 814 | 0.1048 | 0.1145 | 0.1157 | +0.0109 [+0.0047, +0.0170] | 0.1112 | 0.1117 | +0.0069 [+0.0016, +0.0125] |
| fwdxbrl_placebo | all t0 | 1797 | 0.1670 | 0.1616 | 0.1683 | +0.0013 [-0.0072, +0.0095] | 0.1665 | 0.1706 | +0.0037 [-0.0035, +0.0116] |
| fwdxbrl_placebo | all 90 | 1468 | 0.0948 | 0.0969 | 0.1039 | +0.0091 [-0.0002, +0.0182] | 0.0897 | 0.0950 | +0.0002 [-0.0060, +0.0063] |
| fwdxbrl_placebo | all 30 | 1812 | 0.0832 | 0.0952 | 0.1019 | +0.0187 [+0.0117, +0.0268] | 0.0846 | 0.0891 | +0.0060 [+0.0016, +0.0111] |
| fwdxbrl_placebo | all 7 | 1813 | 0.0790 | 0.0957 | 0.1024 | +0.0234 [+0.0162, +0.0314] | 0.0843 | 0.0897 | +0.0107 [+0.0059, +0.0158] |
| fwdxbrl_placebo | single_quarter 30 | 814 | 0.1048 | 0.1145 | 0.1158 | +0.0110 [+0.0035, +0.0186] | 0.1112 | 0.1119 | +0.0071 [+0.0013, +0.0133] |

Full-year at 30 d, dyn+x: v1 0.0915, v2 0.0914, v3 0.0862, v4 0.0900, v5 0.0891, placebo 0.0904, against dynamic 0.0795. The damage
is in the full-year model. Full eval tables: `RUNS/logs/fwdxbrl/run_<v>_stdout.log` and `RUNS/outputs/<alias>/metrics_selection.json`.

**Block in the single-quarter model only** (derived without refitting: `predict_pair` fits the full-year and single-quarter models
separately, so full-year rows of `dynamic` plus single-quarter rows of `dyn+x` are exactly what a refit would give). At 30 d all,
dynq+x is 0.0952 (v1), 0.0955 (v2), 0.0955 (v3), 0.0954 (v4), 0.0957 (v5) and 0.0958 (placebo), against dynamic 0.0952 and consensus
0.0832 (v1: +0.0121 [+0.0059, +0.0191]). bothq+x is 0.0843 (v1, +0.0012 vs consensus, CI includes 0), 0.0845, 0.0844, 0.0846, 0.0849
and 0.0850, against both 0.0846. Neutral at best.

## Subset: companies that report RPO or contract liabilities by tau (selection folds, with consensus; v1)
Every RPO reporter also reports a CL tag, so this subset equals "has CL".

| subset, group | days | n (companies) | cons | dyn | dyn+x | both | both+x | dyn+x − cons | both+x − cons | dyn+x − dyn | both+x − both |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CL or RPO, all | 30 | 1432 (97) | 0.0851 | 0.0954 | 0.1029 | 0.0853 | 0.0887 | +0.0178 [+0.0104, +0.0259] | +0.0037 [-0.0014, +0.0093] | +0.0075 [+0.0034, +0.0120] | +0.0034 [+0.0007, +0.0066] |
| CL or RPO, single quarter | 30 | 698 (62) | 0.1052 | 0.1117 | 0.1118 | 0.1090 | 0.1086 | +0.0066 [+0.0005, +0.0127] | +0.0034 [-0.0020, +0.0091] | +0.0000 [-0.0038, +0.0042] | -0.0004 [-0.0046, +0.0046] |
| CL or RPO, full year | 30 | 734 (80) | 0.0659 | 0.0799 | 0.0944 | 0.0629 | 0.0698 | +0.0285 [+0.0158, +0.0425] | +0.0039 [-0.0063, +0.0138] | +0.0145 [+0.0073, +0.0222] | +0.0069 [+0.0023, +0.0115] |
| CL or RPO, all | 90 | 1157 (94) | 0.0926 | 0.0951 | 0.1041 | 0.0878 | 0.0917 | +0.0115 [+0.0006, +0.0225] | -0.0009 [-0.0081, +0.0066] | +0.0089 [+0.0032, +0.0152] | +0.0039 [-0.0000, +0.0082] |
| RPO, all | 30 | 572 (35) | 0.0575 | 0.0672 | 0.0762 | 0.0566 | 0.0604 | +0.0187 [+0.0078, +0.0330] | +0.0029 [-0.0040, +0.0101] | +0.0090 [+0.0032, +0.0164] | +0.0038 [-0.0006, +0.0091] |
| RPO, single quarter | 30 | 273 (21) | 0.0662 | 0.0751 | 0.0724 | 0.0718 | 0.0691 | +0.0062 [+0.0002, +0.0148] | +0.0029 [-0.0027, +0.0112] | -0.0028 [-0.0090, +0.0046] | -0.0027 [-0.0097, +0.0055] |
| neither, all | 30 | 380 (30) | 0.0760 | 0.0943 | 0.0980 | 0.0820 | 0.0784 | +0.0220 [+0.0059, +0.0368] | +0.0023 [-0.0099, +0.0139] | +0.0037 [-0.0048, +0.0116] | -0.0036 [-0.0114, +0.0033] |

On the CL-or-RPO subset at 30 d, dyn+x − cons is +0.0182 (v2), +0.0158 (v3), +0.0174 (v4), +0.0166 (v5) and +0.0170 (placebo); both+x
− cons is +0.0047, +0.0029, +0.0039, +0.0033 and +0.0054. The only place the real block beats the placebo is single-quarter claims of RPO
reporters: dyn+x − dyn is -0.0028 for the real block against +0.0036 [+0.0004, +0.0079] for the placebo. That cell has 21 companies,
and the real block's own interval includes 0. Everything is in `RUNS/outputs/<alias>/subset_selection.json`.

## Diagnostics (`diagnostics.py`, `RUNS/outputs/fwdxbrl/diagnostics_selection.json`)
- **By fold, full-year claims at 30 d** (dyn+x − dynamic, v1): 2019 +0.0242, 2020 +0.0080, 2021 +0.0036, 2022 +0.0113. Placebo:
  +0.0207, +0.0187, +0.0077, +0.0004. Single-quarter by fold: v1 -0.0017 to +0.0036, placebo -0.0021 to +0.0029. Fold 2019 trains only on claims
  resolved before 2018, when no RPO or CWCL exists.
- **Residual information** (in sample): logit(fulfilled) on logit(p_dynamic, out of fold) plus one standardised, winsorised
  feature at a time, with 200 company-cluster bootstraps. For single-quarter claims at 30 d the intervals exclude 0 for
  `fx_cl_yoy` +0.38 [+0.07, +0.71], `fx_cl_gap` +0.36 [+0.04, +0.63], `fx_cl_req` +0.43 [+0.10, +0.73], `fx_has_rpo` +0.47
  [+0.16, +0.78] and `fx_ar_gap` -0.31 [-0.60, -0.13]; these signs match the theory (CL growth is good, receivables growing faster
  than revenue is bad). Single-quarter at 90 d: `fx_has_rpo` +0.44 [+0.08, +0.85]. Full-year at 30 d: `fx_inv_gap` +0.32 [+0.10,
  +0.66]. Nothing else, and nothing for full-year at 90 d. That is 7 of 56 intervals, against about 3 expected by chance. v5, which
  used exactly the four single-quarter 30-d features, did not improve out-of-fold Brier (single-quarter 30 d: 0.1157 against dynamic 0.1145).

## Runtime
Extraction 2 s. Feature build 7 s (placebo 9 s). Each harness run (5 models × 4 folds, OMP_NUM_THREADS=1) took 92-105 s, with at
most 2 processes at once. eval.py takes about 2 s, `subset_eval.py` about 1 s per alias, `diagnostics.py` about 10 s. Six harness
runs in all (v1-v5 and placebo) plus a 1-fold smoke run.

## Caveats and doubts
- **The harness's `dyn+x` adds a block to the full-year model too, and that model is hurt by any extra features**: the placebo did
  the same damage. Any block tested this way will look worse on full-year claims whatever its content. Compare new blocks against a
  placebo, or with the block in the single-quarter model only, or regularise the full-year model when adding features.
- Power is low exactly where the hypothesis points. RPO disclosure starts with ASC 606 (2018), so fold 2019 never sees RPO in
  training and fold 2020 barely does. Only 35 companies with RPO (21 with single-quarter claims) are in the evaluation.
- At adoption, deferred revenue (DR) gives way to contract liabilities (CWCL). YoY growth always stays within one series, but the
  level ratios can jump when a company switches.
- Companyfacts holds only standard-taxonomy, non-dimensional facts. A company that tags deferred revenue with an extension element
  counts as "not reported"; missing does not mean zero.
- The residual diagnostic is in sample and involves multiple tests. v5 was selected on these same folds, so its (null) result is
  already optimistic.
- `filed` is a date, not an acceptance time. A filing accepted during day tau counts as known at tau, the same convention as the cache.

## How to run (from RUNS; Python = src/predict/.venv/bin/python; OMP_NUM_THREADS=1)
```
python -I experiments/fwdxbrl/extract_facts.py --zip <repo>/ingest_outputs/sec_bulk/companyfacts_20261104.zip \
    --claims cache/claims.parquet --out-dir outputs/fwdxbrl --log logs/fwdxbrl/extract_$(date +%Y%m%d_%H%M%S).log
python -I experiments/fwdxbrl/features.py --cache-dir cache --facts outputs/fwdxbrl/facts_first.parquet \
    --out-dir outputs/fwdxbrl --log logs/fwdxbrl/features_$(date +%Y%m%d_%H%M%S).log      # add --placebo-seed 7 --out-dir outputs/fwdxbrl/placebo
# smoke test (done: 300 claims, 1 fold, passes the harness known-date check)
python -I experiments/fwdxbrl/features.py ... --out-dir outputs/fwdxbrl_smoke --limit-claims 300
cd bench && python train.py --alias fwdxbrl_smoke --years 2019 --models consensus dyn+x --extra ../outputs/fwdxbrl/features.parquet && python eval.py --alias fwdxbrl_smoke --bootstrap 100
# full selection run (v1; the other variants use --alias fwdxbrl_v2..v5 / fwdxbrl_placebo with the matching features_v*.parquet)
python train.py --alias fwdxbrl --years 2019 2020 2021 2022 --models consensus dynamic both dyn+x both+x --extra ../outputs/fwdxbrl/features.parquet
python eval.py --alias fwdxbrl
cd .. && python -I experiments/fwdxbrl/subset_eval.py --aliases fwdxbrl fwdxbrl_v2 fwdxbrl_v3 fwdxbrl_v4 fwdxbrl_v5 fwdxbrl_placebo --diag outputs/fwdxbrl/diag.parquet
python -I experiments/fwdxbrl/diagnostics.py
```
The final `features.py` reproduces every evaluated block (v1-v5) and `diag.parquet` exactly (checked with `DataFrame.equals`).
