# data/universe/d25/

The proposed D25 list: **300 companies added to the 50**, drawn by a rule. It is the input for the D25 ADR
and for the universe builder (ADR-0017, build PR 4), which should rebuild this list from the rule and compare.

**Status: proposal, not adopted.** D25 is open (`docs/STATUS.md`, open decision 12). Nothing is ingested from this list until the
D25 ADR is accepted and AGENTS.md section 5 is edited. longtimenos decided the rule on 2026-10-28/29. No claim, verdict or outcome of
any company was looked at to make it (`docs/worklog/longtimenos/1028.md`, `1029.md`).

## The rule
1. **Frame, as of 2015-12-31**, from CRSP (`crsp_q_stock.dsf_v2`, WRDS), the daily rows of that date:
   - US-incorporated (`usincflg = 'Y'`) ordinary common stock (`securitytype = 'EQTY'`, `securitysubtype = 'COM'`, `sharetype = 'NS'`);
   - primary listing NYSE, Nasdaq or NYSE American (`primaryexch` N, Q, A);
   - one row per company (`permco`); the company's market cap is the sum over its eligible share classes; kept if it is **>= USD 100M**.
   - **Delisted companies are kept**: the frame is the state on 2015-12-31, whatever happened later. **Financials are kept.**
2. **Eligibility**, checked for every company in the frame before the draw:
   - **a CIK for the issuer of the security on 2015-12-31.** The candidates are:
     1. the CUSIP -> CIK links of WRDS SEC Analytics (`wrdssec.wciklink_cusip`) for the security's CRSP CUSIP on that day, valid on that day (validated links first);
     2. then the Compustat CIK (CRSP/Compustat link LU/LC, primary P/C, valid on 2015-12-31, then `comp.company.cik`).

     The first candidate that filed a 10-K/10-Q in 2016 **and** whose SEC name in 2015-2016 matches the CRSP issuer name on 2015-12-31 is taken.
     If none matches, the first one that filed in 2016 is taken, and it must have a hand-checked verdict in `cik_review.csv`: `same` keeps it, `wrong` excludes the company.
     The script stops without writing a list while a mismatch has no verdict.
   - a 10-K or 10-Q (or 10-K405, 10-KT, 10-QT) filed in calendar 2016, from the SEC submissions JSON (including its paginated `files`);
   - not one of the 50 current companies: the PERMNO is in `src/ingest/config/crsp_links.csv`, or the chosen CIK is in
     `data/universe/universe_ingest.csv`.
3. **Industries**: Fama-French 12 from Ken French's `Siccodes12.txt`
   (https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Siccodes12.zip, the file read on 2026-10-29 had sha256
   `55b51d1dc6939a570cd866824e9d49a9b16c0ad6247286b676aca25af8c78409`), applied to the CRSP `siccd` of the company's largest share class
   on 2015-12-31. SIC codes the file does not list are `Other`.
4. **Allocation**: the 300 places are split across the 12 industries **in proportion to each industry's total eligible market cap**
   (largest remainder, capped at the industry's size).
5. **Draw**: within each industry, a **simple random sample** without replacement, so every eligible company in the industry is equally
   likely: `random.Random("20261028:<industry>").sample(...)` over the industry's companies sorted by CIK.
6. **Inclusion probability** of a company = its industry's places / its industry's eligible companies (exact). Use it for
   inverse-probability weighting.

### How the rule got here
1. **First version (2026-10-28):** threshold USD 500M, and a draw weighted by market cap within each industry. Its list
   (sha256 `cebc1491...c4ca`) had median market cap of USD 13.8B. 19 mega caps were near-certain picks.
2. **Why it changed:** longtimenos asked whether that list would fix D25's problem (almost all guidance of the 50 is met). It would add misses in count but probably not lower the fulfillment rate, because large companies tend to guide conservatively.
3. **What changed (longtimenos, 2026-10-29):**
   - the cap-weighted allocation across industries was kept, against 25 per industry or proportional to company counts;
   - the draw within each industry became uniform;
   - the threshold was lowered to USD 100M, against no threshold. Below about USD 100M many companies give no quantitative guidance, and extraction costs the same per company.
4. **What the decision used:** only the composition of the lists and the frame's size bands. No outcome data was used.
5. **CIK source fixed (2026-10-29, the same day; longtimenos approved the fix and the redraw).**
   - **How it was found:** reviewing the CRSP link table for the second version's list. That list's CIKs came from `comp.company.cik`, which is today's CIK.
   - **What was wrong:** in about 17 of the 2,864 eligible companies, today's CIK belonged to another filer:
     - a later acquirer that took the name: TCF Financial got Chemical Financial's CIK, and Dime Community got Bridge Bancorp's;
     - a subsidiary filer: PG&E Corp got Pacific Gas & Electric's, Exelon got PECO's, and Ameren got Union Electric's;
     - others: GM got Motors Liquidation's, and Starz got Liberty Interactive's.
   - **What was tried first:** `wrdssec.wciklink_gvkey` gave the same wrong CIKs.
   - **The fix:** the CUSIP link of step 2 plus the name check. 20 names were left unmatched; 17 of them were checked by hand into
     `cik_review.csv`: 1 wrong (RENT), the rest abbreviations, spellings or successors. The other 3 matched once their SEC names were fetched again.
   - **Effect:** the draw sorts companies by CIK, so changed CIKs changed the draw. The second version's list (sha256 `4fc3d93b...baf6`, pushed to PR #77) was replaced. 44 of its companies are in the new list.

## Files
| File | Content |
|---|---|
| `added.csv` | 300 rows: `cik` (10 digits), `ticker_2015` (the CRSP ticker on 2015-12-31, a label only), `name` (the CRSP issuer name on 2015-12-31), `ff12`, `primary_exchange`, `permno` (largest share class), `inclusion_prob`. Sorted by industry, then by size |
| `cik_review.csv` | the hand-checked verdicts for CIKs whose SEC name does not match the CRSP name (17 rows; checked by the agent for longtimenos, 2026-10-29) |
| `frame_summary.json` | frame and exclusion counts, eligible companies and places per industry, draws per exchange |

No CRSP values (prices, market caps) are in either file (ADR-0003). Both hold only identifiers and derived numbers. The market-cap
figures below are summary statistics printed to the terminal by the script.

## Counts (2026-10-29, final)
- **All US common stocks on 2015-12-31 by market cap** (3,888 companies):
  | Market cap | Companies |
  |---|---|
  | < 100M | 821 |
  | 100-250M | 516 |
  | 250-500M | 453 |
  | 0.5-2B | 947 |
  | 2-10B | 768 |
  | >= 10B | 383 |
- **Frame (>= 100M): 3,067 companies.**
- **Excluded:**
  - the 50 current companies (all 50 are in the frame);
  - 11 without any CIK;
  - 38 without a 2016 10-K/10-Q;
  - 1 whose only CIK was wrong (`cik_review.csv`).
- **Eligible: 2,966.** CIK source:
  | Source | Companies |
  |---|---|
  | CUSIP link | 2,836 |
  | CUSIP link, name checked by hand | 12 |
  | Compustat | 115 |
  | Compustat, name checked by hand | 4 |
- **Places by industry (places / eligible, inclusion probability):**
  | Industry | Places / eligible | Inclusion probability |
  |---|---|---|
  | Money | 71/711 | 0.100 |
  | Hlth | 31/349 | 0.089 |
  | Other | 31/437 | 0.071 |
  | BusEq | 29/405 | 0.072 |
  | Manuf | 28/238 | 0.118 |
  | Shops | 28/284 | 0.099 |
  | NoDur | 21/132 | 0.159 |
  | Enrgy | 18/116 | 0.155 |
  | Chems | 13/65 | 0.200 |
  | Utils | 13/91 | 0.143 |
  | Telcm | 12/73 | 0.164 |
  | Durbl | 5/65 | 0.077 |
- **Drawn by exchange:** NYSE 142, Nasdaq 148, NYSE American 10.
- **Market-cap quartiles of the drawn 300 (USD bn):** 0.4 / 1.4 / 4.3. All eligible companies: 0.4 / 1.1 / 3.5.
- **Checks:**
  - 300 unique CIKs and PERMNOs, 0 blank fields;
  - none of the 50, by CIK or PERMNO;
  - all filed a 2016 10-K/10-Q;
  - every CIK's SEC name matches CRSP or has a `same` verdict.
  - a second full run (WRDS and SEC again) gave byte-identical files.
- **sha256:**
  - `added.csv`: `7b7f73cd1df0832c685d511bc4eddc0a591ed952d59968a9df3a77fc780c7f52`
  - `frame_summary.json`: `8b202cde18f6d40b9ca3a9e899b579abf9644a48ca85f9da274a91635c03b523`

## Reproduce
```bash
SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/ingest python scripts/d25_draw.py --wrds-user <wrds user>
```
- **WRDS:** needs an account with CRSP, Compustat and WRDS SEC Analytics. The password is read from `~/.pgpass`, and the login needs Duo approval.
- **Industry file:** the script downloads `Siccodes12.zip` unless `--siccodes <file>` is given.
- **SEC check:** about 3,000 companies at <= 5 requests per second, about 15 minutes. It is cached, with the SEC names, in the gitignored `ingest_outputs/d25_sec_2016_v2_cache.json`.
- **Helper tests:** `python -m pytest tests/scripts/test_d25_draw.py`.

## Caveats
- **Guidance yield is unknown.** Smaller companies issue quantitative guidance less often, so the added companies may produce fewer
  scorable claims per company than the 50, while extraction costs about the same per company (ADR-0017 A3: up to USD 25 each).
  Their XBRL is also more likely to give `indeterminate` verdicts.
- **Industry places follow market cap, but companies within an industry do not.** Results pooled across industries should be
  weighted by `inclusion_prob` to stand for the frame.
- **Ineligible companies are removed before the allocation and the draw**, so the industry places follow eligible market cap.
- **Not counted:** how many of the 300 were later delisted.
- **Held-out treatment of the added companies:**
  - the owner's answer of 2026-10-28 is in STATUS open decision 12: the same issue-date split and purge, the same held-out use, and the ADR-0015 baseline scored the same way;
  - longtimenos asks that results of the added companies are also reported apart from the 50, and that the existing ADR-0015 numbers stay labelled as the 50-company run;
  - the D25 ADR decides.
- **Related work:** ewu18's draft PR #75 probes revenue volatility and earnings-release yield by size, using 2015 information only. If the team changes the rule because of it, rerun the script under the new rule; never edit the list by hand.
