# Project requirements

Claim Ledger extracts structured forward-looking claims, resolves them against later first-reported XBRL facts, predicts financial outcomes with uncertainty, and shows evidence-linked track records. The learning task and data roles are specified in [ADR-0005](../decisions/ADR-0005-single-outcome-task.md); implementation tasks and course requirements are in the [roadmap](../plans/README.md).

## Scope and data roles

- LLM few-shot extraction produces structured claims. Human references provide examples and an independent quality audit.
- Outcome prediction reads claims and history available at t0. Later XBRL realized values supply training/evaluation labels; ordinary-LLM responses are baseline predictions.
- Metric families, universe, verdicts, source restrictions and time splits follow `AGENTS.md` section 5.
- Standard goal (added 2026-10-15, [ADR-0008](../decisions/ADR-0008-explanation-and-recommendation-goals.md), proposed): a pretrained LLM with point-in-time retrieval explains each predicted probability, with citations. It is neither a label nor a prediction, it has no learned weights, and the number it explains is copied by code.
- Ultimate goal (stretch, not required by the course deadline): an LLM fine-tuned on the probability, the company's stock data up to t0 and macro data published by t0, with labels from the company's and the market's returns after the target period, producing an investment recommendation. Both proposals and `AGENTS.md` section 5 say "no investment advice"; D20 decides how this is framed, and until then its output is a research statistic only.

## Project source documents

| File | Coverage |
|---|---|
| `proposal-detailed-2026-09-24.md` | Claim Ledger methodology, proposition fields, XBRL resolution, uncertainty, selection analysis and application design |
| `proposal-team-5-authors.md` | Problem, scope, objectives, infrastructure, milestones and risks |

Use the current roadmap and ADRs for implementation choices and course dates. Source document authors' email addresses are omitted from this repository.

## Implementation decisions

| Topic | Current specification |
|---|---|
| Data versioning | Run ids, manifests and data-version declarations (ADR-0002) |
| LLM inference | D5 selects provider/model/release date and separate extraction/outcome call caps |
| Outcome architecture | D8 selects the model on the numerical outcome task; structured quantile models are the proposed default |
| Training and tracking | Vertex AI outcome training/pipeline and Weights & Biases (M3-03) |
| Serving | Cloud Run in MS3, GKE in MS5; authentication under D11 |
| Trading test | MS4 stretch; D12 go/no-go with approved market data |
| Explanation of each probability | M4-10 (standard goal); D19 selects generator, embeddings, index and call cap |
| Investment recommendation (stretch) | M5-09; D20 framing, D21 macro data source, D22 fine-tuning base model, compute and licence |
| Metric families | Revenue first; second family under D6 based on GAAP-checkable guidance support |

## Data caveats

- Raw filings begin at 2016-01-01. Development claims precede 2025-01-01 and held-out claims begin on that date, with outcome purge.
- The implemented universe is the 50 largest Nasdaq-listed US companies from the 2015-12-09 list with a 2015-12-31 boundary recompute; 49 are Nasdaq-100 members and CME is not. Align source-document wording through D16; keep the implemented universe fixed.
- See [STATUS](../STATUS.md) for t0 corrections, missing earnings 8-Ks, XBRL concept switches, fiscal-period and gross-margin caveats. They affect input/label validity and must remain visible in evaluation.
