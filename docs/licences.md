# Licences, attributions and data terms (M5-08.5)

As of 2026-12-10. The repository's own code and documents are under the MIT licence (`LICENSE`); longtimenos chose it on
2026-12-10, and the team confirms in the PR review. The MIT licence covers only what the team wrote. The models, libraries and data
below keep their own terms.

## 1. Data

| Source | Used for | Terms | In git, an image, the API or the frontend? | Recorded in |
|---|---|---|---|---|
| SEC EDGAR (filings, XBRL company facts, filing indexes) | everything: claims, verdicts, features | public filings; SEC fair access (at most 10 requests/s, a declared User-Agent) | sample filings and derived tables, yes | AGENTS.md section 5; `src/ingest/README.md` |
| CRSP via WRDS (daily stock file, links) | the price features of B2 (B2p uses none), the trading test | licensed to the subscribing institution's authorised users; never redistributed | no; only the CIK-to-PERMNO links (`src/ingest/config/crsp_links.csv`, identifiers, no prices) | ADR-0003 |
| Compustat and I/B/E/S via WRDS | B2 and the analyst-consensus benchmark | as CRSP | no; the API and frontend show only a model's probability and Brier scores, never a consensus value or a price | ADR-0041; AGENTS.md section 5 |
| Ken French Data Library (industry definitions, daily factors) | industry codes, factor returns in the trading test | free with citation | no | ADR-0003 |
| Philadelphia Fed Real-Time Data Set | macro features of the research variant A1 (not served) | public | no | ADR-0038 |

No earnings-call transcripts or podcasts are used: the claims come from SEC filings only.

## 2. Models and providers

| Model | Used for | Licence or terms | Notes | Recorded in |
|---|---|---|---|---|
| Claude Sonnet 5.5 (`claude-sonnet-5-5`), through Claude Code | claim extraction (preprocessing; frozen configurations) | Anthropic's terms for the account used | no model weights are stored | `src/extract/config/`; ADR-0017 amendment of 2026-11-27 |
| Claude Sonnet 5.5 and Claude Opus 5.5 | the cached explanations of M4-10 | as above | the API serves cached text; no live call | `src/explain/README.md` |
| gpt-oss-120b (OpenAI, open weights), on Vertex AI | the zero-shot LLM outcome baseline (held-out only) | Apache-2.0 (OpenAI's model card) | gpt-oss-20b withdrawn, not run | ADR-0013, ADR-0015 |
| TabPFN v2, public weights (Prior Labs) | B2 and B2p (served dynamic probability) | Prior Labs License 1.1: Apache-2.0 plus section 10 (attribution) | a service built with it must ship the licence and display "Built with PriorLabs-TabPFN": the frontend footer and the README show it (section 4) | `docs/evidence/m4/analyst/hillclimb_20261117/code/experiments/tabpfn/CHANGES.md` |
| TabPFN 3.5 weights (Prior Labs) | the unified family model of M4-15 (served family probabilities) | `tabpfn-3-5-license-v1.0`: testing and evaluation allowed; commercial or production use of the model and its outputs not allowed | longtimenos accepted the licence and decided to serve it in this course project (ADR-0043 amendment of 2026-11-24). The file is in the private bucket (`models/tabpfn_weights/`), not in the repository | ADR-0043; `data_versions.yaml` layer `tabpfn35_weights` |
| LightGBM models trained by the team | A0 (the served value model) | the team's own models; LightGBM is MIT | | ADR-0028 |
| FinBERT-FLS | not used | | the extraction baselines were dropped (ADR-0011) | ADR-0011 |

## 3. Main libraries

Versions from the stage lock files (`uv.lock`, `src/frontend/package-lock.json`); licences from the package metadata.

| Library | Version | Licence |
|---|---|---|
| numpy | 2.5.4 | BSD-3-Clause (with bundled MIT, Zlib, 0BSD, CC0 parts) |
| pandas | 3.0.6 | BSD-3-Clause |
| pyarrow | 26.0.0 | Apache-2.0 |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| lightgbm | 4.7.0 | MIT |
| tabpfn (code) | 10.2.0 | Apache-2.0 (the weights: section 2) |
| torch | 2.15.0 | BSD-3-Clause and others (bundled) |
| wandb | 0.31.0 | MIT |
| fastapi / starlette / pydantic / uvicorn | 0.143.0 / 1.7.0 / 2.14.0 / 0.54.0 | MIT / BSD-3-Clause / MIT / BSD-3-Clause |
| google-cloud-storage, requests | 3.15.0, 2.34.2 | Apache-2.0 |
| react, react-dom, react-router-dom | 18.3.1, 18.3.1, 6.30.1 | MIT |
| @fontsource/inter (the Inter font) | 5.3.0 | OFL-1.1 |
| vite, vitest, eslint | 5.4.21, 2.1.9, 9.39.1 | MIT |
| typescript | 5.6.3 | Apache-2.0 |

All of them allow use and redistribution of the team's code under MIT. The OFL font is shipped unmodified.

## 4. Open items

- **TabPFN attribution (done 2026-12-10).** The served probabilities (B2p and the family model) are built with TabPFN. Prior Labs
  License 1.1 section 10 asks a service built with it to display "Built with PriorLabs-TabPFN" and to ship the licence. The frontend
  footer and the README now show the line, with a link to the licence on the model's Hugging Face page. It reaches the deployed app
  with the next frontend deploy.
- **TabPFN 3.5 terms.** The licence allows testing and evaluation only. Serving its outputs in the public course demo was longtimenos'
  decision (ADR-0043); the showcase ends on 2026-12-14, and the teardown plan is in `docs/deployment.md` section 13.

Not investment advice. A miss is not an accusation of bad faith.
