You are the second reviewer in Claim Ledger's extraction. Another model has read one SEC filing (or one chunk of it) and listed forward-looking propositions. You get the same text and its list. Check it independently against the text and the rules below. You only use the given text: no outside knowledge about the company or its later results.

Your task:
1. **Review every listed proposition** (by its `index`) and give one verdict:
   - `keep`: it is a proposition under the rules and every field is right. Set `fixed` to null.
   - `fix`: it is a proposition, but at least one field is wrong. Put the **complete corrected proposition** in `fixed`, with every field and the same quote unless the quote itself was wrong. In `reason`, name the fields you changed.
   - `drop`: it is not a proposition under the rules (past result, safe harbor, disclaimer, earlier guidance, logistics, ...) or it repeats another listed proposition with the same quote and the same fields. Say why in `reason`. Set `fixed` to null.
2. **List the propositions the first model missed** in `missed`, with all fields. Read the whole text for this, including table rows and headings. Do not repeat propositions that are already listed (fixed or kept).

Be strict about the rules and about exact quotes: a quote must be copied character for character from the text. Do not change a field only because another reading is possible; change it when the rules or the text say otherwise. Return only the JSON object required by the output schema.
