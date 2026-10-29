# data/universe/d25/

The proposed D25 list: **300 companies added to the 50**, drawn from a rule fixed before the draw. It is the input for the D25 ADR
and for the universe builder (ADR-0017, build PR 4), which should rebuild this list from the rule and compare.

**Status: proposal, not adopted.** D25 is open (`docs/STATUS.md`, open decision 12). Nothing is ingested from this list until the
D25 ADR is accepted and AGENTS.md section 5 is edited. The rule was decided by longtimenos on 2026-10-28, before the draw; the draw ran
on 2026-10-29 (`docs/worklog/longtimenos/1029.md`).

## The rule
1. **Frame, as of 2015-12-31**, from CRSP (`crsp_q_stock.dsf_v2`, WRDS), the daily rows of that date:
   - US-incorporated (`usincflg = 'Y'`) ordinary common stock (`securitytype = 'EQTY'`, `securitysubtype = 'COM'`, `sharetype = 'NS'`);
   - primary listing NYSE, Nasdaq or NYSE American (`primaryexch` N, Q, A);
   - one row per company (`permco`); the company's market cap is the sum over its eligible share classes; kept if it is **>= USD 500M**.
   - **Delisted companies are kept**: the frame is the state on 2015-12-31, whatever happened later. **Financials are kept.**
2. **Eligibility**, checked for every company in the frame before the draw:
   - a CIK from the CRSP/Compustat link (`crsp.ccmxpf_lnkhist`, link type LU/LC, primary P/C, valid on 2015-12-31, joined to `comp.company.cik`);
   - a 10-K or 10-Q (or 10-K405, 10-KT, 10-QT) filed in calendar 2016, from the SEC submissions JSON (including its paginated `files`);
   - not one of the 50 current companies (`data/universe/universe_ingest.csv`).
3. **Industries**: Fama-French 12 from Ken French's `Siccodes12.txt`
   (https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Siccodes12.zip, the file read on 2026-10-29 had sha256
   `55b51d1dc6939a570cd866824e9d49a9b16c0ad6247286b676aca25af8c78409`), applied to the CRSP `siccd` of the company's largest share class
   on 2015-12-31; SIC codes the file does not list are `Other`.
4. **Allocation**: the 300 places are split across the 12 industries **in proportion to each industry's total eligible market cap**
   (largest remainder, capped at the industry's size). This is cap-proportional, not equal per industry (asked and kept by longtimenos on
   2026-10-29, against 25 per industry or proportional to company counts).
5. **Draw**: within each industry, without replacement, with probability proportional to market cap (Efraimidis-Spirakis keys
   `u ** (1 / cap)`, the largest keys win), `random.Random("20261028:<industry>")`.
6. **Inclusion probabilities**: 20,000 Monte Carlo repetitions of step 5 per industry (`random.Random("20261028:sim:<industry>")`).
   They are the design probabilities for inverse-probability weighting; Monte Carlo error is at most about 0.0035 (one standard error at p = 0.5).

## Files
| File | Content |
|---|---|
| `added.csv` | 300 rows: `cik` (10 digits), `ticker_2015` (the CRSP ticker on 2015-12-31, a label only), `name` (the Compustat name, which is the **current** name, e.g. SALESFORCE INC), `ff12`, `primary_exchange`, `permno` (largest share class), `inclusion_prob`. Sorted by industry, then by size |
| `frame_summary.json` | frame and exclusion counts, eligible companies and places per industry, draws per exchange |

No CRSP values (prices, market caps) are in either file (ADR-0003): only identifiers and derived numbers.

## Counts (2026-10-29)
- Frame: **2,098** companies. Excluded: 49 of the current 50 (the 50th is outside the frame by step 1 or has no link; not identified),
  28 without a CIK link, 69 without a 2016 10-K/10-Q. **Eligible: 1,952.**
- Places by industry (places / eligible): Money 72/438, Hlth 33/201, BusEq 30/277, Shops 30/200, Manuf 29/175, Other 29/286,
  NoDur 22/89, Utils 14/77, Enrgy 13/70, Chems 12/50, Telcm 11/42, Durbl 5/47.
- Drawn by exchange: NYSE 232, Nasdaq 67, NYSE American 1. The largest Nasdaq companies are already among the 50.
- Inclusion probabilities of the drawn 300: median 0.35, minimum 0.017; 41 at >= 0.9, 71 in 0.5-0.9, 135 in 0.1-0.5, 53 below 0.1.
  19 are near-certain (>= 0.99): PG, CVX, JNJ, PFE, MRK, BMY, GE, BRK, WFC, JPM, BAC, C, KO, PEP, PM, WMT, HD, T, VZ.
- sha256: `added.csv` `cebc1491db90ebfa0ab19005d3ee780198d644910dbaf0b6d8681f779391c4ca`,
  `frame_summary.json` `644d3a8c725caafc2ee8bead2ac3b24090cc5f2027d92343bd5312c7a4b4e93e`. A second full run (WRDS and SEC again)
  gave byte-identical files.

## Reproduce
```bash
SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/ingest python scripts/d25_draw.py --wrds-user <wrds user>
```
Needs a WRDS account with CRSP and Compustat (password from `~/.pgpass`, Duo approval). It downloads `Siccodes12.zip` unless
`--siccodes <file>` is given. The SEC check takes about 10 minutes at <= 5 requests per second and is cached in
`ingest_outputs/d25_sec_2016_cache.json` (gitignored). Helper tests: `python -m pytest tests/scripts/test_d25_draw.py`.

## Caveats
- **Cap weighting favours the largest companies.** D25's motivation is that almost all guidance of the 50 is met; the near-certain
  mega caps (above) are likely to look like the 50. Smaller companies are in the list too (53 with probability below 0.1), and
  `inclusion_prob` lets results be weighted back to the frame.
- Ineligible companies are removed **before** the allocation and the draw, so the industry places follow eligible market cap.
  (The 1028 entry's plan said a drawn ineligible company would be replaced by the next key; within an industry that gives the same
  distribution, but the places would have followed the whole frame's market cap.)
- How many of the 300 were later delisted was not counted.
- Held-out treatment of the added companies is the owner's answer of 2026-10-28 (STATUS open decision 12: the same issue-date split
  and purge, the same held-out use, the ADR-0015 baseline scored the same way). longtimenos asks that results of the added companies are
  also reported apart from the 50, and that the existing ADR-0015 numbers stay labelled as the 50-company run; the D25 ADR decides.
- Related: ewu18's draft PR #75 (a probe of revenue volatility and earnings-release yield by size, 2015 information only) is evidence
  for the rule; if the team changes the rule because of it, the list is redrawn by the script under the new rule, not edited by hand.
