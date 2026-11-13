# Count study: which metrics in the `other` family could be checked against GAAP XBRL facts

- Input: label store `labels_20261106_r1` (`labels.parquet` sha256 `d95536c6b68b...`), development rows only through
  `split.read_split` (no held-out row loaded, no verdict column read); the 11 record files of `ext_doc_v1`, `ext_doc_v1_d25`,
  `ext_doc_v1_d25b` for the sentence, tier, basis and claim key.
- Code: `python -m src.resolve.other_counts count` (`src/resolve/other_counts.py`), lexicon v2 (sha256 `f61b9ef4d898...`); run by ewu18
  on 2026-11-12. Outputs: `docs/evidence/ms3/other_counts/` (`summary.csv`, `class_tier_basis.csv`, `families.csv`,
  `lexicon_check.csv`, `meta.json`).
- Entry: `docs/worklog/ewu18/1112.md` "Count study: which "other" metrics are GAAP- and XBRL-checkable".
- **Nothing is decided here.** A new metric family is a scope change (AGENTS.md 6.1) for the team; this note gives it numbers.

## Definitions
- **Class**: the first match of a keyword lexicon over the extracted sentence (the extractor leaves `metric.concept` null for
  `other`). A rough sorter, checked by reading 15 seeded sentences per class (`lexicon_check.csv`), not a measured classifier.
- **Claim**: de-duplicated across filings as in the D6 count (cik + class + target period + comparison + magnitude), counted at its
  first issue. **Not non-GAAP**: the extractor's basis is `GAAP` or `unclear`.
- **Segment hint / table row**: shares of a class's tier 2-3 claims whose sentence names a segment or division, or comes from a table
  row (columns joined by " | "). Keyword hints, not checks.

## Size
Development rows 180,356: `other` 122,102 (67.7 %), `none` 36,014, revenue 12,422, capex 7,714, gross margin 2,104.

## Classes (tier 2-3 claims not marked non-GAAP, development)

| class | could be checked by (us-gaap) | tier-3 claims | tier 2-3 claims | companies | segment hint | table row |
|---|---|---|---|---|---|---|
| EPS | `EarningsPerShareDiluted` | 3,236 | 3,372 | 158 | 0.0 % | 38.9 % |
| effective tax rate | `EffectiveIncomeTaxRateContinuingOperations` | 1,583 | 1,753 | 164 | 0.0 % | 27.8 % |
| operating income / margin | `OperatingIncomeLoss` (/ revenue) | 1,303 | 1,585 | 121 | 4.5 % | 39.2 % |
| net income | `NetIncomeLoss` | 1,082 | 1,166 | 105 | 1.8 % | 62.0 % |
| interest | `InterestExpense`, `InterestIncomeExpenseNet` | 842 | 1,049 | 124 | 0.5 % | 27.8 % |
| depreciation and amortization | `DepreciationDepletionAndAmortization` | 829 | 942 | 114 | 0.0 % | 46.5 % |
| restructuring | `RestructuringCharges` | 536 | 649 | 119 | 0.6 % | 24.5 % |
| operating expenses | `OperatingExpenses`, `CostsAndExpenses` | 520 | 621 | 92 | 0.2 % | 50.1 % |
| SG&A | `SellingGeneralAndAdministrativeExpense` | 383 | 586 | 92 | 0.2 % | 32.6 % |
| dividend | `CommonStockDividendsPerShareDeclared` | 391 | 557 | 80 | 0.0 % | 2.2 % |
| share count | `WeightedAverageNumberOfDilutedSharesOutstanding` | 549 | 554 | 57 | 0.0 % | 39.7 % |
| share repurchase | `PaymentsForRepurchaseOfCommonStock` | 316 | 461 | 105 | 0.0 % | 0.2 % |
| operating cash flow | `NetCashProvidedByUsedInOperatingActivities` | 308 | 355 | 56 | 0.0 % | 52.7 % |
| R&D | `ResearchAndDevelopmentExpense` | 231 | 328 | 40 | 0.0 % | 39.6 % |
| stock compensation | `ShareBasedCompensation` | 191 | 216 | 38 | 0.0 % | 25.9 % |
| cost of revenue | `CostOfRevenue` | 99 | 158 | 27 | 0.0 % | 41.1 % |
| other income | `NonoperatingIncomeExpense` | 105 | 125 | 19 | 0.0 % | 39.2 % |
| cash taxes paid | `IncomeTaxesPaidNet` | 15 | 28 | 16 | 0.0 % | 3.6 % |
| **sum of the classes above** | | | **14,505** | | | |
| not GAAP-checkable: unmatched | | 17,428 | 22,362 | 325 | 1.7 % | 30.4 % |
| not: segment / product revenue | dimensional facts, not in `processed/` | 3,093 | 4,066 | 259 | 7.3 % | 29.3 % |
| not: operational, EBITDA, free cash flow, NOI, FFO | | 715 | 1,117 | | | |

For scale (D6 count, a close but not identical scope): revenue tier 2-3 claims not marked non-GAAP, before 2025: 5,390; capex 2,843;
gross margin 707.

## Reading
1. **The GAAP-checkable part of `other` is large**: about 14,500 tier 2-3 claims, roughly 2.7 times revenue's. Four classes are each
   the size of a metric family on their own and map to one standard concept: EPS (3,372), effective tax rate (1,753), operating
   income (1,585), net income (1,166).
2. **The sentences read as the class says** in the 15-sentence checks of these four, after lexicon v2 (REIT FFO and NOI moved out of
   EPS and operating income; "per diluted common share" now EPS). Remaining confusions seen: an EPS range stated "based on 61 million
   shares" goes to share count; some sentences guide a component ("reduce operating expenses by $190 million", "FX lowers net income
   by $20 million"), not the total a consolidated fact checks.
3. **Table rows are the main quality risk**: 39 % of EPS, 39 % of operating income and 62 % of net income claims come from table rows,
   where guidance and historical columns sit together and the extracted magnitude can come from the wrong column. Before any of these is
   scored, this risk needs an automated check (the team dropped human checks on 2026-11-12).
4. **Not counted here**: whether each company reports the concept (needs the raw companyfacts, the `src/process` owner's data); how
   many claims would resolve (revenue's tier-3 GAAP rows end scored at about 85 %); EPS-specific traps (share-count changes, discontinued
   operations).
5. `unmatched` (22,362 claims) is mixed (pension contributions, savings targets, yields, table fragments without a metric name); a
   keyword lexicon will not sort much more of it.

## Proposal for the team (a suggestion; the team decides, AGENTS.md 6.1)
- Shortlist the four income-statement lines: **operating income / margin, net income, EPS (GAAP diluted), effective tax rate**.
- Before deciding: (a) the `src/process` owner counts, from the raw companyfacts, how many of the 339 companies report each concept per
  period (cheap, local, read-only); (b) an automated check of extracted magnitudes on table-row claims (no human check, team decision
  2026-11-12).
- Then each chosen line follows the capex path of ADR-0029: a `processed/` column under a contract ADR, a written rule spec,
  verdicts in a new label run.
