# Lab notebook: beat the analysts' consensus (development only)

Started: see file name. Branch: longtimenos/predict-analyst-benchmark. Seeds (1, 2, 3); folds dataset.folds (test years 2019-2024).

## Discipline
- Selection on folds 2019-2022 only. Folds 2023-2024 = confirmation set, read once at the end.
- Primary (ADR-0041): 30 days before the release, all claims with a consensus, Brier vs consensus-only, company-clustered CI.
- Report every variant. No held-out read. I/B/E/S development pull only (statpers <= 2024-12-19).

## Baseline (all folds, already seen): analyst_base_20261117_r1
- 30d all w/ consensus (2,457 claims): consensus 0.0849, dynamic 0.0933, both 0.0823.

## Plan
Diagnostics D1-D4 -> Tier 2 features (sandbagging, peers' outcomes) + Tier 1 (T1-1 cross-target guidance, T1-2 revenue forecast
engine, T1-3 forward XBRL, T1-4 text/8-K, T1-5 TabPFN) -> P2 (strong consensus, residual init_score, logit stack) -> scenario grid.

## Log
- 16:18 Cache built (cache/): 3,926 claims, 119,129 snapshots, 117,194 with consensus; code a1a5913; held-out log 0/0.
- 16:20 Harness (bench/harness.py, train.py, eval.py). Base on SELECTION folds 2019-2022, 30d all w/ consensus (1,812 claims):
  consensus 0.0832, dynamic 0.0952 (+0.0120 [+0.0059,+0.0191]), both 0.0846 (+0.0015 [-0.0031,+0.0066]).
  90d: both-cons -0.0052 [-0.0112,+0.0006] (NOT significant on selection folds; the pooled 90/180d wins leaned on 2023-24).
  CAVEAT: 2023-24 were seen pooled before the split was declared -> confirmation set is not pristine; prospective set is the clean test.
  Decomposition 30d (brier/rel/res/unc): consensus .0832/.0058/.0862/.1638; dynamic .0952/.0032/.0717; both .0846/.0033/.0811.
  => P1 gap is RESOLUTION (information), not calibration. Consensus model has REL slack .0058 (a stronger benchmark exists).
  Encompassing 30d (in-sample logit weights): dynamic .44 [.23,.66], consensus .91 [.69,1.12] -> dynamic NOT encompassed;
  both .62 [.36,.91] vs consensus .68 [.42,.93] -> the LightGBM 'both' under-uses the consensus: stacking/residual has room (P2).
- 16:26 T2-5 peerout (peers' guidance outcomes, dev only): no effect (30d dyn+x .0956 vs dyn .0952); coverage only 18% of snapshots.
- 16:27 T2-4 sandbag v1 (raw profile, 15 feats): WORSE (30d dyn+x .1110; RES .0717->.0555). Diagnosis (fold 2021, FY): train Brier
  .0722->.0613, test .0578->.0640 = overfit; sb_n_kind train mean 4.6 vs test 17.9 (profiles from few claims in training = noise).
- 16:32 T2-4 sandbag v2 (shrunk to pooled rate known by tau, K=5, 2 feats): still worse (30d .0978 vs .0952; FY .0839 vs .0795).
  => abandon: company track record beyond t0 track features does not generalise here.
- 16:31 P2 logit stack (3 params on calib year): 90d all -0.0056 [-0.0085,-0.0028] BEATS; 30d all -0.0019 [-0.0042,+0.0004];
  30d FY -0.0045 [-0.0086,-0.0006] BEATS; 7d Q +0.0040 (consensus better). stack_h (horizon x kind interactions) worse (overfit).
- 16:36 Stronger consensus features (hi/lo/share above/z/mean-vs-med): cons+x .0847 vs consensus .0832 at 30d -> no stronger
  benchmark from these; the plain consensus-only model is not handicapped. both+consx worse than both.
- 16:40 P3 scenarios (selection folds, 142 cells, BH within model): dynamic (NO analyst data) beats consensus at 90d Q/small firms
  -0.0111 [-0.0216,-0.0039] (148 claims, q .036) and 90d FY/revised -0.0184 [-0.0382,-0.0012] (555, q .073). Stack wins in many FY
  cells (revised at 7/30/90; FY at 30/90; high size; low dispersion). TODO robustness: consensus staleness (monthly statpers) ->
  split by c_age_days (fresh vs stale consensus) before claiming the 'revised' wins.
- 16:44 Staleness check (c_age_days <= 10 = fresh monthly consensus). 30d FY revised: dyn-cons fresh +0.0205 [-0.0037,+0.0474],
  stale -0.0174 [-0.0388,+0.0008]; 90d FY revised: dyn fresh +0.0021, stale -0.0280 [-0.0518,-0.0058]. => the no-analyst wins on
  revised FY guidance are a monthly-summary staleness artifact. Stack 90d FY revised wins even when fresh: -0.0108 [-0.0175,-0.0041].
- 16:50 Usage limit hit mid-run; the five Tier 1 subagents stopped and were resumed after the reset.
- 16:54 P2 residual boosting (init_score = OOF consensus logit, 200 trees, Platt): 90d all -0.0039 [-0.0077,-0.0002]; 30d -0.0013
  [-0.0046,+0.0022]; FY 90d -0.0063 [-0.0123,-0.0010]. Slightly weaker than the 3-parameter logit stack -> stack stays best for P2.
- 16:58 T1-4 textevt (subagent; vetted: baseline reproduced .0952/.0846, PIT check passed, no confirmation read): NEGATIVE.
  30d all dyn+x .1000 (+.0168 vs cons) vs dynamic .0952; worse in all 4 folds; events-only neutral (.0127 vs .0120); text-only worst.
  Risk Factors section absent from processed layer (safe_harbor used as stand-in). Similarity ~ company fingerprint (40-60% between-
  company variance); 2020 COVID wording shift. 5 variants run (last one post hoc), all reported in experiments/textevt/CHANGES.md.
- 17:05 T1-3 fwdxbrl (subagent; vetted: baseline reproduced, PIT checked on all sids, no confirmation): NEGATIVE, every variant
  (v1-v5) worse for dyn+x (30d .0992-.1021 vs .0952). KEY: a PLACEBO block (other companies' facts) does the same damage -> the
  full-year model is hurt by ANY extra features (FY dyn+x .0862-.0915 vs .0795); block in the Q model only = neutral (.0952-.0958).
  => harness fix: 'dynq+x' / 'bothq+x' (extra block in the single-quarter model only) + placebo controls for every block.
  RPO reporters (Q, 21 cos): dyn+x - dynamic -0.0028 [-0.0090,+0.0046] (placebo +0.0036): the only hint, not significant.
- 17:08 T1-1 xguide (subagent; vetted: baseline reproduced, 3,000-snapshot cut-off recompute 0 mismatches, no confirmation):
  t0 all dyn+x - cons -0.0157 [-0.0243,-0.0077] (consensus at t0 is stale/worse than base rate) and dyn+x - BASE -0.0082
  [-0.0147,-0.0018] (first model to beat the base rate at t0; FY t0 gain -0.0197; raise vs cut: FY fulfilment 85% vs 58%).
  90d both+x - cons -0.0105 [-0.0173,-0.0041] (vs both -0.0052). 30d: nothing (dyn+x .0951; both+x .0845).
  Why: by 30d only 4.5% of Q claims have any company guidance day > 1 week after t0 -> filings are silent before the release.
  TODO control: FY model with t0 features but no xguide (is the t0 gain just t0 features?); stack over (dyn+xguide, consensus).
- 17:12 Control: FY model + t0 features (no xguide) is much WORSE (FY 30d .1131 vs .0795; t0 .2064 vs .1973) -> the xguide gain is
  not a stand-in for t0 features; xguide improves FY at t0 (.1777), 90d (.0850) and 30d (.0777, still +.0122 vs consensus).
- 17:14 P2 stack_x = logit stack of (dynamic + xguide, consensus-only), 3 params on the calibration year (selection folds):
  HEADLINE 30d all -0.0034 [-0.0061,-0.0006] BEATS; 90d -0.0092 [-0.0125,-0.0060]; t0 -0.0103; FY 30d -0.0077 [-0.0128,-0.0032];
  FY 7d -0.0061 [-0.0108,-0.0017]; Q 30d +0.0019 (tie); Q 7d +0.0052 (consensus better); not revised 30d +0.0020 (tie).
  stack_h_x (horizon interactions) similar at 30d (-0.0035), better on Q 7d (+0.0002). Encompassing 30d: consensus weight -0.05
  [-0.51,+0.42] given stack_x. stack_x is a NEW model: confirmation folds 2023-24 are unseen for it.
- 17:20 T1-2 fcast (subagent; vetted: perturbation PIT test, drop-late bit-identical, bug found+fixed, pass-1 kept as superseded):
  NEGATIVE. 30d dyn+x .0963 (paired vs dynamic +0.0011 [-0.0021,+0.0045]); standalone srw AUC .811 vs consensus .902 (Q .594 vs .70).
  3 variants (V1 all, V2 z-only, V3 W=4). Post-hoc subgroup (not revised, 90d, V3) flagged as hypothesis only.

## FINAL CANDIDATES (declared 17:20, before any confirmation-fold metric is read)
- P1 (no analyst data): 'dyn+x' with the xguide block (dynamic + cross-target guidance), harness spec dyn+x.
- P2 (with analyst data): 'stack_x' = 3-parameter logit stack of (dyn+xguide, consensus-only), fitted on the calibration year.
  Secondary: 'stack_h_x' (horizon x kind interactions). TabPFN (T1-5) may be added as a candidate only from its selection-fold result.
- Reported against: consensus, dynamic, both, stack. Confirmation folds 2023-2024, read once.

## After the 17:20 declaration (selection folds only; confirmation still unread)
- 18:30 T1-5 TabPFN v2 per point (subagent; vetted: numbers recomputed from pred.parquet, my per-point rerun matches its p_tpf_cons /
  p_tpfnt_* to 2e-6, PIT asserts, tables assert label dates, no confirmation): P1 NOT met (TabPFN-dyn 30d +0.0094 vs cons).
  KEY: the consensus-only benchmark is weak. TabPFN on TIME+CONS alone (tpf_cons, raw) 30d .0770 vs LightGBM consensus .0832
  (-0.0061 [-0.0122,+0.0001]; seed 1 -0.0079 [-0.0139,-0.0021]); gain is calibration (REL .0009 vs .0058, RES .0864 vs .0862).
  Fixed-horizon LightGBM on the same features does not do it (+0.0045) -> the learner, not the fixed horizon. Best overall
  TabPFN-both nt raw 30d .0742 (vs tpf_cons -0.0028 [-0.0057,-0.0000]; nt chosen after a look at fold-2019 test claims).
  stack_x decomposition 30d: REL .0036 RES .0865 (consensus .0058/.0862) -> its 30d gain is mostly calibration. Must test against
  a recalibrated / stronger consensus benchmark before claiming P2.
- 18:36 NEW Tier 1 block 'price' (CRSP daily, ADR-0003 accepted source, local only): market-adjusted returns since t0 / last 20d /
  since period start / 60d before t0, industry-adjusted, market and industry returns, 60d vol; every window ends at the last close
  strictly before tau (asserted). Rationale: prices lead earnings (Beaver, Lambert & Morse 1980; Kothari & Sloan 1992).
  Diagnostic (selection-years pool 2016-2022): px_car_t0 AUC .66 at 90d, .65 at 30d; fulfilment by quintile .65 -> .88;
  corr with c_rel .14.
- 18:39 LightGBM snapshot models barely use it: Q model 30d single .1118 vs dynamic .1145 (placebo .1164); FY model hurt like the
  placebo (dx_px FY 30d .0881, placebo .0882 vs .0795) = the known FY fragility. Reduced + monotone (px_car_t0 +1): FY 30d .0781.
  Encompassing (30d, cluster bootstrap): car_t0 adds to logit(dynamic) +1.58 [+0.51,+2.67] but not to logit(consensus) +0.96
  [-0.33,+2.32] -> analysts already price most of it.
- 18:45 stack2 (all folds written; selection evaluated): CONTROL stack_cons (the same 3-param stack on the consensus alone) is
  slightly WORSE than the raw consensus at every point (30d +0.0014 [+0.0009,+0.0019]) -> stack_x's gain is information from the
  dynamic model, not stack recalibration. dx_xgpx (FY + xguide + px_car_t0 mono; Q + xguide + 8 px) = best LightGBM no-analyst:
  30d .0925 (+0.0093 vs cons), t0 .1517, 90d .0910. stack_dx_xgpx 30d .0788 (-0.0043 [-0.0071,-0.0014]), 90d -0.0103, 7d -0.0020.
  Still above tpf_cons (.0770) at 30d.
- 18:46 Per-point TabPFN rerun with calibration-claim predictions + price variants (tpfnt_dyn_px, tpfnt_both_px) running;
  per-point stacks (stack_points.py) over TabPFN + LightGBM members ready.
- 19:10 Per-point TabPFN (16 selection cells) + per-point stacks (stack_points.py, eval_final.py; metrics_selection.json). Selection,
  claims with a consensus, vs consensus (ADR-0041) | vs tpf_cons (strong benchmark):
  - P1 best = tpfnt_dyn_px (TabPFN nt + price): 30d .0867 +0.0035 [-0.0045,+0.0113] | +0.0097 [+0.0024,+0.0175]; 90d .0896;
    t0 .1522 -0.0148 | -0.0005; Q t0 vs tpf_cons -0.0055 [-0.0105,-0.0011]. dx_xg t0 .1513 (best t0, within noise).
    No-analyst stacks (pt_tdp_dxp .0890, pt_td_dx .0914) do not beat the single TabPFN model.
  - P2 best = tpfnt_both (TabPFN nt, our features + CONS): 30d .0742 -0.0090 [-0.0148,-0.0028] | -0.0028 [-0.0057,-0.0000];
    90d -0.0073 [-0.0126,-0.0019] vs tpf_cons; t0 -0.0039 [-0.0068,-0.0011]; FY 30d -0.0054 [-0.0103,-0.0014]; 7d tie.
    tpfnt_both_px .0747 (no better). Per-point stacks with tpf_cons: pt_tc_tdp .0767, pt_tc_dxp .0769 (ties vs tpf_cons).
  - Controls: per-point LR recalibration of tpf_cons (pt_tc) is worse than raw (.0796 vs .0770); of LightGBM consensus (pt_lc)
    .0817 (-0.0014 vs cons) -> part of the LightGBM consensus gap is per-horizon calibration, most of tpf_cons' gain is the learner.

## FINAL DECLARATION v2 (19:11, before any confirmation-fold metric is read; supersedes the 17:20 list, which stays reported)
Benchmarks: B0 = 'consensus' (ADR-0041: LightGBM snapshot model, TIME+CONS); B1 = 'tpf_cons' (TabPFN v2 per point, TIME+CONS,
raw; strongest consensus-only model found on selection).
- P1 primary (no analyst data): 'tpfnt_dyn_px'. Secondary: 'dx_xg' (= 17:20 dyn+x), 'dx_xgpx', 'pt_tdp_dxp'.
- P2 primary (with analyst data): 'tpfnt_both'. Secondary: 'tpfnt_both_px', 'stack_dx_xg' (= 17:20 stack_x), 'stack_dx_xg_h'
  (= stack_h_x), 'stack_dx_xgpx', 'pt_tc_dxp', 'pt_tc_tdp'.
- Primary comparisons on confirmation folds 2023-2024 (read once): 30 days before the release, all claims with a consensus,
  Brier difference with a company-clustered 95% CI (1,000 resamples, seed 20261104); beat = upper bound < 0. Four numbers:
  P1-B0, P1-B1, P2-B0, P2-B1. Everything else (points t0/90/7, groups, 180d LightGBM-only) is secondary and reported in full.
- P3 confirmation checks (pre-declared, by claim kind): P1 primary and P2 primary vs B0 and B1 on full-year and single-quarter
  claims at t0 / 90 / 30 / 7 days.
- TabPFN random_state 0 only (seed noise ~0.001-0.002, T1-5). Calibration-year double use (LightGBM's Platt/beta map is fitted on
  the same claims the stacks use) applies to the LightGBM stacks only.
- 19:29 Confirmation read (once): stack_points + eval_final (ptstack), eval.py stack2 and final, split confirmation.
- 19:31 CONFIRMATION RESULTS (folds 2023-2024, read once; 645 claims with a consensus at 30 days; B0 .0899, B1 .0807, base .1520):
  PRIMARY (30d): P1 tpfnt_dyn_px .0808: -B0 -0.0091 [-0.0198,+0.0023] TIE; -B1 +0.0000 [-0.0137,+0.0132] TIE.
                 P2 tpfnt_both   .0769: -B0 -0.0130 [-0.0216,-0.0045] BEAT; -B1 -0.0038 [-0.0087,+0.0004] TIE.
  17:20 list: dyn+x (=dx_xg) 30d -0.0039 [-0.0153,+0.0077] tie; stack_x (=stack_dx_xg, identical predictions) 30d -0.0150
  [-0.0232,-0.0078] BEAT vs B0, -0.0059 [-0.0146,+0.0015] vs B1.
  Secondary: P1 vs B0 t0 -0.0153 [-0.0282,-0.0051], 90d -0.0291 [-0.0451,-0.0148] (vs B1 -0.0201 [-0.0373,-0.0052]; selection
  90d was a tie: +0.0022 vs B1), 7d tie. P2 vs B1: 90d -0.0157 [-0.0268,-0.0063] (selection -0.0073, both splits), 7d -0.0064
  [-0.0122,-0.0014] (selection tie), t0 tie. Per-point stacks pt_tc_dxp / pt_tc_tdp vs B1 at 30d -0.0076 / -0.0072 (CI < 0) but
  they tied on selection and are 2 of 17 secondary models: not claimed.
  CAVEAT: B0 is badly calibrated in 2023-24 (30d REL .0119 vs .0058 on selection); the recalibration control stack_cons gains
  -0.0048 there (it lost +0.0014 on selection). Year split at 30d: 2023 P1 .0797 / B0 .0937 / B1 .0810; 2024 P1 .0836 / B0
  .0796 / B1 .0800 -> large year-to-year variation the clustered CIs do not capture.
  By kind (P3 checks): FY: P1 beats B0 at t0/90/30/7 on confirmation (selection: t0 only); P1 vs B1 FY 90d -0.0226 [-0.0480,
  -0.0009]. Q: P1 ties B0 at every point; P1 vs B1 Q 90d -0.0172 [-0.0372,-0.0015]. P2 vs B1: FY 90d -0.0176, FY 7d -0.0039,
  Q 90d -0.0135, Q 7d -0.0084 (all CI < 0); FY 30d -0.0039 tie, Q 30d -0.0038 tie.
