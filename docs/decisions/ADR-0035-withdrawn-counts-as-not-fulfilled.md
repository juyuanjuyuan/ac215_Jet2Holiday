# ADR-0035: A withdrawn claim counts as not fulfilled

- Status: accepted 2026-11-12; the item 5 amendment (proposed 2026-11-20) accepted 2026-11-23
- Date: 2026-11-12
- Raised by: ewu18. The ADR-0022 draft (item 6, "Use downstream") left this to the team. The draft is in PR #98, closed unmerged on
  2026-11-12; branch `ewu18/resolve-m3-01-withdrawn-adr`.
- Decided by: the team, 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`). The item 5 amendment: longtimenos,
  2026-11-23 (terminal), after asking the team for its views.
- Related:
  - ADR-0022 draft: detection, task M3-01.5;
  - ADR-0032 item 4: the verdict set is unchanged;
  - ADR-0023: the label store; ADR-0028: the predictor;
  - plans M4-01, M4-03, M4-05, M4-06.

## Context
- `withdrawn` is one of the four verdicts (AGENTS.md section 5). Task M3-01.5 is to assign it when a company explicitly withdraws or
  suspends guidance it had issued. The method was decided on 2026-11-04 and is described in the ADR-0022 draft.
- No label run has a `withdrawn` verdict yet.
- The draft's default for downstream use:
  - the predictor leaves withdrawn claims out of fitting and evaluation;
  - the track record and the API show them as their own category, never as a miss.

## Options
1. The draft's default: leave withdrawn claims out, and show them apart.
2. **Count a withdrawn claim as `not_fulfilled` in every rate and every binary label.**

## Decision
**Option 2.**
1. **The verdict is kept.** The label store keeps the verdict `withdrawn` and its evidence, so the verdict set is unchanged
   (ADR-0032 item 4).
2. **It counts as a miss.** Every rate and every binary label counts `withdrawn` as `not_fulfilled`:
   - track records and base rates;
   - the predictor's binary labels and its evaluation (for example Brier against the base rate);
   - the selection analysis.

   This holds even when the reported value would have met the guidance.
3. **It is visible.** Reports give the number of withdrawn claims. The app may show "withdrawn" as the reason next to "not
   fulfilled", with a link to the withdrawal text.
4. **The value model is left to M4-01.** The predictor's value model targets the reported value. How it uses these claims is the
   M4-01 owner's choice, reported together with their count.

5. **Metric scope.** A withdrawal that names no metric applies to every metric of the company's guidance (the default of the
   ADR-0022 draft, item 1); one that names a metric applies to that metric only. Which claims it reaches by period and date follows the
   draft's item 3.
   - **Amendment (proposed 2026-11-20 by longtimenos, the M4-13 owner; accepted 2026-11-23):** a withdrawal that names no metric
     withdraws the company's financial guidance, not its non-numeric event claims (M4-13: a deal closing, a launch, an approval).
     Such a claim is reached only by a withdrawal that names its metric family.
   - **Why:** a company that withdraws "our guidance" or "our outlook" means its financial outlook. On the dry build with the tracked
     withdrawal answers, the item as first written turned 80 M4-13 rows (34 companies) into `withdrawn`, 78 of them through withdrawals
     that name no metric. With the amendment, 2 rows remain, both reached by a withdrawal that names their family.
   - **Where:** `withdrawn.reaches` (rows marked `non_numeric` by the label-store builder, `label_store_v5 --non-numeric`). Rows
     without an M4-13 verdict are unchanged.

**Not decided here:** the detection itself (M3-01.5).

## Consequences
- **Nothing changes yet.** `labels_20261106_r1` has no `withdrawn` verdict, so the rule first applies to the first label run that
  has one.
- **Who applies it:** M4-01, M4-03, M4-05 and M4-06.
- **The draft's item 6** is replaced by this ADR when ADR-0022 is merged.
- **Wording:** "a miss is not an accusation of bad faith" (AGENTS.md section 5) applies to these claims too.

## Rollback plan
The label store keeps the verdict `withdrawn`, so every rate can be recomputed under option 1. A later ADR can switch to it.
