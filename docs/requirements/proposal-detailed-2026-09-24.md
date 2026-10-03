# Claim Ledger — AC215 MS1 Project Proposal

Sep 24, 2026 · @Juyuan

> Pasted into the repo on 2026-10-03; see `README.md` in this folder for what was changed versus the pasted text. Tables were flattened by copy-paste and have been rebuilt; display equations are wrapped in `$$`.

## Title and Authors

- Title: Claim Ledger (working alternatives: Receipts, Prospectus)
- Authors: Juyuan Huang, Yiran [surname], Brian [surname]
- Contact: [team email]

## Abstract

No open model today takes a company's forward-looking statement and returns a calibrated probability that it will come true. We will build that model and deploy it.

Public companies issue thousands of forward-looking statements a year: revenue guidance, margin outlooks, cost commitments. Almost none are ever checked against what actually happened. Claim Ledger extracts these statements from SEC filings and earnings releases, converts each into a machine-resolvable proposition, and resolves it against XBRL financial facts reported afterward. The resolved history becomes the training signal for a fine-tuned model that, given a claim that has not yet come due, outputs a conformal prediction interval for the realized outcome and the implied probability that the claim holds.

Only specific, quantified, unconditional claims can be resolved by a machine, and management is more likely to be specific when it is confident. Resolved claims are therefore not a random sample of what management says. We model this selection explicitly and report the naive fulfillment rate next to selection-corrected estimates and assumption-free bounds.

The user-facing product is a track record per company, metric family and horizon, always shown against a same-industry, same-period base rate, plus live probabilities for open claims. We then test whether those probabilities support a trading strategy, that is, whether they predict returns beyond what prices already reflect. It is not a single trust score, and it states plainly which claims it cannot score.

## Background and Motivation

Executives make forward-looking statements every quarter, but individual investors have no record of whether a given management team's past statements came true. Building one by hand means matching hundreds of statements per company to later-reported figures, so nobody does it at scale. Existing tools cover fragments: institution-priced guidance databases (numeric only), sentence-level forward-looking classifiers, and promise datasets that never check outcomes. Our primary users are individual investors; we show them the record and a probability, not advice or a verdict of dishonesty.

## Problem Statement

Given a forward-looking statement a company makes at date t0, determine from later-reported XBRL facts whether it came true once its horizon has passed, predict the probability that it holds while it is still open, and aggregate the results into track records by company, metric and horizon against a peer baseline.

## Data Sources

- Source: SEC EDGAR filings (8-K Item 2.02 earnings releases, 10-K, 10-Q) and the data.sec.gov XBRL companyfacts API, all public. Daily returns and Fama-French factors are added in MS4 for the trading-strategy test.
- Description: filings from 2015 to the present for the 50 largest US companies among Nasdaq-100 constituents as of December 2015, including those later acquired or delisted. Already collected into a write-once GCS raw layer ([N] filings).
- Key attributes: filing text with its sections; EDGAR acceptance time and source metadata on every stored object; XBRL facts with fiscal period, form and filing date.
- Relevance: earnings releases and MD&A supply the forward-looking statements; XBRL facts are the ground truth that lets outcomes be scored without manual labels.
- Data quality concerns: restated figures (we use first-reported values), untagged fourth quarters (fiscal year minus nine months), and non-GAAP guidance (logged, not scored). Earnings-call transcripts and podcasts are deferred because of licensing.

## Technical Approach

The system has three layers with three different sources of truth; keeping them separate is what makes the output falsifiable.

```mermaid
flowchart LR
  A["EDGAR filings<br/>and talks"] --> B["FLS span<br/>extraction"]
  B --> C["Proposition<br/>generator, LoRA"]
  C --> D["Resolver vs<br/>XBRL facts"]
  D --> E["Label store<br/>resolved claims"]
  E --> F["Outcome predictor<br/>+ conformal"]
  C --> F
  E --> G["Track records<br/>vs peer base rate"]
  F --> H["API and<br/>ledger UI"]
  G --> H
```

Resolved claims flow two ways: into the track records users see, and back into training data for the predictor.

### Three layers

| Layer | Question | Source of truth | How it is validated |
|---|---|---|---|
| 1. Resolution | Was this claim fulfilled? | Later-reported XBRL facts | Agreement with human audit on a stratified sample |
| 2. Prediction | For an open claim, what is the outcome distribution? | Historical labels from layer 1 | Out-of-sample calibration and conformal coverage |
| 3. Track record | How reliable is this company on metric X over horizon h? | Counting over layer 1 | None needed: it is bookkeeping, reported with peer base rates |

The engineering weight sits in layer 1, the machine learning in layer 2, and the product in layer 3. When asked how we know a credibility number is right, the answer is that layer 3 is accounting and layer 2 carries strict out-of-sample metrics.

We never publish a single company-level trust score. Fulfillment rates differ sharply by metric family, horizon and macro regime; collapsing them removes the information and cannot be falsified. The unit is company × metric family × horizon, next to a peer rate: "62% on two-quarter gross-margin guidance" means little, "62% versus 71% for industry peers in the same years" means something.

### Proposition schema and resolution rule

Every claim becomes one record. Illustrative example:

```json
{
  "cik": "0000320193",
  "source": {"doc_type": "10-Q", "accession": "...", "filed": "2023-02-02", "section": "MD&A"},
  "raw_span": "we expect gross margin to improve modestly in the second half",
  "metric": {"family": "gross_margin", "numerator": "us-gaap:GrossProfit",
             "denominator": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", "basis": "GAAP"},
  "direction": "increase",
  "target_period": "FY2023H2",
  "comparison": {"type": "sequential", "base_period": "FY2023H1"},
  "magnitude": {"op": ">=", "value": 0.005, "unit": "ratio_delta", "source": "imputed"},
  "conditionality": "unconditional",
  "hedge_strength": 0.42,
  "resolvability_tier": 2
}
```

Two fields matter more than they look. The comparison base must be explicit: "improve in the second half" can mean versus the first half or versus last year, and the resolver cannot guess. Magnitude carries its source: a threshold imputed from "modestly" supports directional scoring only, so this example is Tier 2, not Tier 3.

Resolution: fetch point-in-time XBRL facts for the target and base periods, compute the realized change, and test the predicate. Output is fulfilled, not_fulfilled, withdrawn, or indeterminate (missing fact, concept break, non-GAAP basis).

### Trainable components

All three are trained, not prompted.

1. FLS span extraction. Start from the public FinBERT-FLS sentence classifier, move from sentence to span level (token tagging), and adapt to earnings releases and transcripts.
2. Proposition generation (core fine-tune). LoRA on a 7-8B open instruction model, with JSON-schema-constrained decoding. Zero-shot prompting is unstable on the hard parts: mapping metrics to the right US-GAAP concept, and resolving implicit horizons such as "second half" relative to a company's fiscal calendar. Training data: a double-annotated seed set of at most 500 spans plus several thousand distilled from a frontier model, kept only if schema-valid and resolvable.
3. Outcome predictor. Predicts the realized change, not a binary label. Two variants: (a) quantile gradient boosting on structured fields plus point-in-time company history and macro state; (b) the LoRA backbone from component 2 with a quantile head over the claim text and context. Comparing (b) with (a) tests a concrete hypothesis: hedged language predicts shortfalls beyond what the numeric predicate already says.

Experiment grid for component 2: 2 base models × 3 LoRA ranks × 3 seeds, with and without distilled data, 36 runs in total. The scheduler and logging conventions are reused from a 480-configuration grid a team member ran previously.

### The resolvable subset is not a random sample

This is the central methodological problem, not a footnote. A claim is machine-resolvable because it is specific, quantified and unconditional, and managers are specific mainly when confident. Let R indicate resolvability and Y fulfillment, observed only when R = 1:

$$P(Y=1 \mid R=1) \neq P(Y=1)$$

and we expect the naive rate to be biased upward. More labels do not fix a selection bias. We use three approaches, cheapest first.

Path 1, resolvability ladder. Resolvability is ordinal, not binary: Tier 3 (direction, magnitude, explicit horizon), Tier 2 (direction only), Tier 1 (direction with a vague horizon, scored over a wide window), Tier 0 (boilerplate). To compare tiers fairly, every tier is scored on the same directional predicate, since Tier 3 claims are otherwise judged on a harder test. If fulfillment falls monotonically with specificity, that gradient supports extrapolation toward the unscored tail, and coverage rises from about a fifth of claims toward half. This is both a statistical tool and a product feature.

Path 2, inverse probability weighting. Model resolvability from observed features X (metric family, hedge strength, section, industry, year) and reweight:

$$\hat{p}_{\mathrm{IPW}} = \frac{\sum_i R_i Y_i / \hat{\pi}(X_i)}{\sum_i R_i / \hat{\pi}(X_i)}, \qquad \hat{\pi}(X) = \hat{P}(R=1 \mid X)$$

This is valid only under missing-at-random given X, stated explicitly and untestable:

$$Y \perp R \mid X$$

Path 3, assumption-free bounds and sensitivity analysis. Without any assumption:

$$P(Y=1) \in \bigl[\, P(Y=1, R=1),\; P(Y=1, R=1) + P(R=0) \,\bigr]$$

The bound is wide; a monotonicity assumption (non-resolvable claims are fulfilled no more often than resolvable ones) tightens it. We then report how strong unobserved dependence must be to overturn a conclusion, for example the smallest odds ratio between resolvable and non-resolvable claims, given X, at which a company's gap to its peers disappears.

The estimand covers claims that have a truth condition (a direction on a mappable metric) but cannot be checked precisely. Pure boilerplate has no truth condition, so we report its share instead of imputing an outcome for it. That share, the fraction of a company's guidance that cannot be falsified at all, is itself a finding.

### Uncertainty: conformal intervals, not bare probabilities

A bare probability can only be checked for calibration after the fact; a conformal interval carries a finite-sample coverage guarantee. We run split conformalized quantile regression on the realized change so that:

$$P\bigl(\Delta_{n+1} \in \hat{C}(X_{n+1})\bigr) \geq 1 - \alpha$$

Repeating this over a grid of alpha gives a conformal predictive distribution, from which the probability that the claim's predicate holds is read off. That probability is what users see, and what the calibration metrics evaluate. Example output: "The claim asserts a change of at least 0.005; our 90% interval is [-0.002, 0.011]; the claim is not robustly supported (probability 0.58)."

Three details decide whether this is honest:

- Mondrian conformal by metric family, so coverage holds within each family and not only on average across them.
- Financial data are not exchangeable; a regime change is a distribution shift. We use time-weighted conformal or adaptive conformal inference, report coverage by year, and show degradation in shift periods openly. Assuming exchangeability silently is worse than not using conformal at all.
- Conformal novelty detection flags claims outside the training support (unseen metric, unseen regime). The system then answers "insufficient support" instead of producing a number.

## Evaluation

Each layer is evaluated separately, so a failure can be located instead of hidden in one end-to-end number.

| Layer | Metric | Data | Breakdown |
|---|---|---|---|
| Extraction | Span precision and recall; schema validity; metric-concept accuracy | 300-500 hand-labeled sentences, two independent annotators, Cohen's kappa reported | By source type (8-K, 10-K/10-Q, talk) |
| Resolution | Agreement between automatic verdict and human audit | Stratified audit sample | By resolvability tier |
| Calibration | Brier score with Murphy decomposition, reliability diagram, ECE | Out-of-sample resolved claims | By metric family and year |
| Validity | Empirical conformal coverage; interval width | Out-of-sample resolved claims | Overall, by family, by year |

The Brier score and its decomposition:

$$\mathrm{BS} = \frac{1}{N}\sum_{i=1}^{N}(p_i - o_i)^2 = \mathrm{Reliability} - \mathrm{Resolution} + \mathrm{Uncertainty}$$

Low reliability means the stated probabilities match observed frequencies. High resolution means the model separates claims that hold from claims that do not. A model that always outputs the base rate has perfect reliability and zero resolution; that is the baseline we must beat. Expected calibration error over M bins:

$$\mathrm{ECE} = \sum_{m=1}^{M}\frac{|B_m|}{n}\,\bigl|\mathrm{acc}(B_m) - \mathrm{conf}(B_m)\bigr|$$

Baselines: (1) base rate per metric family; (2) FinBERT-FLS plus rule-based proposition parsing; (3) zero-shot frontier LLM with the same schema. For the predictor we add the structured-feature model (variant a) as the baseline for the text-aware model (variant b).

### Leakage-safe splits

The split is by claim issue date: 2015-2024 for development, claims issued from 2025 onward for the held-out test. Two rules keep it honest:

- Purging: a development claim enters training only if its outcome was reported before the first test issue date. A 2024 claim that resolves in late 2025 would otherwise carry 2025 information into training.
- Point-in-time features: a company's track record at t0 counts only claims resolved before t0.

Claims issued in 2026 whose horizon has not passed are not test data. They are the live claims shown in the demo and scored as they resolve.

### Trading-strategy test

Every statement with a truth condition receives a probability that it holds, computed only from information available at its issue date. Whether that probability supports a trading strategy is a hypothesis we test, not a feature we assume: prices already reflect the market's own view of the guidance, so an edge exists only where the model systematically knows something the price does not.

Test 1, reaction at resolution. Regress the three-day abnormal return around the earnings release that resolves claim i on the predicted probability, controlling for the guidance's direction and size and for firm characteristics Z. If the market already prices management credibility, the coefficient on the probability is zero.

$$\mathrm{CAR}_i[-1,+1] = \beta_0 + \beta_1 \hat{p}_i + \gamma^{\top} Z_i + \varepsilon_i$$

Test 2, portfolio. At each guidance release, sort firms by the predicted probability that their revenue guidance is met; go long the most credible third and short the least credible third, holding until the resolving release. We report factor-adjusted alpha, turnover, and returns net of transaction costs:

$$r_{L-S,t} = \alpha + \beta^{\top} F_t + \varepsilon_t$$

Rules that keep the backtest honest:

- Entry no earlier than the trading day after the filing's acceptance time; probabilities strictly point-in-time.
- Only claims issued from 2025 onward count as out-of-sample evidence; every strategy variant we try is reported, not just the best one.
- With 50 companies and a few guidance events each per year, the held-out period yields on the order of hundreds of events. That can detect only a large effect, so we report confidence intervals, and a null result is a finding in its own right.

## Scope and Objectives

Scope is fixed now so the project cannot sprawl later.

- Companies: the 50 largest US companies among Nasdaq-100 constituents as of December 2015, including later-delisted ones (see Data Sources).
- Metric families: revenue growth first, since revenue guidance is almost always GAAP. Gross margin second, conditional on a week-one count of how much of it is guided on a GAAP basis; capital expenditure is the fallback.
- Time: claims issued 2015-2024 for development; claims issued from 2025 onward held out.
- Non-goals: non-GAAP metrics; a single company-level trust score; asserting a trading edge before it has been tested out of sample (see the trading-strategy test under Evaluation).

Objectives:

1. Build a rate-limited, versioned ingestion pipeline for EDGAR text, earnings releases and XBRL companyfacts.
2. Build the resolver: metric-to-concept map, fiscal-period alignment, point-in-time facts, verdicts by tier.
3. Fine-tune span extraction and proposition generation, with the 36-run comparison grid.
4. Train the outcome predictor and conformalize it (Mondrian, shift-aware).
5. Estimate fulfillment rates with the three selection-correction paths and publish them side by side.
6. Deploy an API and a ledger interface that rescore automatically when new filings arrive.

## Minimum Components for a Good Project

All figures below are planning estimates; MS2 replaces them with measured counts.

- Large data: 50 companies × about 11 years × roughly 8 filings a year (4 periodic reports, 4 earnings releases) is on the order of 4,000 filings and about 3 million sentences. The XBRL side adds every tagged fact for each company. Forward-looking candidates are expected to number in the hundreds of thousands, resolvable propositions in the thousands to tens of thousands.
- Scalability: ingestion runs as containerized workers behind a shared token bucket that respects the SEC's 10 requests per second, with exponential backoff. Raw data lands in Google Cloud Storage; processed layers are versioned with DVC. A daily poll of the EDGAR index triggers incremental processing and rescoring of affected claims.
- Complex models: a LoRA-tuned 7-8B generator, a span tagger, two outcome predictors, and a conformal layer on top.
- Expensive inference: structured generation with an 8B model over hundreds of thousands of candidate spans. We batch it offline with a high-throughput server such as vLLM, cache results per filing accession so each filing is processed once, and keep the online path for new filings only.
- Training budget: 36 LoRA runs; at roughly 10,000 examples per run we estimate 1-2 A100-hours each, about 50-70 GPU-hours in total.
- Experiment tracking and deployment: every run logged with config, seed, data version and metrics; services containerized and deployed on Kubernetes (GKE) with CI/CD.

## Learning Emphasis

The project covers the course's full path from data to deployed model, on a task where each stage has its own ground truth.

- LLM fine-tuning: LoRA, distillation from a larger model, schema-constrained decoding, and a controlled comparison grid.
- Uncertainty and calibration: conformalized quantile regression, Mondrian and shift-aware conformal, Brier decomposition.
- Missing-data and causal methods: inverse probability weighting, partial-identification bounds, sensitivity analysis.
- MLOps: rate-limited ingestion, data versioning, containerized services, experiment tracking, CI/CD, Kubernetes deployment with scheduled retraining and rescoring.

## Application Mock Design

Five screens, each answering one question a user brings.

| Screen | What it shows | Question it answers |
|---|---|---|
| Company ledger | Timeline of past claims, green (kept) and red (missed), filterable by metric family and horizon | Does this management team do what it says? |
| Claim detail | Source text, structured proposition, later-reported figure, verdict | Why was this claim scored this way? |
| Live claim | Conformal interval against the claim's threshold, with the implied probability | Will this open claim hold? |
| Calibration | Reliability diagram; model versus base rate; coverage by year | Can the probabilities be trusted? |
| Resolvability ladder | Fulfillment rate by tier; share of claims that cannot be falsified | What can and can't be checked here? |

(Wireframes to be attached.)

Demo script for MS3 and MS5:

1. Open the ledger page of a well-known company; past guidance appears on a timeline in green and red.
2. Open a red claim: original sentence, structured proposition, and the figure the company later reported.
3. Switch to an open claim: its 90% interval against the asserted threshold, and the resulting probability.
4. Switch to the calibration page: reliability diagram and the gap to the base-rate model.
5. End on the resolvability ladder: fulfillment by specificity, and the share of this company's guidance that cannot be falsified at all.

## Research and Development

To our knowledge, no open model resolves free-text forward-looking statements against later-reported GAAP facts and predicts open claims with calibrated, coverage-guaranteed outputs. Nearby work covers pieces of the problem:

| Work | What it does | What it leaves open |
|---|---|---|
| Li (2010), Journal of Accounting Research | Naive Bayes classification of forward-looking statements in filings; links their tone to future performance | No claim-level resolution or prediction |
| Huang, Wang and Yang (2023), FinBERT (FinBERT-FLS) | Sentence-level classifier: specific, non-specific, not forward-looking | Sentence level only; no structured proposition or outcome |
| Rogers and Stocken (2005), The Accounting Review, and related work on management forecasts | Bias and credibility of numeric management forecasts, using commercial guidance databases | Numeric guidance only; licensed data; no open model |
| ML-Promise (2024) | About 3,000 ESG-report paragraphs in five languages labeled for promise, supporting evidence, clarity and time to verification | Judges promise quality within the report; does not check outcomes against later data |
| Kim, Muhn and Nikolaev (2024), Financial Statement Analysis with LLMs | LLM predicts the direction of future earnings from anonymized financial statements | Predicts outcomes, not whether management's own claims hold |

Methods we build on:

- Hu et al. (2022), LoRA: Low-Rank Adaptation of Large Language Models.
- Romano, Patterson and Candès (2019), Conformalized Quantile Regression.
- Tibshirani, Barber, Candès and Ramdas (2019), Conformal Prediction under Covariate Shift; Barber, Candès, Ramdas and Tibshirani (2023), Conformal Prediction beyond Exchangeability.
- Gibbs and Candès (2021), Adaptive Conformal Inference under Distribution Shift.
- Manski (1990), Nonparametric Bounds on Treatment Effects; Rosenbaum (2002), Observational Studies, for sensitivity analysis.
- Murphy (1973), A New Vector Partition of the Probability Score.
- López de Prado (2018), Advances in Financial Machine Learning, for purged time-series validation.
- SEC EDGAR APIs (data.sec.gov), companyfacts endpoint and fair-access policy.

## Fun Factor

It is a scoreboard for promises. Every executive statement becomes a bet with a settlement date, and the ledger settles it. If management overpromises, the record shows it within a few quarters. The least expected result may be the most interesting one: how much of what a company says about its future is written so that it can never be checked.

## Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Few Tier 3 claims per metric family | Wide conformal intervals; noisy peer comparisons | Source Tier 3 from earnings releases; pool across companies within an industry; report interval width honestly |
| Restatements and concept switches | Wrong ground truth | First-reported values; per-company concept map; indeterminate verdict when facts break |
| Non-GAAP guidance | Claims cannot be resolved | Log and exclude; revenue first; count the GAAP share before committing to gross margin |
| Regime shifts (2020, 2022) | Coverage fails in shift periods | Shift-aware conformal; coverage reported by year |
| Survivorship bias | Track records look better than they are | Sample from historical index membership |
| Annotation cost | Seed set too small or inconsistent | Cap the seed at 500 spans, double-annotate, measure kappa; scale with filtered distillation |
| Transcript licensing | Dataset cannot be released | Release propositions and source links, not verbatim third-party text |

## Milestones

Three checks in week one decide the exact scope before MS2 begins:

- [ ] Confirm the FinBERT-FLS model and data load and run as a baseline.
- [ ] Count Tier 3 claims per company-year in earnings releases versus 10-K/10-Q text.
- [ ] Measure the GAAP share of gross-margin guidance; keep gross margin or switch to capex.

| Milestone | Deliverables | Due |
|---|---|---|
| MS2 | Ingestion containers (EDGAR, earnings releases, companyfacts) with rate limiting; DVC-versioned data layers; 500-span seed set with kappa; span extractor; first LoRA runs of the grid | TBD (course calendar) |
| MS3 | Resolver with point-in-time facts and tiered verdicts; first labeled history; predictor v0 with conformal; mid-term demo on one company | TBD (course calendar) |
| MS4 | Full grid and ablations; selection-correction analysis (three paths); trading-strategy backtest; API and frontend; CI/CD and tests | TBD (course calendar) |
| MS5 | GKE deployment with scheduled ingestion and rescoring; final calibration and coverage report; final demo and blog post | TBD (course calendar) |

Open question: exact milestone dates from the course calendar.
