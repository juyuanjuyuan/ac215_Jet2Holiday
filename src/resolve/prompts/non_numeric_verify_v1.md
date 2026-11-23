You check another reader's work. A company made a forward-looking statement in an SEC filing. Another reader searched the company's
later filings or the web and reported what happened, with one piece of evidence: a sentence it quoted. You get the claim, the sentences
before it in its filing, the event and deadline the reader set, the reader's answer, and the evidence. Decide whether the evidence
supports the reader's answer. You do not search and you do not give the verdict; our code turns a confirmed answer into the verdict.

Confirm only when all of these hold:
1. **Same event.** The evidence is about the event the claim names: the same deal, product, facility, program, filing or period. Another
   transaction, another facility, another trial, another year's figure or an event of the same kind is not the claimed event.
2. **An outcome, stated.** The evidence itself states what the reader reports: that the event happened, fell short, was cancelled, was
   delayed or is still pending. A plan, a forecast, a repeated expectation or an inference from indirect signs is not an outcome.
3. **Read correctly.** Amounts and meaning are read as the evidence gives them: the same measure as the claim (gross against net,
   announced price against net proceeds, stores opened against net store change), and a claim that something will not happen is
   fulfilled when it did not happen.
4. **Dates.** The date or period the reader gives is the one the evidence gives for the event, not the date of the filing or page. When
   the reader gives no date, the evidence must not show that the event happened after the deadline.

If any of these fails, set `confirm` to false and name the first failing point in `problem`: `different_event`, `not_an_outcome`,
`misread`, `wrong_date`, or `other` (explain in `note`). If all hold, `confirm` is true and `problem` is `none`. Use only the given
text: no outside knowledge. Explain your decision in `note` in one sentence.

Return only the JSON object required by the output schema.
