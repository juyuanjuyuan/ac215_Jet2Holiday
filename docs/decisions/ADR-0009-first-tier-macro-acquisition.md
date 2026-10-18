# ADR-0009: First-tier macro acquisition; feature vintage policy deferred

- Status: accepted (selected 22 original-provider indicators and create-only publication; feature vintage policy deferred)
- Date: 2026-10-15
- Raised by: juyuanjuyuan, in [work log](../worklog/juyuanjuyuan/1015.md)
- Decided by: the owner reports team agreement on 2026-10-15, then explicitly selects the 22-indicator original-provider table and requests storing those data in the bucket (response annotation 1).

## Context

The outcome predictor needs macroeconomic context for the probability that a claim's target can be met, rather than a model of the immediate market reaction to a macro announcement. The local reference draft lists 27 first-tier series. It proposed ALFRED vintages, but it is not an approval document and its old requirements to ask again do not override the owner's current authorization.

M3-04 previously defaulted to no macro input; D21 only mentioned the M5-09 stretch. This decision approves the first-tier acquisition for future predictors alongside other columns. It does not choose transformations, an architecture, a feature policy, or authorize training/evaluation.

## Options

1. Preserve first-release values only: loses revisions relevant to the macro state.
2. Preserve histories and revisions, defer feature selection: retains the information needed to decide later.
3. Feed today's final revised values into historical claim rows: would violate the current t0 invariant when revisions were released later.

## Decision

Choose option 2. The first-tier registry has 27 indicators in [the shared specification](../macro-data.md). The owner subsequently narrows this run to the 22 indicators in the original-provider table (BEA, BLS, Census, Federal Reserve Board, Treasury, DOL). The other 5 are deferred; no second-tier sources or substitute indicators are included. The existing approval covers create-only writes to `raw/macro/` and a unique run report, without another bucket approval.

**Align by release date, not by the month the data describe.** March CPI is released in mid-April and can become a feature only after its release. Observation period, release/availability date, revision date and retrieval time are different fields.

**TBD — revised macro predictors:** decide later which vintages/transformations to join to claims (D23). The team's preference for revised macroeconomic state is recorded. A revision already published at prediction time can be eligible under the current invariant; a later revision is not made available earlier by this ADR. This is distinct from first-reported XBRL outcome labels. If the prediction time moves beyond claim acceptance, that requires a separate declared task/protocol.

## Consequences

- Raw acquisition and feature construction remain separate. Preserve response bytes, source notices and revision metadata where available; missing vintage history is an explicit gap, never reconstructed from today's snapshot.
- Date-only publication evidence cannot establish within-day availability. The eventual feature builder must use a conservative rule or verified release times. Daily frequency does not prove next-day availability (H.10 FX data are released weekly).
- **Concrete source blocker, verified 2026-10-15:** [FRED terms](https://fred.stlouisfed.org/legal/#prohibitions-fred-api), API prohibitions (k)/(l), restrict ML-related access and storage/archive use. ALFRED is covered too. [BAA10Y notes](https://fred.stlouisfed.org/series/BAA10Y) also contain Moody's-specific restrictions. General team approval does not establish rights from those providers. FRED/ALFRED is therefore not used for acquisition; publication uses the owner-approved original-provider sources.
- D21 records the subsequent explicit original-provider approval and completed 22-indicator acquisition. No new credentials were needed. Latest revised histories and limited GDP vintage evidence are stored; a complete historical-vintage replacement is not claimed. The other 5 indicators remain deferred. Source terms and historical-release gaps remain documented in the manifest.
- Source responses are create-only under `raw/macro/<provider>/<dataset>/macro_20261015_r1/`, with a snapshot manifest. Treasury nominal/real 5Y raw inputs are retained; their exact-decimal same-date difference is code-generated under `processed/macro_20261015_r1/macro/t5yie.csv`, never placed in raw. No existing consumed stage schema changes. The ingest README, STATUS, roadmap, M3-04 and M5-09 are synchronized; model/consumer owners review the eventual feature contract separately.

## Rollback plan

Drop optional macro features from a future declared model variant, retaining every recorded variant. Keep already-created raw objects; only a human decides bucket deletion. No existing raw or processed object is replaced by this decision.
