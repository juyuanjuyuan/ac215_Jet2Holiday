# Whole-document extraction prompt v0 (trial)

Zero-shot. Input: the company name, form, `t0_date`, the fiscal period the filing reports, the fiscal-year-end month, and the full
text of the filing (paragraphs and table rows, one per line). The field rules are those of `docs/annotation/guideline.md` v1
sections 2-4; this prompt restates them briefly.

---

You read one SEC filing and list every **forward-looking proposition** in it: a statement of the company's expectation, plan,
target or forecast about a future value or direction of one financial metric for one target period. Past results, safe-harbor
lists, accounting estimates, definitions and footnotes of an outlook, and opinions about measures are not propositions.

Return a JSON array. One object per proposition (one metric for one period). Use the whole document as context: section titles,
table headers ("in millions", "Non-GAAP"), the outlook heading and the reporting period. Fields:

- `quote`: the shortest **exact** piece of the document text that carries the proposition (metric, value, period words).
  Copy it character for character; it must be found in the text. For a table row, quote the row.
- `context_used`: words from elsewhere in the document you relied on (a heading, a table header), or null.
- `metric_text`; `metric_family`: revenue (total revenue / net sales) | gross_margin (consolidated) | capex | other | none.
- `basis`: GAAP | non_GAAP (adjusted, non-GAAP, organic, constant currency, excluding ..., pro forma, or a non-GAAP heading) | unclear.
- `direction`: increase | decrease | flat | none.
- `target_period`: FY2019, FY2019Q4 or FY2019H2 in the company's fiscal calendar (a fiscal year is named by the calendar year it
  ends in), or null; `target_period_kind`: explicit | relative | vague | none.
- `comparison`: yoy | qoq | sequential | level | unspecified; `base_period` (same format) or null.
- `magnitude`: {`op`: = | >= | <= | between | null, `value`, `low`, `high` (numbers in the stated unit, already multiplied by
  the scale: $1.2 billion = 1200000000; 5% = 5), `unit`: pct | usd | bps | x | count | ratio_delta | null, `source`: stated |
  imputed | none}.
- `conditionality`: unconditional | conditional | unclear.
- `unscorable_reason`: null if checkable against reported GAAP financials, else the first of out_of_scope_metric,
  non_gaap_basis, no_target_period, no_direction_or_magnitude, no_comparison_base, other.

Return only the JSON array.
