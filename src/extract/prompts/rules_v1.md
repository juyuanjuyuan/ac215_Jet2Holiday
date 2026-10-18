# Shared rules (extraction and verification use the same text)

## What counts as a proposition
List every **forward-looking proposition** in the text. A proposition is the company's stated expectation, plan, target or forecast for **one metric (or one plan) for one target period**. A sentence or table row with several metrics or periods gives several propositions. Output them in document order.

**Not propositions** (output nothing for them):
- Past or current results, even with expectation words ("results exceeded our guidance", "in line with expectations").
- Safe-harbor and risk-factor lists, and lists of the topics forward-looking statements may cover.
- Accounting estimates and assumptions (impairment tests, discount rates, useful lives).
- Definitions, footnotes and disclaimers about an outlook that state no expected value. This includes a sentence that only says the outlook excludes future acquisitions, impairments or similar.
- Earlier guidance quoted for comparison ("compared to our prior forecast of 6% to 8%"): only the new expectation is a proposition.
- Guidance for a period that had already ended before the filing date, shown next to actual results.
- Conference-call, webcast, replay and filing-date logistics.
- Generic funding or liquidity statements: "cash ... will be sufficient to meet our requirements for the next 12 months", "we will evaluate methods of funding".
- A dividend already declared ("the Board declared a cash dividend of $0.41 per share, payable on ..."): a decision taken is a fact.
- A non-GAAP table cell marked as having no adjustment (e.g. `^` with the footnote "No adjustment on a non-GAAP basis") that repeats the GAAP value: extract the GAAP cell only.
- Table headers without values.

**Are propositions:**
- **Non-financial plans** (store openings, product launches, deal closings): metric_family `none`, unscorable_reason `out_of_scope_metric`.
- **Every occurrence** of the same guidance (summary bullet, outlook table, reconciliation table): output each one. Duplicates are merged later by code.
- **A level and a growth rate** for the same metric and period ("between $160.0 and $167.0 billion, or to grow between 7% and 12%"): two propositions, one `level` and one `yoy`.
- **A specific financing plan** with an amount or a date ("we expect to repay the $1.5 billion of notes due in 2020"): metric_family `other`.
- **A dividend policy or plan** ("we expect to raise the dividend"): metric_family `other`.
- **An estimate for a period that has ended but whose results are not yet reported** (e.g. an investor update in January about the fourth quarter): a proposition for that period.

## Fields
- `quote`: the shortest **exact** piece of the given text that carries the proposition. Copy it character for character, including symbols, footnote digits and table separators ` | `. For a table row, quote the whole row. Several propositions may share one quote (e.g. GAAP and non-GAAP columns of one row).
- `context_used`: the heading, table header or other words elsewhere in the text you relied on (period, basis, scale, condition), or null.
- `metric_text`: the metric in the text's words.
- `metric_family`:
  - `revenue`: the company's total revenue or net sales, including "organic" or "constant currency" versions;
  - `gross_margin`: consolidated gross margin (%) or gross profit; "product gross margin" counts when product sales are essentially all of the company's revenue, otherwise it is `other`;
  - `capex`: total capital expenditures or purchases of property and equipment, including "capital expenditures excluding X" (then basis `non_GAAP`); a separately named part of capex is `other`;
  - `other`: any other financial metric (segment or product revenue, EPS, operating income or margin, expenses, tax rate, cash flow, share repurchases, partial capex);
  - `none`: no financial metric (plans, launches, deals, or reaffirmed guidance without values).
- `basis`:
  - `non_GAAP` if the metric is adjusted, non-GAAP, organic, constant currency, FX-neutral, excluding ..., or pro forma, or if the shown context says that guidance is non-GAAP. Text overrides a table column label;
  - `GAAP` for a plain metric with no such qualifier;
  - `unclear` if the context conflicts or does not let you tell.
- `direction`:
  - `increase`, `decrease` or `flat`;
  - `none` for a level without a direction word, or a range that crosses zero;
  - "will be negatively (or positively) impacted by ..." with no base and no size is `none`: an impact is not a decrease.
- `target_period`:
  - the fiscal period in the company's fiscal calendar: `FY2019`, `FY2019Q2` or `FY2019H2`. A fiscal year is named by the calendar year it ends in (fiscal year end month is given). The fourth quarter is `FY2019Q4`;
  - relative words ("next quarter", "second half", "full year", "next year") are computed from the period the filing reports;
  - "remainder of the year": after a Q2 report it is the second half (`FY2018H2`), after a Q3 report the fourth quarter (`FY2018Q4`), otherwise null. Never the full year;
  - null if it cannot be determined, or if a calendar year spans two fiscal years of the company.
- `target_period_kind`:
  - `explicit`: the period is named in the text or a heading;
  - `relative`: computed from a relative word;
  - `vague`: "long term", "over time", "coming years";
  - `none`: no period.
- `comparison`:
  - `yoy`: vs the same period a year earlier, including full-year growth with no stated base;
  - `qoq`: a quarter vs the preceding quarter;
  - `sequential`: another period vs the preceding one;
  - `level`: an absolute target;
  - `unspecified`: a change without a stated base that is not a full year.
- `base_period`: the period compared against, in the same format; null for `level` and `unspecified`. One exception: a comparison with a period other than the year before (e.g. "versus the fourth quarter of 2019" in a 2021 outlook) is `unspecified` with `base_period` set to that stated period.
- `magnitude`:
  - `op`: `=` (a number, "approximately", "about"), `>=` ("at least", "more than", "double-digit"), `<=` ("up to", "less than") or `between` (a range or a band word); null if no magnitude.
  - `value`, `low`, `high`: numbers already multiplied by the scale, so usd values are in dollars ("$1.2 billion" -> 1200000000; "(in millions)" in a header applies to the row). `value` is for `=`, `>=` and `<=`; `low` and `high` are for `between`.
    - Per-share amounts are not scaled.
    - Percent as percent: 5% -> 5.
    - "($0.02)" or "$(150)" is negative.
    - A decline written with positive numbers ("decrease 2% to 3%") keeps low 2, high 3 with direction `decrease`.
    - A trailing footnote digit glued to a number is not part of it ("$0.123" with footnote 3 -> 0.12).
    - A margin change in percentage points is written in bps (4-6 points -> 400-600).
  - `unit`: `pct`, `usd`, `bps`, `x`, `count` or `ratio_delta`.
  - `source`: `stated` (a number is written), `imputed` (a band word) or `none` (no number; then op, value, low, high and unit are null).
  - Band words:
    - low-single-digit 1-3, mid-single-digit 4-6, high-single-digit 7-9;
    - low-double-digit and low-teens 10-13, mid-teens 14-16, high-teens 17-19;
    - "low- to mid-single digit" 1-6;
    - "double-digit" >= 10;
    - "single-digit" 1-9.
- `conditionality`:
  - `conditional` only if an assumption is stated with this proposition itself ("assuming current exchange rates", "based on current exchange rates", "absent any changes to our tax landscape", "this guidance anticipates a favorable impact of ... from foreign exchange rates");
  - `unconditional` otherwise. An exclusion ("excluding X") is a basis question, not a condition;
  - `unclear` if you cannot tell.
- `general_caveat`: if the outlook this proposition belongs to has a caveat stated once for all of it (e.g. "this guidance does not include the effects of any future acquisitions ..."), copy that caveat sentence; otherwise null. It does not make the proposition conditional.
- `reaffirmation_refers_to`: for guidance reaffirmed **without restating values** ("Reiterates full-year guidance", "guidance is unchanged from what was provided with the Q4 report"), output one proposition with:
  - metric_family `none`, basis `unclear`, direction `none`, comparison `unspecified`, magnitude source `none`, unscorable_reason `other`;
  - this field set to the words that name the earlier guidance.
  
  If the values are restated ("capex of about $950 million, unchanged from previous guidance"), it is an ordinary proposition and this field is null.
- `unscorable_reason`: null if the proposition can be checked against reported GAAP financials. Otherwise the first that applies:
  1. `out_of_scope_metric`: family `other` or `none`, except reaffirmations, which use `other`;
  2. `non_gaap_basis`;
  3. `no_target_period`: kind vague or none, or no period;
  4. `no_direction_or_magnitude`: direction none, comparison not level, and no magnitude;
  5. `no_comparison_base`: comparison unspecified;
  6. `other`.
