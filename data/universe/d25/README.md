# data/universe/d25/

The D25 list: **300 companies added to the 50**, drawn by a rule.

**Status: adopted 2026-10-29 by the team (ADR-0020, PR #78).** The universe is the 50 plus these 300; AGENTS.md section 5 says so.
`scripts/d25_draw.py` is the universe builder of ADR-0017 F1 for this addition. Ingest reads `data/universe/universe_ingest_all.csv`
(the 50, then these 300), and the extraction claims are `data/extraction/claims_d25.csv`; both are built from this file by
`scripts/universe_lists.py`. longtimenos decided the rule on 2026-10-28/29. No claim, verdict or outcome of any company was looked at
to make it (`docs/worklog/longtimenos/1028.md`, `1029.md`).

## The rule
1. **Frame, as of 2015-12-31**, from CRSP (`crsp_q_stock.dsf_v2`, WRDS), the daily rows of that date:
   - US-incorporated (`usincflg = 'Y'`) ordinary common stock (`securitytype = 'EQTY'`, `securitysubtype = 'COM'`, `sharetype = 'NS'`);
   - primary listing NYSE, Nasdaq or NYSE American (`primaryexch` N, Q, A);
   - one row per company (`permco`); the company's market cap is the sum over its eligible share classes; kept if it is **>= USD 100M**.
   - **Delisted companies are kept**: the frame is the state on 2015-12-31, whatever happened later. **Financials are kept.**
2. **Eligibility**, checked for every company in the frame before the draw:
   - a CIK from the CRSP/Compustat link (`crsp.ccmxpf_lnkhist`, link type LU/LC, primary P/C, valid on 2015-12-31, joined to `comp.company.cik`);
   - a 10-K or 10-Q (or 10-K405, 10-KT, 10-QT) filed in calendar 2016, from the SEC submissions JSON (including its paginated `files`);
   - not one of the 50 current companies (`data/universe/universe_ingest.csv`).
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
7. **CIK corrections** (ADR-0020 amendment, 2026-10-29): after the draw, a drawn company listed by PERMNO in `cik_corrections.csv` gets the
   corrected CIK. Applied after the draw, so the drawn companies and their inclusion probabilities do not change.

### How the rule got here
1. **First version (2026-10-28):** threshold USD 500M, and a draw weighted by market cap within each industry. Its list
   (sha256 `cebc1491...c4ca`) had median market cap of USD 13.8B. 19 mega caps were near-certain picks.
2. **Why it changed:** longtimenos asked whether that list would fix D25's problem (almost all guidance of the 50 is met). It would add misses in count but probably not lower the fulfillment rate, because large companies tend to guide conservatively.
3. **What changed (longtimenos, 2026-10-29):**
   - the cap-weighted allocation across industries was kept, against 25 per industry or proportional to company counts;
   - the draw within each industry became uniform;
   - the threshold was lowered to USD 100M, against no threshold. Below about USD 100M many companies give no quantitative guidance, and extraction costs the same per company.
4. **What the decision used:** only the composition of the lists and the frame's size bands. No outcome data was used.
5. **Two CIKs corrected (2026-10-29, after adoption; ADR-0020 amendment).**
   - **What was wrong:** `comp.company.cik` is today's CIK. For 2 of the 300 it belongs to the filer that later took the company's name:
     TCB (TCF Financial, PERMNO 10375) had 0000019612 = Chemical Financial, and DCOM (Dime Community, PERMNO 83815) had 0000846617 = Bridge
     Bancorp. Ingesting those CIKs would have fetched another company's 2016-2019 filings.
   - **How it was found:** longtimenos' review of the CRSP link table; then all 300 CIKs were checked against their SEC names in 2015-2016
     (`same_company` of the CIK-fix branch, SEC submissions). 32 names did not match: these 2, and 30 renames (the `name` column is today's
     Compustat name, e.g. CREE -> WOLFSPEED).
   - **Not adopted:** a CIK source fix for the whole frame (CUSIP links valid on 2015-12-31 + name check) and a redraw, list `7b7f73cd...7f52`
     on the PR #77 branch, pushed after #77 merged. The draw sorts by CIK, so it would have replaced 256 of the 300, while the ingest of
     the adopted list had started. longtimenos kept the adopted list (option A): it is a valid random sample under the rule as run, and its
     inclusion probabilities are exact for that draw.
   - **Known limit of the rule as run:** eligibility used today's Compustat CIK, so a few frame companies may have been judged eligible or
     not through another filer's CIK (the redraw found about 17 wrong CIKs among about 2,900). This changes the frame at its edge, not the
     randomness of the draw.

## Files
| File | Content |
|---|---|
| `added.csv` | 300 rows: `cik` (10 digits), `ticker_2015` (the CRSP ticker on 2015-12-31, a label only), `name` (the Compustat name, which is the **current** name), `ff12`, `primary_exchange`, `permno` (largest share class), `inclusion_prob`. Sorted by industry, then by size |
| `cik_corrections.csv` | the 2 CIK corrections applied after the draw: PERMNO, drawn CIK, corrected CIK, both SEC names, who checked |
| `frame_summary.json` | frame and exclusion counts, eligible companies and places per industry, draws per exchange |

No CRSP values (prices, market caps) are in either file (ADR-0003). Both hold only identifiers and derived numbers. The market-cap
figures below are summary statistics printed to the terminal by the script.

## Counts (2026-10-29)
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
  - 49 of the current 50. The 50th is outside the frame by step 1 or has no link; it was not identified.
  - 61 without a CIK link.
  - 93 without a 2016 10-K/10-Q.
- **Eligible: 2,864.**
- **Places by industry (places / eligible, inclusion probability):**
  | Industry | Places / eligible | Inclusion probability |
  |---|---|---|
  | Money | 72/686 | 0.105 |
  | Hlth | 33/333 | 0.099 |
  | BusEq | 30/397 | 0.076 |
  | Other | 30/420 | 0.071 |
  | Shops | 29/277 | 0.105 |
  | Manuf | 29/233 | 0.124 |
  | NoDur | 22/129 | 0.171 |
  | Utils | 14/87 | 0.161 |
  | Enrgy | 13/109 | 0.119 |
  | Chems | 12/63 | 0.190 |
  | Telcm | 11/66 | 0.167 |
  | Durbl | 5/64 | 0.078 |
- **Drawn by exchange:** NYSE 153, Nasdaq 137, NYSE American 10.
- **Market-cap quartiles of the drawn 300 (USD bn):** 0.4 / 1.0 / 4.7. All eligible companies: 0.4 / 1.1 / 3.5. The first version's list: 5.2 / 13.8 / 34.9.
- **Overlap with the first version's list:** 41 companies. This is chance overlap; nothing was carried over.
- **sha256:**
  - `added.csv`: `2c1071a6eb9cf5c5fbbbf3bca81ef2489c5b9a5f6680f59556d215c4d0000021` (after the 2 CIK corrections; before: `4fc3d93b...baf6`)
  - `frame_summary.json`: `1cb9389051214650eb3d78fbd5ac5109eb98797e7e30670606238e282d4177c9`

## Reproduce
```bash
SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/ingest python scripts/d25_draw.py --wrds-user <wrds user>
```
- **WRDS:** needs an account with CRSP and Compustat. The password is read from `~/.pgpass`, and the login needs Duo approval.
- **Industry file:** the script downloads `Siccodes12.zip` unless `--siccodes <file>` is given.
- **SEC check:** about 3,000 companies at <= 5 requests per second, about 15 minutes. It is cached in the gitignored `ingest_outputs/d25_sec_2016_cache.json`.
- **Helper tests:** `python -m pytest tests/scripts/test_d25_draw.py`.
- **Successor-CIK check** (Caveats): `SEC_USER_AGENT="ClaimLedger AC215 <contact>" python3 scripts/d25_check_2015_filers.py`, about 330
  SEC requests at <= 4 per second, cached in the gitignored `ingest_outputs/d25_sec_submissions/`; it needs no WRDS.

## Caveats
- **Guidance yield is unknown.** Smaller companies issue quantitative guidance less often, so the added companies may produce fewer
  scorable claims per company than the 50, while extraction costs about the same per company (ADR-0017 A3: up to USD 25 each).
  Their XBRL is also more likely to give `indeterminate` verdicts.
- **Industry places follow market cap, but companies within an industry do not.** Results pooled across industries should be
  weighted by `inclusion_prob` to stand for the frame.
- **Ineligible companies are removed before the allocation and the draw**, so the industry places follow eligible market cap.
- **Not counted:** how many of the 300 were later delisted.
- **Two companies are listed under their 2016 successor CIK** (found 2026-10-30 by `scripts/d25_check_2015_filers.py`, which flags list
  CIKs that filed no 10-K or 10-Q in 2015; it flags only these two). Ingest reads one CIK per company, so their 2016 filings from before
  the reorganization are not in `raw/edgar/`:

  | `ticker_2015` | List CIK | What happened | Filer in 2015 (not ingested) | Missing 10-K, 10-Q, 8-K 2.02 |
  |---|---|---|---|---|
  | HTZ | `0001657853` (the new Hertz Global) | spin-off on 2016-07-01: the car-rental business became the new Hertz Global; the old Hertz Global kept equipment rental and was renamed Herc Holdings | `0001364479` | 4: 10-K 2016-02-29, 8-K 2016-03-01, 10-Q 2016-05-09, 8-K 2016-05-10 |
  | ASH | `0001674862` (Ashland Global Holdings) | new holding company on 2016-09-20; Ashland Inc. became its subsidiary (now Ashland LLC) | `0001305014` | 6: 8-K 2016-01-25, 10-Q 2016-01-27, 8-K 2016-04-26, 10-Q 2016-04-27, 8-K 2016-07-26, 10-Q 2016-08-08 |

  - Release-scan 8-Ks (ADR-0018) of those months under the 2015 filer are not counted here.
  - CRSP is not affected: ASH's PERMNO 24272 is continuous, and HTZ's rows in `crsp_links_d25.csv` follow the drawn PERMNO 91575 to
    2016-06-30 and the new Hertz's 16086 after it (PR #85).
  - HTZ's guidance from before the spin-off was for the combined company, so against the new Hertz's car-rental results it would most
    likely be `indeterminate` even if ingested.
  - **Decision (juyuanjuyuan, D25 owner, 2026-10-30): accepted as a known limit; the list is unchanged.** Not adopted:
    - (B) a predecessor CIK per company: one company would read two filer CIKs in ingest, `process` and `resolve`, for about 10 filings;
    - (C) the 2015 CIK, as the ADR-0020 amendment did for TCB and DCOM: after the reorganization `0001364479` is Herc (equipment rental)
      and `0001305014` files no 10-K or 10-Q, so most of the window would be lost.
  - `raw/` only grows, so (B) can still be added later under its own ADR if a use needs these filings.
- **Held-out treatment of the added companies:**
  - the owner's answer of 2026-10-28 is in STATUS open decision 12: the same issue-date split and purge, the same held-out use, and the ADR-0015 baseline scored the same way;
  - longtimenos asks that results of the added companies are also reported apart from the 50, and that the existing ADR-0015 numbers stay labelled as the 50-company run;
  - ADR-0020 accepts both and reports results in three columns: the 50; the 300 weighted by `inclusion_prob`; the 350 unweighted for reference.
- **Related work:** ewu18's draft PR #75 probes revenue volatility and earnings-release yield by size, using 2015 information only. The team adopted the list without waiting for it (ADR-0020). If the team ever changes the rule, rerun the script under a new ADR; never edit the list by hand.
