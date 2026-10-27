# D14 release scan: dry run over the 50 companies (2026-10-25)

SEC-only, read-only (no bucket access, nothing written): every 8-K filed 2016-01-01 to 2026-10-25 without Item 2.02 and with Item
7.01, 8.01 or 9.01 was fetched and classified with `src/ingest/releases.py` (`release-title-v1`, final version of this branch).
3,088 candidates, 0 fetch errors, 3,171 SEC requests at 5/s. The texts were cached locally, so the rule changes after the first pass
were measured on the same 3,088 documents. **61 would be stored**: 51 guidance, 10 earnings.

Uploaded 2026-10-27 01:51 UTC with `ingest_edgar.py --release-scan-only --start 2016-01-01` (create-only, no snapshots, no other
filings): 61 created, exactly this list; log `backfill_upload.log` in this directory, report
`runs/run_report_2026-10-27T015125Z_b2e78b.json`.

| Ticker | Accession | Filed | Items | Document | Class | Title words matched |
|---|---|---|---|---|---|---|
| AAL | 0001193125-16-427292 | 2016-01-12 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0001193125-16-442981 | 2016-01-29 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0001193125-16-536234 | 2016-04-11 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0001193125-16-551441 | 2016-04-22 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0001193125-16-646870 | 2016-07-13 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0001193125-16-654462 | 2016-07-22 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0001193125-16-734830 | 2016-10-11 | 7.01,9.01 | EX-99.2 | guidance | Investor Relations Update |
| AAL | 0001193125-16-742372 | 2016-10-20 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0001193125-17-007435 | 2017-01-11 | 7.01,9.01 | EX-99.2 | guidance | Investor Relations Update |
| AAL | 0001193125-17-119309 | 2017-04-11 | 7.01,9.01 | EX-99.2 | guidance | Investor Relations Update |
| AAL | 0001193125-17-226515 | 2017-07-12 | 7.01,9.01 | EX-99.2 | guidance | Investor Relations Update |
| AAL | 0001628280-17-009779 | 2017-10-10 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-18-000002 | 2018-01-10 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-18-000012 | 2018-04-10 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-18-000021 | 2018-07-11 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-18-000032 | 2018-10-09 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-19-000003 | 2019-01-10 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-19-000014 | 2019-04-09 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-19-000043 | 2019-07-10 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-19-000060 | 2019-10-09 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-20-000005 | 2020-01-10 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-23-000004 | 2023-01-12 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAL | 0000006201-23-000033 | 2023-04-12 | 7.01,9.01 | EX-99.1 | guidance | Investor Relations Update |
| AAPL | 0001193125-20-039203 | 2020-02-18 | 7.01,9.01 | EX-99.1 | guidance | Investor update |
| AMAT | 0001193125-22-261327 | 2022-10-12 | 7.01,9.01 | EX-99.1 | guidance | Revises Fourth Quarter of Fiscal 2022 Business Outlook |
| AMAT | 0000006951-24-000017 | 2024-05-16 | 2.01,9.01 | EX-99.1 | earnings | ANNOUNCES SECOND QUARTER 2024 RESULTS |
| BIIB | 0000875045-19-000038 | 2019-10-22 | 9.01 | EX-99.1 | earnings | REPORTS Q3 2019 REVENUES |
| CELG | 0001104659-16-088460 | 2016-01-07 | 8.01,9.01 | EX-99.1 | guidance | updated financial outlook |
| CELG | 0001571049-17-000203 | 2017-01-05 | 8.01,9.01 | EX-99.1 | guidance | updated financial outlook |
| CMCSA | 0001104659-18-047181 | 2018-07-26 | 9.01 | EX-99.1 | earnings | REPORTS 2nd QUARTER 2018 RESULTS |
| CTSH | 0001058290-16-000039 | 2016-01-12 | 7.01 | EX-99.1 | guidance | PROVIDES UPDATE ON IMPACT OF CHENNAI FLOODING Reaffirms revenue and non-GAAP EPS guidance |
| EBAY | 0001065088-20-000009 | 2020-02-13 | 1.01,7.01,9.01 | EX-99.2 | guidance | GUIDANCE UPDATE |
| EBAY | 0001065088-20-000024 | 2020-06-04 | 7.01,9.01 | EX-99.1 | guidance | Raises Revenue and GAAP and Non-GAAP EPS Guidance |
| ILMN | 0000950157-24-000591 | 2024-04-09 | 5.02,7.01,9.01 | EX-99.1 | guidance | reaffirms Q1 2024 and full-year 2024 financial guidance |
| ILMN | 0001110803-25-000025 | 2025-03-10 | 7.01,9.01 | EX-99.1 | earnings | Announces Fiscal Year 2025 Non-GAAP Diluted EPS |
| INTC | 0000050863-16-000147 | 2016-09-16 | 7.01,9.01 | EX-99.1 | guidance | Raises Third-Quarter Revenue Expectations |
| INTC | 0001193125-20-224772 | 2020-08-19 | 8.01,9.01 | EX-99.1 | guidance | raised our full-year outlook |
| INTC | 0001193125-21-091374 | 2021-03-23 | 7.01,9.01 | EX-99.2 | guidance | Provides Financial Update and Full-year Business Outlook |
| INTU | 0000896878-18-000058 | 2018-04-25 | 7.01,9.01 | EX-99.01 | guidance | Raises Full-year Consumer Group Guidance |
| INTU | 0000896878-19-000062 | 2019-04-25 | 7.01,9.01 | EX-99.01 | guidance | Updates Consumer Group Revenue Guidance |
| KHC | 0001637459-20-000141 | 2020-09-15 | 7.01,9.01 | EX-99.1 | guidance | UPDATES 2020 OUTLOOK |
| MDLZ | 0001193125-17-049530 | 2017-02-21 | 7.01,9.01 | EX-99.1 | guidance | Reaffirms Outlook |
| MDLZ | 0001193125-18-049681 | 2018-02-20 | 7.01,9.01 | EX-99.1 | guidance | Reaffirms Outlook |
| MDLZ | 0001193125-18-268664 | 2018-09-07 | 2.05,7.01,9.01 | EX-99.1 | guidance | Provides 2019 Guidance |
| MDLZ | 0001193125-19-043603 | 2019-02-19 | 7.01,9.01 | EX-99.1 | guidance | Reaffirms Outlook |
| MDLZ | 0001193125-20-040010 | 2020-02-18 | 7.01,9.01 | EX-99.1 | guidance | Reaffirms Outlook |
| MSFT | 0001193125-24-204403 | 2024-08-21 | 7.01,9.01 | EX-99.1 | guidance | Updates for FY25 Segment changes Metric changes FY25 Q1 Outlook |
| ORLY | 0000898173-19-000146 | 2019-10-23 | 8.01,9.01 | EX-99.1 | earnings | REPORTS THIRD QUARTER 2019 RESULTS |
| PCLN | 0001075531-20-000014 | 2020-03-09 | 7.01,9.01 | EX-99.1 | guidance | provided first quarter 2020 guidance |
| PYPL | 0001193125-23-172688 | 2023-06-22 | 1.01,2.03,8.01,9.01 | EX-99.1 | guidance | updated outlook |
| QCOM | 0001104659-18-010546 | 2018-02-20 | 1.01,7.01,9.01 | EX-99.1 | earnings | Fiscal 2019 Non-GAAP EPS of $6 |
| SIRI | 0000908937-21-000003 | 2021-01-07 | 9.01 | EX-99.1 | guidance | Issues 2021 Guidance |
| SIRI | 0000908937-21-000019 | 2021-04-28 | 9.01 | EX-99.1 | earnings | Reports First Quarter 2021 Results |
| SIRI | 0000908937-21-000027 | 2021-07-27 | 9.01 | EX-99.1 | earnings | Reports Second Quarter 2021 Results |
| SIRI | 0000908937-21-000033 | 2021-10-28 | 9.01 | EX-99.1 | earnings | Reports Third Quarter 2021 Results |
| SIRI | 0000930413-23-001159 | 2023-04-04 | 5.02,7.01,9.01 | EX-99.1 | guidance | Reaffirms Full Year 2023 Financial Guidance |
| SIRI | 0001104659-24-098372 | 2024-09-10 | 7.01,8.01,9.01 | EX-99.1 | guidance | Updates Free Cash Flow Guidance |
| SIRI | 0001104659-24-127023 | 2024-12-10 | 5.02,7.01,9.01 | EX-99.1 | guidance | Provides 2025 Revenue, Adjusted EBITDA and Free Cash Flow Guidance |
| TMUS | 0001283699-23-000003 | 2023-01-04 | 7.01,9.01 | EX-99.1 | earnings | Full-Year Results |
| TMUS | 0001193125-25-195398 | 2025-09-04 | 7.01,9.01 | EX-99.1 | guidance | Provides Business Update T-Mobile today provided updated guidance |
| TMUS | 0001193125-26-045679 | 2026-02-11 | 7.01,9.01 | EX-99.1 | guidance | Raises the Bar, Increasing its Multi-Year Growth Outlook |
