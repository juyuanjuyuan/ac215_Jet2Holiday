# Feasibility: verifying non-GAAP and non-numeric guidance outside XBRL (exploratory)

- Input: label store `labels_20261106_r1` (development rows only, through `split.read_split`; no held-out row loaded, no verdict column
  read), the 11 extraction record files, and `proc_20261104_r1`'s `sentences.parquet` (sha256 `bea2c92dabae...`; 8-K press-release
  sentences only). Code: `python -m src.resolve.nongaap_feasibility count` (`src/resolve/nongaap_feasibility.py`); run by ewu18 on
  2026-11-12; outputs in `docs/evidence/ms3/nongaap_feasibility/`.
- Entry: `docs/worklog/ewu18/1112.md` "Feasibility count: verifying non-GAAP and non-numeric guidance outside XBRL (exploratory)".
- **Exploratory. AGENTS.md section 5 keeps non-GAAP claims unscored; nothing here changes a verdict or the scope.** A scope change is a
  team decision (AGENTS.md 6.1) with its own ADR.

## How many claims (development, first issue, de-duplicated across filings)

| group | definition (extractor fields) | claims | largest classes |
|---|---|---|---|
| non-GAAP with a magnitude | basis `non_GAAP`, tier 3 | **17,507** | EPS 3,487; EBITDA 1,723; revenue 1,380; operating income 1,015; tax rate 804; free cash flow 692; FFO 579; unmatched 4,676 |
| non-GAAP, direction only | basis `non_GAAP`, tiers 1-2 | 1,525 | EBITDA 248; EPS 145; revenue 131 |
| non-GAAP, tier 0 | basis `non_GAAP`, tier 0 | 494 | |
| GAAP, non-numeric | basis `GAAP` or `unclear`, tier 0 | **13,874** | family `none` 7,351; `other` unmatched 3,665 |

For scale: the GAAP-checkable classes of `other` have 14,505 tier 2-3 claims (`docs/experiments/ms3-other-metric-counts.md`); revenue
claims the predictor trains on: 3,989.

## Non-GAAP with a magnitude: is there an actual in the company's own release?
Of 17,441 such claims with an explicit FY or FYQ target, the company's 8-K press release for the target period (fiscal year and
quarter match, accepted after the claim) is found for **17,110 (98 %)**; for **10,623 (61 %)** the release has at least one *candidate*
sentence (the claim's metric keyword, a non-GAAP marker, a number, not forward-looking). `unmatched` claims have no metric keyword, so
they get no candidate by construction (4,548 of their releases are found).

**Reading of `match_check.csv` (40 seeded pairs, first candidate per claim), by the agent session that wrote this note; indicative only,
not a recorded check.** About a quarter of the first candidates state the comparable non-GAAP actual for the claim's period (for example a
Q4 non-GAAP gross margin of 80.5 % against guidance of 79-80 %, a full-year adjusted EBITDA of $5,983 million against $5,930-5,990
million). The rest fail in four ways:
1. **Period mismatch (the most common):** a full-year claim is matched to the fourth-quarter release, whose first candidate is the
   quarter's figure (e.g. Q4 adjusted EPS $1.35 against full-year guidance of $4.07). The full-year figure is often elsewhere in the
   same release.
2. **No value:** headers, definitions and boilerplate ("Table 2: Adjusted EBITDA", "See Non-GAAP Financial Measure Definitions").
3. **Narrative without the metric's number** ("the increase in GAAP and non-GAAP SG&A expenses ... was primarily ...").
4. **A different measure:** GAAP instead of non-GAAP, a segment, or another adjustment ("excluding the impact of foreign exchange").

So the actual is usually *in* the release (98 % have the release, 61 % a candidate sentence), but a keyword match picks the right
sentence only about a quarter of the time.

## GAAP non-numeric (events and plans)
13,874 claims; by the event lexicon: investment or capacity 888, restructuring or cost programs 570, launches or openings 549, financing
537, capital-return policy 520, deal closings 462, regulatory or legal 361, ESG 73, spin-offs 70; **9,844 (71 %) match no event type**
(qualitative statements without a checkable event). Not matched to later filings yet.

## What a scope proposal would need (a suggestion, not a decision)
1. **Non-GAAP with a magnitude** is the largest pool (17,507 claims, larger than every GAAP pool) and its answer is in a source we already
   hold. Verifying it needs (a) a better matcher: period-aware (full-year columns and "full year" phrases for FY claims), the metric and a
   number in the same clause, headers and definitions dropped; most likely an LLM reading the target-period release and returning the
   reported non-GAAP value with its quoted sentence, under a cost cap (AGENTS.md 6.3); (b) a blind human check of the returned values on
   a sample before any verdict is used; (c) a separate verdict source (`company_release`), reported apart from XBRL verdicts, because the
   company defines and may redefine the measure.
2. **Non-GAAP direction only** (1,525) can follow once (1) exists, on the same actuals.
3. **GAAP non-numeric**: start with the event types that later filings state explicitly (deal closings, spin-offs, regulatory approvals,
   financing), about 1,400 claims; the 71 % without an event type stay logged and unscored.
