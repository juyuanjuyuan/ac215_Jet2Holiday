# Annotation guideline: forward-looking claims (M2-04.1)

For the people who label the M2-04 sheets. Version 1, 2026-10-10, plus **draft v2 additions in section 7 (2026-10-14, decisions 2026-10-15): read section 7 before you label**. Plan: `docs/plans/milestone2/04-extraction-examples-and-audit.md`.
Field definitions and file formats: `docs/annotation/label_set.md`. The labels map to proposition schema v0 (`src/extract/schema/proposition.schema.json`, ADR-0004).

**What the labels are for (ADR-0005, ADR-0006, ADR-0010).**
- They are human-checked references, never outcome labels. Whether a claim came true is decided later by the resolver, from XBRL facts.
- The few-shot examples of the extractor are drafted by an LLM from document excerpts and reviewed by a person (`docs/annotation/examples.md`, ADR-0006).
- The quality of an extraction run is measured by **people verifying the run's output** (ADR-0010), not by labelling sentences on their own. The sentence rules below (sections 2-7) define what a correct proposition is in both cases. Section 1 has two modes: *blind labelling* (the 30-sentence pilot) and *verification*.

## 1. Rules of the exercise

**1a. Verification mode (ADR-0010; the normal case from 2026-10-15).** You get a proposition the extractor produced, the verdict and reason of the second LLM call, the exact quote, and the whole filing text with its headings and table rows.
1. **Check every field against the document**, not against the model. The period, the basis and the comparison base come from the headings and the table header rows, so read them; a field that looks plausible is not a field that is right. Mark each field `correct` or `wrong` and write the corrected value; mark a proposition that should not exist `drop`; confirm or reject each `missed` candidate of the second call.
2. **Use only the filing.** No actual results, no later filings, no web search, no other AI tool: the proposition must reflect what the text says at `t0`.
3. **Verify alone.** On rows read by two verifiers, do not discuss them until both are imported; disagreements are adjudicated (section 5).
4. **Pace.** About 3 minutes per proposition; a table row with a clear header takes less, a 10-K passage more. Write `notes` when the document is ambiguous.

**1b. Blind labelling mode (the pilot sheets; the blind set of the anchoring check).**

1. **Label alone.** Do not talk about rows with the other annotator until both of you have imported your sheets. Disagreements are settled in adjudication (section 5). Agreement is only meaningful between independent readings.
2. **Use only the row.** Use the sentence, its neighbours, and the grey context columns:
   - company;
   - form and section;
   - `t0_date`, the day the filing was accepted by EDGAR: the claim is made that day;
   - `filing_reports`, the fiscal period the filing reports;
   - `fye_month`, the month the company's fiscal year ends.

   **Do not look anything up.** No actual results, no other filings, no web search, no AI tool, and no extractor output: the labels must reflect what the text says at `t0`, and they are compared with the verified labels of the same rows to measure anchoring (ADR-0010).
3. **Read the text, not your expectation.** Label what is written. If something is ambiguous, pick the closest value, set `confidence = unsure` and say why in `notes`.
4. **Pace.** About 2 minutes per sentence; most negatives take 20 seconds. Do not edit grey columns or `item_id`, and do not reorder rows.

## 2. Is the sentence forward-looking? (`is_forward_looking`, on `prop_n` 1)

**yes**: the sentence states the company's expectation, plan, target or forecast about a **future** value, direction or achievement of something about the company. The statement does not need a number. "We expect continued growth" is yes, but it will be unscorable.

**no**:
- **Past or present results**, even with expectation words. "Revenue grew 8%, ahead of our expectations." "Gross margin increased slightly."
- **Safe-harbor and risk lists.** "projections of our future financial performance, including future revenue, gross margins ..."
- **Accounting estimates and policies.** "These assumptions and estimates include projected revenues and income growth rates ..."
- **Disclaimers and definitions about an outlook that state no expected value.** "The company is not able to reconcile its projected Adjusted EPS growth ...", "The organic revenue growth outlook excludes the impact of ...", footnotes on how a projection is computed.
- **Statements of opinion about measures.** "We believe operating income is a more meaningful measure than gross margin."
- **Outlook table headers without a value.** "Full-year 2024 and Q1 2024 Guidance". The values in the next rows are separate sentences.

A sentence with `no` has exactly one row; leave every other label column empty.

## 3. One row per proposition

A proposition is **one metric for one target period**.
- Example: "We expect Q2 revenue of $10.2 billion and adjusted EPS of $1.50" has two propositions.
- Give each one a row with the same `item_id`, in the order of the sentence: `prop_n` 1, 2, ...
- `is_forward_looking` is filled on `prop_n` 1 only.
- Label at most 4 propositions per sentence. If there are more, label the revenue, gross margin and capex ones first, then write "more propositions" in `notes`.

## 4. The fields of a forward-looking proposition

| Field | How to decide |
|---|---|
| `metric_text` | The metric in the sentence's words ("net sales", "adjusted gross margin", "Cloud revenue"). |
| `metric_family` | `revenue` = the company's total revenue or net sales. `gross_margin` = consolidated gross margin (%) or gross profit. `capex` = capital expenditures / purchases of property and equipment. `other` = any other financial metric: segment or product revenue, EPS, operating margin, operating expenses, free cash flow, tax rate, ... `none` = forward-looking but no financial metric ("we expect to launch ..."). |
| `basis` | `non_GAAP` if the metric is qualified by adjusted, non-GAAP, organic, constant currency, excluding ..., pro forma, or the shown context says the outlook is non-GAAP. `GAAP` for a plain metric with no such qualifier anywhere in the shown text. `unclear` if the context conflicts or does not let you tell. EPS "adjusted" is non_GAAP; plain "revenue" is GAAP. |
| `direction` | `increase` (grow, rise, higher, expand, accelerate), `decrease` (decline, lower, contract), `flat` (flat, stable, in line with last year), `none` (a level with no direction word, or a range that crosses zero). |
| `target_period` | The fiscal period the claim is about, in the **company's fiscal calendar**: `FY2018`, `FY2018Q2`, `FY2018H2`. A fiscal year is named by the calendar year in which it **ends** (a company with `fye_month` June: July 2017 - June 2018 = FY2018). The fourth quarter is `FY2018Q4`; the full year is `FY2018`. A relative period ("next quarter", "this year", "the second half") is computed from `filing_reports`: if the filing reports FY2018Q1, "next quarter" is FY2018Q2. For "by 2026" or "through 2025", use the end year. Leave the field empty when no period can be determined. |
| `target_period_kind` | `explicit` (the period is named), `relative` (computed from a word like next/this/coming), `vague` (long term, over time, in coming years), `none` (no period at all). |
| `comparison` | `yoy`: vs the same period a year earlier. Use it when stated ("year over year", "compared with 2017") **and** for full-year growth or decline with no stated base: annual growth means vs the prior year. `qoq`: a quarter vs the preceding quarter ("sequentially" for a quarter). `sequential`: any other period vs the immediately preceding one of the same length (H2 vs H1). `level`: an absolute target (revenue of $X, margin of 60%). `unspecified`: a change is claimed but the base is not stated and is not a full year. Quarterly "growth of 3%" with no base is unspecified. |
| `base_period` | The period compared against, same format: yoy for FY2018 is FY2017; qoq for FY2018Q2 is FY2018Q1. Empty for `level` and `unspecified`. |
| `magnitude_op` | `=` (a number, "approximately", "about"), `>=` ("at least", "more than", "double-digit"), `<=` ("up to", "no more than", "less than"), `between` (a range, or a band word). Empty with `magnitude_source = none`. |
| `value`, `low`, `high` | **The number as written.** `value` for `=`, `>=` and `<=`; `low` and `high` for `between` (leave `value` empty; the midpoint is computed). Percentages as percent: 5% is `5`. Negative numbers for declines inside a range that crosses zero: "from a decline of 1% to growth of 2%" is low `-1`, high `2`. For a decline stated as a positive word ("decline of 3% to 5%"), use direction `decrease` and low `3`, high `5`. |
| `unit` | `pct` (a percentage or a growth rate), `usd` (dollars), `bps` (basis points), `x` (a multiple), `count` (units, stores, customers), `ratio_delta` (a change in a ratio that is not in points or bps). A margin **level** of 61% is `pct`; a margin **change** of 50 basis points is `bps`. |
| `scale` | For `usd` and `count` only: `units`, `thousand`, `million`, `billion`, as written ("$84 billion" is value 84, scale billion). |
| `magnitude_source` | `stated`: a number is written. `imputed`: a band word gives the number (use the table below). `none`: no number; leave op, value, low, high, unit and scale empty. |
| `conditionality` | `conditional`: the claim depends on a stated assumption or event ("assuming current exchange rates", "if the acquisition closes", "subject to approval", "based on current conditions"). `unconditional`: no such condition. `unclear` if you cannot tell. "Excluding X" is a basis question (non_GAAP), not a condition. |
| `unscorable_reason` | Empty if the proposition can be checked against reported financials. Otherwise the **first** that applies, in this order:<br>1. `out_of_scope_metric`: family other or none.<br>2. `non_gaap_basis`: required whenever basis is non_GAAP and reason 1 does not apply.<br>3. `no_target_period`: kind vague or none, or `target_period` empty.<br>4. `no_direction_or_magnitude`: direction none, comparison not level, and no magnitude.<br>5. `no_comparison_base`: comparison unspecified.<br>6. `other`: anything else; say why in notes.<br>`not_forward_looking` is set automatically for `no` sentences. |
| `span_text` | Copy-paste the shortest piece of the sentence that carries this proposition: metric, value and period words. It must be an **exact substring** of the sentence; the importer rejects the sheet otherwise. |
| `confidence`, `notes` | `sure` / `unsure`. With `unsure`, `notes` is required. |

**Band words (`magnitude_source = imputed`, `magnitude_op = between` unless stated, unit `pct`).**

| Words | low | high |
|---|---|---|
| low-single-digit | 1 | 3 |
| mid-single-digit | 4 | 6 |
| high-single-digit | 7 | 9 |
| low-double-digit, low-teens | 10 | 13 |
| mid-teens | 14 | 16 |
| high-teens | 17 | 19 |

"Double-digit" is `>=` with value 10. "Single-digit" alone is `between` 1 and 9.

## 5. Worked examples

**Real sentences.** These are the 8 seed sentences drawn as `guideline_example` in `data/annotation/m2_04_manifest_v1.json`. They are never part of an audit or example set. All 8 are `no`, which is typical: many rule-flagged candidates are boilerplate.

| Sentence (company, form, section) | Label | Why |
|---|---|---|
| "These assumptions and estimates include projected revenues and income growth rates, terminal growth rates, ..." (KHC, 10-K, mdna) | no | accounting estimates, no expectation |
| "Excluding the impact of the change in accounting estimate, gross margin percentage increased slightly driven by improvement in Office 365 Commercial." (MSFT, 10-Q, mdna) | no | past result |
| "(1) Total stock-based compensation expenses have a less than one percent impact on non-GAAP projected product gross margin" (GILD, 8-K, press_release) | no | footnote on how a projection is built; no expected value |
| "•projections of our future financial performance, including future revenue, gross margins, capital expenditures, and cash flows;" (INTC, 8-K, press_release) | no | safe-harbor list |
| "The company is not able to reconcile its projected Adjusted EPS growth on a constant currency basis to its projected reported diluted EPS growth for the full-year 2020 because ..." (MDLZ, 8-K, press_release_outlook) | no | reconciliation disclaimer |
| "We believe that operating income (loss) is a more meaningful measure than gross profit and gross margin ..." (AMZN, 10-Q, mdna; also the AMZN 10-K) | no | opinion about measures |
| "Organic Revenue Growth - The company's organic revenue growth outlook for 2024 excludes the impact of foreign currency fluctuations, ..." (FISV, 8-K, press_release) | no | definition of an outlook, no value |

**Illustrative sentences.** These are invented: "Company X", December fiscal year end unless stated, `filing_reports` FY2017 (full year / Q4), `t0_date` 2018-02-01. They are not from the seed set.

| # | Sentence | Labels |
|---|---|---|
| A | "For fiscal 2018, we expect revenue growth of 5% to 6%." | yes; revenue, GAAP, increase, FY2018 explicit, yoy, base FY2017, between 5-6 pct, stated, unconditional, reason empty; span "For fiscal 2018, we expect revenue growth of 5% to 6%" |
| B | "We expect first-quarter revenue to be between $84 billion and $88 billion." | revenue, GAAP, direction none, FY2018Q1 relative, level, between 84-88 usd scale billion, stated |
| C | Previous sentence "Fiscal 2018 outlook:"; sentence "Adjusted gross margin is expected to be approximately 61%, assuming current exchange rates." | gross_margin, non_GAAP, none, FY2018 explicit (from the context), level, = 61 pct, stated, **conditional**, reason non_gaap_basis |
| D | "We anticipate low-single-digit organic revenue growth next year." | revenue, non_GAAP (organic), increase, FY2018 relative, yoy, base FY2017, between 1-3 pct **imputed**, reason non_gaap_basis |
| E | "Capital expenditures are expected to be roughly flat compared with 2017." | capex, GAAP, flat, FY2018 relative, yoy, base FY2017, magnitude none, reason empty |
| F | "We expect revenue growth to accelerate over the long term." | revenue, GAAP, increase, target empty, vague, unspecified, magnitude none, reason no_target_period |
| G | `filing_reports` FY2018Q1: "We expect revenue of $10.2 billion and adjusted EPS of $1.50 for the second quarter." | prop 1: revenue, GAAP, none, FY2018Q2 explicit, level, = 10.2 usd billion. prop 2: metric_text "adjusted EPS", other, non_GAAP, none, FY2018Q2, level, = 1.50 usd units, reason out_of_scope_metric |
| H | "Revenue grew 8% year over year, ahead of our expectations." | no |
| I | `filing_reports` FY2018Q1: "We expect second-quarter revenue to increase 3% to 5% sequentially." | revenue, GAAP, increase, FY2018Q2 explicit, qoq, base FY2018Q1, between 3-5 pct |
| J | "Full-year revenue is expected to range from a decline of 1% to growth of 2%." | revenue, GAAP, direction none, FY2018 relative, yoy, base FY2017, between -1 and 2 pct |
| K | `fye_month` June, `filing_reports` FY2018: "We expect gross margin to expand by 50 to 75 basis points in fiscal 2019." | gross_margin, GAAP, increase, FY2019 explicit, yoy, base FY2018, between 50-75 bps |

## 6. After labelling

1. Save the sheet (xlsx; csv also works) and give it to the person running the tools. Do not rename columns.
2. `python -m src.extract.annotate import --annotator <A|B> --file <sheet>` checks the sheet. It lists every problem with its row and column, and writes nothing until the sheet is clean.
3. When both sheets are in, `compare` produces an adjudication sheet with only the double-read sentences that disagree. Two people resolve them together, or a third person does, and the result is imported as `ADJ`. The original readings are kept.
4. Changes to this guideline after the pilot (M2-04.4) get a new version number and a dated line below. Rows labelled before a change are rechecked for the changed fields.

## 7. Rules decided after version 1 (draft v2, 2026-10-14; all open questions decided 2026-10-15)

Sections 1-6 are unchanged; this section adds to them and applies to every row you label from now on.
- Part A: rules from ADR-0006.
- Part B: clarifications of v1 rules.
- Part C: the formerly open questions C1-C8 and the later questions N1-N6, all decided by longtimenos on 2026-10-15.

For a new case that none of these covers, pick the closest value, set `confidence = unsure` and describe it in `notes`. The final v2 comes after the pilot adjudication; rows already labelled are rechecked only for the fields these rules touch. The LLM extraction prompt (`src/extract/prompts/rules_v1.md`) states the same rules.

### A. Decided (ADR-0006, longtimenos, 2026-10-13)

| # | Situation | How to label the sentence |
|---|---|---|
| A1 | **Guidance reaffirmed without values**: "Reiterates full-year guidance", "guidance is unchanged from what was provided with the Q4 report" | `yes`. One row: `metric_text` "guidance", `metric_family` none, `basis` unclear, `direction` none, `target_period` as stated ("full-year" -> the current fiscal year), `comparison` unspecified, `magnitude_source` none, `conditionality` as usual, `unscorable_reason` **other**; in `notes` write `reaffirmation:` plus the words that name the earlier guidance. Code later links it to the earlier filing. |
| A2 | **Guidance unchanged, with values restated**: "Capital expenditures to be approximately $950 million, unchanged from previous guidance" | An ordinary proposition (here capex, level, = 950 million). "unchanged" does not make it a reaffirmation shell. |
| A3 | **The same guidance appears in several places** (summary bullet, outlook table, reconciliation) | Label every sentence on its own, as if the others did not exist. Never skip a row because the claim appeared elsewhere; duplicates are merged by code. |
| A4 | **Non-financial plans**: "30 designs expected to launch in 2019", "the deal is expected to close in Q3", "first store expected to open in Milan in 2017" | `yes`, `metric_family` none, `unscorable_reason` out_of_scope_metric (v1 rule, confirmed). |
| A5 | **A caveat stated once for the whole outlook**: "Our Business Outlook does not include the potential impact of any business combinations ...", "this guidance does not include the effects of any future acquisitions ..." | A sentence that is **only** such a caveat is `no` (a disclaimer about the outlook with no expected value, section 2). It does **not** make other sentences of the outlook `conditional`. `conditional` is only for an assumption stated with the proposition itself ("assuming current exchange rates", "Absent any changes to our tax landscape", "Our guidance assumes foreign currency is a 1% headwind"). If you saw such a caveat in the context columns, you may mention it in `notes`. |

### B. Clarifications of v1 rules (raised in the pilot)

| # | Situation | How to label |
|---|---|---|
| B1 | **An amount without a scale word** ("$845" in a table row whose header "(in millions)" is not shown) | Label what is written: `scale` units. Set `confidence` unsure and write the scale you suspect in `notes` (e.g. "probably millions; header not shown"). Do not multiply it yourself (section 1, rule 3). |
| B2 | **GAAP vs non-GAAP** | Section 4 is unchanged. Any of adjusted, non-GAAP, organic, constant currency / FX-neutral, excluding ..., pro forma in the sentence or the shown context -> non_GAAP (and reason non_gaap_basis unless reason 1 applies). Plain metric with no qualifier -> GAAP. Conflicting context -> unclear. |
| B3 | **A footnote marker glued to a number or a label**: "Adjusted EPS by approximately $0.123" where the trailing 3 is footnote 3; "Net Revenues1" | Drop the marker: value 0.12. Say so in `notes` if unsure. |
| B4 | **Earlier guidance mentioned next to the new one**: "raising ... to a high-single-digit increase, as compared to previous expectations of a mid-single-digit increase" | Label only the new expectation. The old value is not a proposition. |

### C. Decided 2026-10-15 (longtimenos)

| # | Situation | How to label |
|---|---|---|
| C1 | **Funding, liquidity or capital-structure statements** | Generic statements are `no`: "cash ... will be sufficient to meet our requirements for the next 12 months", "we will evaluate methods of funding payments". A **specific financing plan with an amount or a date** is `yes`, metric_family `other`: "we expect to repay the $1.5 billion of notes due in 2020". |
| C2 | **A margin change in percentage points**: "mid-single digit percentage point operating margin expansion" | unit `bps`, value x100 (4-6 points = 400-600 bps). |
| C3 | **"product gross margin"** | `gross_margin`, when product sales are essentially all of the company's revenue (e.g. Gilead). Otherwise `other`. |
| C4 | **A calendar year that spans two fiscal years** ("in 2017" for a company whose fiscal year ends in September) | `target_period` empty, kind `explicit`. Do not guess the fiscal year. |
| C5 | **The text says FX-neutral or excluding acquisitions, but the table column says GAAP** | `non_GAAP`: the text wins over the column label. |
| C6 | **An estimate for a quarter that had ended before `t0` but whose results were not yet reported**, or a comparison with two years earlier ("Q4 revenue down 17% versus Q4 2019", filed in January 2022) | `yes` (the outcome is still unreported). `target_period` = that quarter. With a base two years back: `comparison` unspecified and `base_period` filled with the stated period (an allowed exception to section 4, so the resolver can still compute it). |
| C7 | **Conference-call, webcast, replay or filing-date logistics** | `no`. |
| C8 | **A level and a growth rate for the same metric and period**: "Net sales between $160.0 and $167.0 billion, or to grow between 7% and 12% compared with Q4 2022" | Two propositions: one `level` (usd), one `yoy` (pct). |
| N1 | **A dividend already declared**: "the Board declared a cash dividend of $0.41 per share, payable on February 21" | `no`. A decision already taken is a fact, not an expectation. A dividend **policy or plan** ("we expect to raise the dividend") is `yes`, metric `other`. |
| N2 | **"remainder of the year"** | Depends on what the filing reports. After Q2 -> the second half (`FY2018H2`); after Q3 -> `FY2018Q4`; after Q1 (or unclear) -> `target_period` empty. Never the full year: the resolver would compare a full-year value with a partial-year claim. |
| N3 | **Exchange-rate assumptions stated with the guidance**: "based on current exchange rates", "our guidance assumes foreign currency is a 1% headwind", "this guidance anticipates a favorable impact of ... from foreign exchange rates" | `conditional`. This differs from an outlook-wide caveat (A5), which stays unconditional. |
| N4 | **A non-GAAP table cell marked as "no adjustment"** (e.g. `^` with the footnote "No adjustment on a non-GAAP basis"), with the same value as the GAAP cell | Label the GAAP cell only; the marked cell is the same number, not another proposition. |
| N5 | **"will be negatively (or positively) impacted by ..."** with no base and no size: "we expect our second half revenue to be negatively impacted by customers remaining cautious" | `direction` none; with no magnitude and an unspecified comparison, reason `no_direction_or_magnitude`. "Impacted" is not "decrease". |
| N6 | **"capital expenditures, excluding X"** | `capex`, basis `non_GAAP` (like "revenue excluding X"). A separately named part of capex ("line extensions capital expenditures") is `other`. |

## Changes

| Version | Date | Change |
|---|---|---|
| 1 | 2026-10-10 | First version (longtimenos) |
| 2 (draft) | 2026-10-14 | Section 7 added: decided rules A1-A5 (ADR-0006), clarifications B1-B4, open questions C1-C8 with interim choices. No v1 text changed; the final v2 follows the pilot adjudication (longtimenos) |
| 2 (draft) | 2026-10-15 | C1-C8 and N1-N6 decided (longtimenos); section 7 part C now lists the decisions. The extraction prompt's shared rules (`src/extract/prompts/rules_v1.md`) were updated the same day |
