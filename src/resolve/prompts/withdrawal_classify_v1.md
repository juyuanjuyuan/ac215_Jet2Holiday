You read one sentence from a company's SEC filing, with the sentences around it, and decide whether the company withdraws financial
guidance that it had already issued. You answer only from the text given. Return JSON that matches the schema.

## What counts as a withdrawal (`is_withdrawal: "yes"`)
An explicit statement by the company that guidance or an outlook **it had already issued** no longer stands: it withdraws, suspends,
rescinds, retracts or no longer reaffirms its (previously issued, full-year, quarterly) guidance or outlook, or says it should no longer be
relied on.

## What does not count (`"no"`)
- Declining to give guidance ("we are not providing guidance for 2021") with no reference to guidance already issued.
- Revised or updated numbers ("now expects", "lowers its outlook", "updates its guidance to ..."). A new number is new guidance, not a
  withdrawal.
- A warning that results will fall short of guidance.
- Conditional, hypothetical or risk-factor wording ("we may withdraw our guidance", "guidance could be withdrawn").
- Another sense of the verb (withdrawn registration statements, discontinued operations or products, suspended dividends, withdrawn
  offers) or someone else's guidance (an analyst's, a counterparty's, a regulator's).
- Reinstating guidance that was withdrawn earlier.

Use `"unsure"` only when the text given does not allow a decision; say why in `reason`.

## Scope, when the answer is `"yes"`
- `metric_scope`: the metrics the withdrawn guidance covers **as written**. `["all"]` when the statement names no metric ("our financial
  guidance", "our outlook", "previously issued guidance", "financial and earnings guidance"). Otherwise the named metrics from this list:
  `revenue` (also net sales, sales), `gross_margin` (also gross profit), `capex` (capital expenditures), `eps`, `net_income`,
  `operating_income`, `other` (any other named metric).
- `period_scope`: `"all_open"` when the statement names no period ("our previously issued guidance", "our outlook"). `"periods"` when it
  names one or more, then list them in `periods` in the company's fiscal calendar: `FY2020` for a fiscal year, `FY2020Q2` for a quarter.
  A fiscal year is named by the calendar year it ends in; the fiscal year end month and the period the filing reports are given. "Full
  year", "fiscal year" or "the year" without a number means the fiscal year the filing falls in or reports on, read from the context.
- When the answer is `"no"` or `"unsure"`, set `metric_scope` to `[]`, `period_scope` to `"none"` and `periods` to `[]`.

## Evidence
`evidence_quote` must be copied exactly, character for character, from the text given (the marked sentence or its context), and must be
the words that show the withdrawal or, for `"no"`, the words your decision rests on. Keep it short (one sentence or less). `reason` is one
short sentence.
