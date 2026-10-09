# docs/requirements/

The original project proposals are preserved as historical submissions. The owner-reported team scope update on 2026-10-09 is accepted in [ADR-0005](../decisions/ADR-0005-single-outcome-task.md) and implemented in `docs/plans/`: learn only outcome prediction, use LLM few-shot extraction as preprocessing, and start with an ordinary LLM outcome baseline on structured claims. This update supersedes the proposals' extractor-training/distillation/grid obligations.

For other scope questions the proposals remain the source of truth; `AGENTS.md` section 5 distils what both versions agree on.

| File | What it is |
|---|---|
| `proposal-detailed-2026-09-24.md` | "Claim Ledger — AC215 MS1 Project Proposal", dated Sep 24, 2026, by @Juyuan. Methodology-heavy: three layers, proposition schema, selection correction, conformal prediction, trading test, 36-run LoRA grid |
| `proposal-team-5-authors.md` | The five-author team version: background, scope and objectives, milestone and risk tables, extension goals |

Both were pasted into this repo on 2026-10-03 from the owner's copies. Changes versus the pasted text: tables flattened by copy-paste were rebuilt as Markdown tables,
display equations were wrapped in `$$`, and the authors' email addresses were left out. The wording is otherwise unchanged. Which one is newer is not recorded here.

## Where the two versions disagree (needs a team decision before building on either)

No ranking between the versions has been decided. Until it is, follow what both agree on and treat each row below as an "ask first" (AGENTS.md section 6). Record the outcome as an ADR.

| Topic | Team version | Detailed version |
|---|---|---|
| Data versioning | "data versioning" in MS2, tool not named | DVC |
| Training platform and tracking | Vertex AI pipelines, tracked in Weights & Biases (MS3) | Tracker not named; reuse an existing scheduler and logging conventions; every run logs config, seed, data version, metrics |
| Serving | Cloud Run (MS3), GKE (MS5) | GKE |
| Batch LLM inference | historical GPU server wording | vLLM named |
| Trading-strategy test | Objective 6, and also listed under Extension Goals | Core, MS4 (event study plus long-short portfolio) |
| Metric families | Revenue first; "remaining metrics" at MS3 | Revenue growth first, gross margin second (only if enough guidance is GAAP), capex as the fallback |
| Milestone contents | Per-milestone table in the file | Different allocation (for example selection correction and the full grid at MS4) |

Extraction now uses fixed pretrained LLM inference (ADR-0005); D5 selects provider/model and caps without assuming local GPU hosting.

## Other things to know

- The raw layer covers filings from **2016-01-01** (`src/ingest/README.md`); both proposals say "from 2015". The 2015-2024 development / 2025+ held-out split by claim issue date is unaffected.
- Both proposals describe the universe as "the 50 largest US companies among Nasdaq-100 constituents as of December 2015". The universe actually built (`data/universe/README.md`) is the 50 largest **Nasdaq-listed US companies**
  from the 2015-12-09 Nasdaq list with a 2015-12-31 boundary recompute: not limited to the Nasdaq-100 (49 of 50 are members; CME is not). Either the proposal wording or the universe has to be aligned (see `docs/STATUS.md`, caveat 9).
- The team version contains the token "Jev" (for example "open and closed source models access (Jev)", "Jev-like model"), which looks like a copy-paste substitution for a model name. The text is left as pasted; clarify with its author.
- The detailed version lists two authors with placeholder surnames and has "(Wireframes to be attached)" and an open question on milestone dates.
