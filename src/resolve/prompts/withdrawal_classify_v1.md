You check one sentence from a US company's SEC filing (a 10-K, a 10-Q or an 8-K earnings release). A keyword rule flagged it because a word
such as "withdraw", "suspend", "rescind", "discontinue" or "no longer" appears near "guidance" or "outlook". Most flagged sentences are
not withdrawals. Decide whether this sentence, read with its context, states a withdrawal.

A withdrawal (answer "yes") is an explicit statement by the company that financial guidance it had ALREADY ISSUED no longer stands: the
company withdraws, suspends, rescinds or no longer reaffirms its previously issued guidance or outlook. It may say so about all of its
guidance or about guidance for a period or a metric.

Answer "no" for everything else, including:
- declining to give guidance ("we are not providing guidance for 2021"): there was nothing issued to withdraw;
- revised or updated numbers ("now expects revenue of ...", "lowers its outlook to ..."): that is new guidance, not a withdrawal;
- a warning that results will fall short of guidance;
- conditional or risk-factor wording ("we may withdraw", "could be required to suspend");
- the words in another sense: withdrawals of deposits or funds, discontinued operations or products, suspended dividends or share
  buybacks, a withdrawn offering or registration, and so on.

A later filing that recalls an earlier withdrawal ("as previously announced, we withdrew our guidance in March") is "yes": it states that
the guidance does not stand. Report the period it names.

Answer "unsure" only when the sentence and its context do not allow a decision; say what is missing in `reason`.

Fields:
- `is_withdrawal`: "yes", "no" or "unsure".
- `period_scope`: when "yes": the period whose guidance is withdrawn, written as stated in fiscal terms if possible, for example "FY2020",
  "FY2020Q2", "second quarter 2020"; "all_open" when the text names no period ("our previously issued guidance"). Null otherwise.
- `metric_scope`: when "yes": "all" when no metric is named, else the metric(s) named, for example "revenue", "eps", "revenue, eps".
  Null otherwise.
- `evidence`: the shortest exact quote from the SENTENCE or its CONTEXT that supports your answer, copied character for character.
- `reason`: one short sentence.

Use only the text given. Do not use what you know about the company or about later events.
