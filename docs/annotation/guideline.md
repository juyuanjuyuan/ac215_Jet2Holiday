# Annotation guideline: forward-looking claims (M2-04.1)

For the people who label the M2-04 sheets. Version 1, 2026-10-10. Plan: `docs/plans/milestone2/04-extraction-examples-and-audit.md`.
Field definitions and file formats: `docs/annotation/label_set.md`. The labels map to proposition schema v0 (`src/extract/schema/proposition.schema.json`, ADR-0004).

**What the labels are for (ADR-0005).**
- They are human-checked references. Some become few-shot examples for the LLM extractor; the rest measure how well that extractor reads sentences.
- They are not outcome labels. Whether a claim came true is decided later by the resolver, from XBRL facts.

## 1. Rules of the exercise

1. **Label alone.** Do not talk about rows with the other annotator until both of you have imported your sheets. Disagreements are settled in adjudication (section 5). Agreement is only meaningful between independent readings.
2. **Use only the row.** Use the sentence, its neighbours, and the grey context columns:
   - company;
   - form and section;
   - `t0_date`, the day the filing was accepted by EDGAR: the claim is made that day;
   - `filing_reports`, the fiscal period the filing reports;
   - `fye_month`, the month the company's fiscal year ends.

   **Do not look anything up.** No actual results, no other filings, no web search, no AI tool: the labels must reflect what the text says at `t0`.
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

## Changes

| Version | Date | Change |
|---|---|---|
| 1 | 2026-10-10 | First version (longtimenos) |
