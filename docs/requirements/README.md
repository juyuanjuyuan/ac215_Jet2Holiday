# Project requirements

Claim Ledger extracts structured forward-looking claims, resolves them against later first-reported XBRL facts, predicts financial outcomes with uncertainty, and shows evidence-linked track records. The learning task and data roles are specified in [ADR-0005](../decisions/ADR-0005-single-outcome-task.md); implementation tasks and course requirements are in the [roadmap](../plans/README.md).

## Scope and data roles

- LLM few-shot extraction produces structured claims. Human references provide examples and an independent quality audit.
- Outcome prediction reads claims and history available at t0. Later XBRL realized values supply training/evaluation labels; ordinary-LLM responses are baseline predictions.
- Metric families, universe, verdicts, source restrictions and time splits follow `AGENTS.md` section 5.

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
| Metric families | Revenue first; second family under D6 based on GAAP-checkable guidance support |

## Data caveats

- Raw filings begin at 2016-01-01. Development claims precede 2025-01-01 and held-out claims begin on that date, with outcome purge.
- The implemented universe is the 50 largest Nasdaq-listed US companies from the 2015-12-09 list with a 2015-12-31 boundary recompute; 49 are Nasdaq-100 members and CME is not. Align source-document wording through D16; keep the implemented universe fixed.
- See [STATUS](../STATUS.md) for t0 corrections, missing earnings 8-Ks, XBRL concept switches, fiscal-period and gross-margin caveats. They affect input/label validity and must remain visible in evaluation.
