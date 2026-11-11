# MS3 resolver counts for D6, the second metric family (M3-01.10)

- Inputs: label store `labels_20261106_r1` (`labels.parquet` sha256 `d95536c6b68b...`), its extraction records (`ext_doc_v1`,
  `ext_doc_v1_d25`, `ext_doc_v1_d25b`), processed run `proc_20261104_r1` (`fin_periods.parquet` sha256 `8c5afe9277b8...`).
- Code: `python -m src.resolve.d6_counts count` (`src/resolve/d6_counts.py`); outputs in `docs/evidence/ms3/d6_counts/`
  (`summary.csv`, `family_tier_basis.csv`, `company_year.csv`, `meta.json`, the blind sheet `gm_basis_sheet.csv`).
- Entry: `docs/worklog/ewu18/1110.md` "M3-01.10: count study for D6".
- **Status: counts done; the blind check of the extractor's basis field is not done** (the sheet is blank). Every basis split below is
  the extractor's (`metric.basis`, Claude Sonnet under `src/extract/prompts/rules_v1.md`), not a checked one.

## Definitions
- **Claim**: propositions de-duplicated across filings by cik + metric family + target period + comparison + magnitude; guidance
  restated in a later 10-Q or 8-K counts once, at its first issue. (The plan's within-filing key is also in `family_tier_basis.csv`.)
- **Tier**: the extractor's `resolvability_tier` (3 = direction or level + magnitude + explicit period; 2 = direction + period).
- **Before 2025**: first issued before 2025-01-01 (the development period). Held-out claims are counted by extractor fields only; no
  verdict is used anywhere in this note.
- **Not non-GAAP**: the extractor's basis is `GAAP` or `unclear` (AGENTS.md section 5: non-GAAP claims are logged, not scored).

## Counts (tier 3)

| family | claims before 2025 | not non-GAAP, before 2025 | companies (all years) | company-years with a claim (all years) | median claims per such company-year | resolvable with `proc_20261104_r1` |
|---|---|---|---|---|---|---|
| revenue (reference) | 5,970 | 4,766 | 195 | 1,298 | 4 | yes (resolver v0) |
| gross margin | 846 | **555** | 60 | 246 | 3 | yes: all 846 come from companies with first-reported gross margin in `fin_periods` (an upper bound: the target period may be missing) |
| capex | 2,708 | **2,353** | 180 | 1,308 | 2 | no: `processed/` has no capex column |

Adding tier 2 (direction + period) gives gross margin 707 and capex 2,843 claims that are not non-GAAP. By the extractor, 36 % of
gross-margin tier-3 claims before 2025 are non-GAAP (312 of 873 claim-basis pairs in `family_tier_basis.csv`), against 15 % for capex
(408 of 2,813) and 22 % for revenue (1,385 of 6,233).

## Reading
1. **Capex gives about four times the scorable claims of gross margin** (2,353 vs 555) **and three times the companies** (180 vs 60).
   For company track records, which are empty for more than half of the universe under revenue alone
   (`docs/experiments/ms3-label-coverage.md`, finding 7), breadth matters more than depth.
2. **Gross margin can be scored now; capex cannot.** `fin_periods` already carries the first-reported gross margin and its known date,
   so gross margin needs a resolver change only (M3-01.4). Capex needs a new `processed/` column first: the cash-flow concept
   (e.g. `PaymentsToAcquirePropertyPlantAndEquipment`), year-to-date values turned into quarters (Q4 = FY minus 9M), first-reported
   values. That is a `processed/` contract change, a new processed run (M3-01.1, `src/process` owner juyuanjuyuan) and a rebuild of
   everything downstream.
3. **Gross margin's basis is the weak point.** A third of its tier-3 claims are non-GAAP by the extractor, and the 555 depend on that
   field being right; the blind check (80 claims, `gm_basis_sheet.csv`) measures it. By the extractor, capex claims are non-GAAP far less often (15 %).
4. These are claims, not verdicts: how many resolve (fact present for the target period, no concept break) is known only after the
   resolver runs on them.

## Recommendation for D6 (a proposal; the team decides)
- **Score gross margin next (M3-01.4)**, tiers 3 and, after M3-01.3, 2, GAAP or unclear basis only, from the gross margin already in
  `processed/`. Cheap, inside the current data version, and inside the scope rule of AGENTS.md section 5. Before its verdicts are
  reported, finish the blind basis check; if the extractor's basis agreement is low, score only claims whose sentence says GAAP or
  shows no qualifier on re-check.
- **Add capex as the third family with M3-01.1**, in the next processed run, because it has the breadth. Owner of `src/process` to
  agree; ADR for the `processed/` contract change.
- Revisit if the blind check shows the gross-margin count is much lower than 555.
