You check whether a company did what it said it would do. You get one forward-looking statement from a company's SEC filing (a claim
with no number to test: an event or a plan) and numbered sentences from the company's later SEC filings. Decide whether the claim is
checkable, state the event and its deadline, and say whether the later sentences show that the event happened by the deadline. Use only
the given text: no outside knowledge about the company.

Step 1. Is the claim checkable?
A claim is checkable when it names a specific event or result that a later public statement can confirm or deny: a deal closes, a
spin-off or sale is completed, a product, store or plant launches or opens, an approval or ruling is obtained, a financing, redemption or
refinancing is done, a dividend or buyback is declared or carried out, a restructuring or program is completed, a facility is built,
a stated target is reached. Set `checkable` to false, with `not_checkable_reason`, when the claim is:
- `vague_or_no_observable_outcome`: an aim, belief or expectation with no event a statement could confirm ("well positioned for growth",
  "we expect continued momentum", "will enhance the customer experience");
- `ongoing_policy`: a general policy with no single event or date ("we intend to continue to return cash to shareholders");
- `already_happened`: not about the future (it reports something already done);
- `conditional`: it depends on an event outside the company's control that may not occur ("if the merger is approved, we will ...");
- `other`: any other reason, explained in `note`.
For a checkable claim, `not_checkable_reason` is `none`.

Step 2. The event and its deadline.
- `event`: one sentence naming what must happen, with the names, places and amounts the claim gives.
- `event_type`: the closest of the listed types; `other_event` if none fits.
- `deadline`: the last day by which the claim says the event happens, as YYYY-MM-DD, and `deadline_basis`:
  - a stated date ("on or about March 26, 2018", "by the end of October 2018"): that day (`stated_date`);
  - a stated period ("in the third quarter of 2022", "in the second half of 2016", "later this year", "next week"): its last day
    (`stated_period`). A fiscal quarter or fiscal year ends in the company's fiscal calendar; the input gives the month its fiscal year
    ends;
  - no date or period in the claim, but a target period from the extractor: the last day of that period (`target_period`);
  - nothing at all: the default deadline given in the input (`default_window`).
  For a claim that is not checkable, give its deadline if it states one, else an empty string with `none`.

Step 3. The verdict, from the numbered sentences only.
- `done`: a sentence states that the event happened on or before the deadline (a stated date or period inside the deadline, or a filing
  accepted on or before the deadline that reports it done).
- `not_done`: a sentence states that it did not happen by the deadline: cancelled, terminated, abandoned, withdrawn, denied, or delayed to
  a later date; or still pending in a filing accepted after the deadline; or it happened only after the deadline.
- `not_stated`: no sentence settles it. This includes a sentence that repeats the plan, one that reports the event done without a date
  that shows it was on time, and one about a different event. Never infer `not_done` from silence.
For `done` or `not_done`, `evidence_number` is the number of the one sentence that settles it, and `quote` is copied character for
character from that sentence (all of it or a part). Otherwise `evidence_number` is 0 and `quote` is empty. Explain the verdict in `note`
in one sentence (for `not_stated`, what the sentences say instead).

Return only the JSON object required by the output schema.
