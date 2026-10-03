# Claim Ledger

Authors: Yiran Liu, Jialu Xing, Brian Fan, Mingjun Wu, Juyuan Huang (Harvard; email addresses omitted in this copy)

> Pasted into the repo on 2026-10-03; see `README.md` in this folder for what was changed versus the pasted text. Tables were flattened by copy-paste and have been rebuilt.

## Background and Motivation

Executives make forward-looking statements every quarter, but individual investors have no record of whether a given management team's past statements came true. Building one by hand means matching hundreds of statements per company to later-reported figures, so nobody does it at scale. Existing tools cover fragments: institution=priced guidance databases(numeric only), sentence-level forward-looking classifiers, and promise datasets that never check outcomes. Our primary users are individual investors; we show them the record and a probability, not advice or a verdict of dishonesty.

## Problem Statement

Given a forward-looking statement a company makes at date t_0, determine from later-reported XBRL facts whether it came true once its horizon has passed, predict the probability that it holds while it is still open, and aggregate the results into track records by company, metric and horizon against a peer baseline.

## Data Sources

**Source:** SEC EDGAR filings (8-K Item 2.02 earnings releases, 10-K, 10-Q) and the data.sec.gov XBRL companyfacts API, all public. Daily returns and Fama-French factors are added in MS4 for the trading-strategy test.

**Description:** filings from 2015 to the present for the 50 largest US companies among Nasdaq-100 constituents as of December 2015, including those later acquired or delisted. Already collected into a write-once GCS raw layer.

**Key attributes:** filing text with its sections; EDGAR acceptance time and source metadata on every stored object; XBRL facts with fiscal period, form and filing date.

**Relevance:** earnings releases and MD&A supply the forward-looking statements; XBRL facts are the ground truth that lets outcomes be scored without manual labels.

**Data quality concerns:** restated figures (we use first-reported values), untagged fourth quarters (fiscal year minus nine months), and non-GAAP guidance (logged, not scored). Earnings-call transcripts and podcasts are deferred because of licensing.

## Scope and Objectives

Focus initially on revenue guidance with identifiable targets and time horizons within the company cohort described above. Non-GAAP guidance and statements without checkable outcomes will be logged but not scored.

Objectives:

1. Preprocess and align filing text with reported financial data.
2. Fine-tune a language model to convert forward-looking statements into structured claims with identifiable metrics, targets, comparison bases, and time horizons.
3. Compare historical claims with subsequently reported results to build evidence-linked company track records benchmarked against peer companies.
4. Train and evaluate a model to predict outcomes for unresolved claims and quantify uncertainty, tracking probability calibration and performance against baseline models on a held-out test set of claims issued from 2025 onward with observed outcomes.
5. Implement a scalable backend and a user-friendly web interface for exploring claims, supporting evidence, historical results, and predictions.
6. Test whether predicted probabilities provide additional out-of-sample predictive value for stock returns beyond baseline financial characteristics.

Success: An individual investor can check whether a company met its past guidance and assess an unresolved claim with supporting evidence and model predictions, without manually comparing multiple financial reports.

## Minimum Components for a Good Project

**Large data:** around 10 years of SEC filings for 50 companies, including long free-text reports, earnings releases, and structured XBRL financial data. Linking them means aligning fiscal calendars, handling restatements, and tracking changes in how companies tag the metrics.

**Scalability:** Ingestion runs as containerized, restartable jobs within SEC rate limits, and new filings are processed incrementally. Users read results through an API that scales on Cloud Run. In the final version, Google Kubernetes Engine is used so many users can browse at once.

**Complex models:** We fine-tune an open 7–8B language model with LoRA to turn sentences into structured claims, and compare it with zero-shot baselines. A ML predictor with uncertainty intervals is trained on the resolved claims and compared with decision models.

**Computationally expensive inference:** The extractor must scan every Management's Discussion and Analysis sections and earnings releases. We batch this offline on GPUs with high-throughput inference server and cache results per filing, so each filing is processed once.

## Learning Emphasis

The project emphasizes using NLP and LoRA fine-tuning to extract financial claims from company reports, then applying quantile regression and conformal prediction to estimate future outcomes and their uncertainty. We will also develop practical MLOps skills, including data versioning, experiment tracking, model evaluation, and containerized deployment, to build a reproducible application that updates as new reports arrive.

## Application Mock Design

[Figures in the original; not included in the pasted text.]

## Research and Development

Our project builds on recent research on forward-looking corporate disclosures and uncertainty-aware prediction. Thomas, Wang, and Zhang (2024) demonstrate the value of systematically analyzing forward-looking disclosures in corporate filings, while Cordier et al. (2023) provide a framework for calibrated uncertainty estimation using conformal prediction. Building on these methods, we extract structured forward-looking claims from SEC filings, evaluate resolved claims against later-reported XBRL results, and use this historical record to predict unresolved claims with calibrated uncertainty.

THOMAS, W.B., WANG, Y. and ZHANG, L. (2024), Algorithmic Trading and Forward-Looking MD&A Disclosures. Journal of Accounting Research, 62: 1533-1569. https://doi.org/10.1111/1475-679X.12540

Cordier, T., Blot, V., Lacombe, L., Morzadec, T., Capitaine, A. &amp; Brunel, N.. (2023). Flexible and Systematic Uncertainty Estimation with Conformal Prediction via the MAPIE library. Available from https://proceedings.mlr.press/v204/cordier23a.html

## Fun Factor

Combining AI and finance, we are building a scoreboard for corporate forecasts: tracking which ones come true and which miss the mark. Part of the fun is discovering how much of what companies say about their future can actually be checked.

## Limitations and Risks

**Coverage:** The project only involves targets and claims that map to US-GAAP XBRL facts; operational metrics, events and non-GAAP statements are extension goals.

**Interpretation:** A miss in target is not bad faith; we only report the prediction results as references for the general users, and give no investment advice.

**Selection.** Only specific, quantified claims can be checked automatically, and managers tend to be specific when confident, so checked claims likely overstate how often claims in general come true. We intend to correct this with inverse probability weighting, which rests on an assumption we cannot test, so we also report the range that holds.

**Generalizability.** Results cover 50 large US-incorporated Nasdaq companies from 2016 on and may not carry over to smaller firms, other exchanges, or other periods.

## Milestones

### Risks

| Risks | Mitigation and Fallback |
|---|---|
| Too few checkable claims: Many firms give little numeric guidance, so some metrics may lack enough labeled examples. | Pool claims across companies for each metric; also score direction-only claims; extend the time window. |
| Wrong labels: If extraction misreads a claim's metric, period, or comparison base, the resolver assigns the wrong outcome. | Force outputs into a fixed schema; mark unclear cases "indeterminate"; hand-check a sample of verdicts. |
| Over-optimistic evaluation: Pretrained LLMs, Jev included, may have seen the actual results; market shocks can break patterns learned from past years. | The main predictor uses only data available on the claim date; LLMs are tested on claims resolved after their release |
| Misuse and harm: Users may read a company's track record as investment advice; a record built on only a few resolved claims is unreliable. | Show each record with the all-company base rate and an uncertainty range; each verdict shows the original source. |

### Schedule

| Due | Data and Models | Application and MLOps |
|---|---|---|
| Scope Check | Confirm the raw data covers all companies; count how many claims can be checked, by metric | Request GPU quota; set up open and closed source models access (Jev) |
| MS2 | Rule-based and zero-shot extraction baselines; hand-label 300–500 sentences to measure their errors; automatically check revenue claims against XBRL | Ingestion + baseline track: one-command containerized pipeline with data versioning; app skeleton |
| MS3 | Fine-tune the extractor (LoRA) and compare it with zero-shot; check the remaining metrics; first prediction model with uncertainty intervals | Training and an automated pipeline on Vertex AI, tracked in Weights & Biases; prediction API on Cloud Run with logging |
| MS4 | Test on claims issued since 2025; compare with existing models; correct for selection bias | React frontend; continuous integration (CI) on GitHub Actions; ≥50% test coverage |
| MS5 | Final evaluation, adding Q3 2026 claims resolved during the semester; video, blog post, showcase | Google Kubernetes Engine; CI/CD that deploys on merge (≥70% test coverage); scheduled retraining that ships a new model only if it beats the current one |

## Extension Goals (only if the core is on schedule)

- Check operational targets (capacity, deliveries, store counts) and events (launches, approvals) against later filings, reported separately from XBRL-checked claims; start with store counts or deliveries.
- Check non-GAAP targets against the company's own reported non-GAAP figures.
- Trading-strategy backtest based on our predictions.
- Add earnings-call transcripts as a data source.
- Fine-tune an open-weight Jev-like model (e.g., Laya, Kev) on our labels.
