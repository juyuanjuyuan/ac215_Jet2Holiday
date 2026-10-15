# First-tier macro data: acquisition scope and timing rules

- Team approval: on 2026-10-15, the owner approved adding first-tier macro data to the `claimledger` bucket for future use alongside other predictor columns. Records: [ADR-0009](decisions/ADR-0009-first-tier-macro-acquisition.md), [work log](worklog/juyuanjuyuan/1015.md), [PR #37](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/37).
- The original first-tier registry contains **27 indicators**. The owner subsequently selected the original-provider table and approved acquiring **22 of them** in this run. UMCSENT, WTI, Baa spread, VIX and NFCI are excluded. Second-tier SPF, SEP, CFNAI and other additions are also outside scope. `T10Y2Y` is not fetched separately.
- This is the shared record. The original local draft is `ingest_outputs/macro_plan/macro_data_plan_draft.md`; that directory remains ignored by git.

## Timing rules

**Align by release date, not by the month the data describe.** March CPI is released in mid-April and can become a feature only after its release.

Keep `observation_period` (the month, quarter or day described), `release_date` / `available_at` (actual publication or availability), `revision_date` / vintage (when that version became public), and `retrieved_at` (this download's timestamp) separate. Retrieval time is not a historical publication time; the first day of an observation month is not its release date.

Daily data also require availability evidence; do not automatically use the previous trading day's closing value. For example, [Federal Reserve H.10](https://www.federalreserve.gov/releases/h10/) publishes the previous week's daily exchange rates weekly. DFF is an effective rate, not a closing price. If only a release date is known, the future feature builder must handle same-day availability conservatively. This detail has not yet been encoded as a feature policy.

## Pending decision: revised values as model inputs (D23)

**TBD; no training or claim joins in this task.** The prediction target is whether a claim can be achieved by its target period, rather than the immediate market reaction to an initial macro announcement. The team considers the revised macroeconomic state more useful for that task. Acquisition should therefore retain initial releases and subsequent versions where available.

Decide later whether to use the latest revision already published at prediction time, a first-release comparison, particular lags or transformations, or a separately declared dynamic prediction time. Current t0 rules still apply: revisions published after t0 cannot be backfilled as t0 features. The macro predictor vintage policy is separate from first-reported XBRL outcome labels. Feature selection uses development data only.

## First-tier registry

The FRED IDs below identify the indicators; acquisition uses original official agencies, without FRED/ALFRED calls. This run acquired 22 indicators; the other 5 remain in the original registry. Native provider units can differ: for example, BEA source tables retain millions rather than being relabelled as FRED billions. Mappings and native units are in `src/ingest/config/macro.yaml`.

| Group | Series ID | Description | Frequency |
|---|---|---|---|
| Demand/growth | GDPC1 | Real GDP | Quarterly |
| Demand/growth | PAYEMS | Nonfarm payroll employment | Monthly |
| Demand/growth | UNRATE | Unemployment rate | Monthly |
| Demand/growth | ICSA | Initial unemployment claims | Weekly |
| Demand/growth | INDPRO | Industrial production | Monthly |
| Demand/growth | RSAFS | Retail sales | Monthly |
| Demand/growth | PCEC96 | Real personal consumption expenditures | Monthly |
| Demand/growth | UMCSENT | University of Michigan consumer sentiment | Monthly |
| Costs/inflation | CPIAUCSL | CPI, seasonally adjusted | Monthly |
| Costs/inflation | CPILFESL | Core CPI, seasonally adjusted | Monthly |
| Costs/inflation | PCEPILFE | Core PCE price index | Monthly |
| Costs/inflation | PPIACO | PPI, all commodities | Monthly |
| Costs/inflation | CES0500000003 | Average hourly earnings, total private | Monthly |
| Costs/inflation | DCOILWTICO | WTI crude oil price | Daily |
| Rates/financial conditions | DFF | Effective federal funds rate | Daily |
| Rates/financial conditions | DGS2 | 2-year Treasury yield | Daily |
| Rates/financial conditions | DGS10 | 10-year Treasury yield | Daily |
| Rates/financial conditions | T5YIE | 5-year breakeven inflation | Daily |
| Rates/financial conditions | BAA10Y | Baa credit spread | Daily |
| Rates/financial conditions | VIXCLS | VIX | Daily |
| Rates/financial conditions | NFCI | Chicago Fed National Financial Conditions Index | Weekly |
| Exchange rates | DTWEXBGS | Broad US dollar index | Daily |
| Exchange rates | DEXCHUS | Chinese yuan per US dollar | Daily |
| Exchange rates | DEXUSEU | US dollars per euro | Daily |
| Exchange rates | DEXJPUS | Japanese yen per US dollar | Daily |
| Capital expenditure | NEWORDER | Nondefense capital goods new orders excluding aircraft | Monthly |
| Capital expenditure | PNFI | Private nonresidential fixed investment | Quarterly |

The original draft proposes observations from 2011-01-01 and historical vintages covering 2015-01-01 through retrieval where available. Entire original packages may include earlier observations; do not claim the raw packages have been filtered. Missing vintages or publication times are explicit gaps, never filled with current values.

## Source review and execution state (2026-10-15)

**Acquired and uploaded: `macro_20261015_r1`.** In response annotation 1, the owner explicitly approved storing the 22 indicators in the original-provider table. No FRED/ALFRED service or API key was used.

- `gs://claimledger/raw/macro/`: **52 objects, 30,323,837 bytes**, comprising 51 unchanged source responses and one manifest.
- Manifest: `gs://claimledger/raw/macro/_manifests/macro_20261015_r1/manifest.json`, SHA-256 `52ae67710c60c396a1d97144bd634f3134f7e515793c1d4fb6c21e2c5e654f11`.
- Code-generated 5-year breakeven inflation: `gs://claimledger/processed/macro_20261015_r1/macro/t5yie.csv`, **3,947 rows, 175,448 bytes**. Same-date nominal 5Y minus real 5Y, in percentage points; both original curves retained, no imputation.
- **53/53 read-back SHA-256 checks match**. The upload rerun returned `exists` for every artifact; the raw generation/hash/size digest is unchanged. Unique run reports: `runs/macro_macro_20261015_r1_e3203b02.json` and `runs/macro_macro_20261015_r1_c1662460.json`.
- Shared [verification evidence](evidence/macro/macro_20261015_r1.json). The bucket manifest records the original responses and per-object HTTP/request metadata. Raw digest: `b0ce59c66e1d02865660e397f3091ffebf738b01504b09045605f3d5ae9b7848`.

[FRED API terms](https://fred.stlouisfed.org/legal/#prohibitions-fred-api), Prohibitions (k)/(l), restrict ML-related access and caching/archiving; ALFRED is covered too. The draft's assumption that publicly accessible, free data could automatically be stored and used for training was insufficient. [BAA10Y notes](https://fred.stlouisfed.org/series/BAA10Y) also contain Moody's restrictions. The owner subsequently approved the selected 22 original-provider indicators, which were acquired and uploaded; the other 5 were excluded.

Sources in this run: BEA, BLS, Census, DOL, Federal Reserve Board and Treasury. No substitute indicators were used for the 5 excluded series. Full historical vintages remain incomplete; this snapshot is not a historical point-in-time feature table.

## Original-provider mappings

The selected 22 indicators have been downloaded; the other 5 entries are source references only. Original packages retain incidental series that are not selected model features. Complete historical vintages and training inputs have not been constructed.

| First-tier indicators | Original provider and entry point | Vintage/use gaps |
|---|---|---|
| GDPC1, PNFI | BEA [Section 1 XLSX](https://apps.bea.gov/national/Release/XLS/Survey/Section1All_xls.xlsx); NIPA T10106/A191RX, T10105/A008RC | Latest revised histories; [historical releases](https://apps.bea.gov/histdata/histChildLevels.html?HMI=2) require vintage-by-vintage checks |
| PCEC96, PCEPILFE | BEA [Section 2 XLSX](https://apps.bea.gov/national/Release/XLS/Survey/Section2All_xls.xlsx); T20806/DPCERX, T20804/DPCCRG | Same limitation; table row numbers change, so identify by account code/title |
| PAYEMS, UNRATE, CES0500000003, CPIAUCSL, CPILFESL, PPIACO | [BLS v1 API](https://api.bls.gov/publicAPI/v1/timeseries/data/); IDs respectively CES0000000001, LNS14000000, CES0500000003, CUSR0000SA0, CUSR0000SA0L1E, WPU00000000 | No key; separate 2011-2020 and 2021-2026 requests. API returns latest histories; historical vintages still need [CPI](https://www.bls.gov/bls/news-release/cpi.htm), [employment](https://www.bls.gov/bls/news-release/empsit.htm) and [PPI](https://www.bls.gov/bls/news-release/ppi.htm) release archives |
| INDPRO | Fed [G.17 data](https://www.federalreserve.gov/releases/g17/Current/ipdisk/alltables.htm), [release index](https://www.federalreserve.gov/releases/g17/default.htm) | Current industrial-production SA history package and release index saved; individual vintages not reconstructed |
| RSAFS | Census [retail histories](https://www.census.gov/retail/sales.html), [release archive](https://www.census.gov/retail/marts/historic_releases.html) | Latest XLSX and historical releases are separate; the Census API currently requires a key, while static files do not |
| NEWORDER | Census [New Orders XLSX](https://www.census.gov/manufacturing/m3/prel/historical_data/histshts/naics/naicsnop.xlsx), NXA SA; [historical releases](https://www.census.gov/manufacturing/m3/historical_data/index.html) | Full latest history package; older releases are mostly PDF, not a complete vintage table |
| DFF, DGS2, DGS10 | Fed [H.15 XML ZIP](https://www.federalreserve.gov/releases/h15/data/FRB_h15_xml.zip); [NY Fed API](https://markets.newyorkfed.org/static/docs/markets-api.html) is another EFFR source | Retain release lags/corrections; complete vintage depth is unverified |
| T5YIE | Treasury [nominal yield XML](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=2011) and [real yield XML](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_real_yield_curve&field_tdr_date_value=2011), 5Y fields | Same-date BC_5YEAR minus TC_5YEAR computed and saved separately as derived data; no imputation |
| DTWEXBGS, DEXCHUS, DEXUSEU, DEXJPUS | Fed [H.10 XML ZIP](https://www.federalreserve.gov/releases/h10/data/FRB_h10_xml.zip) | Prior week's daily values released weekly; complete historical vintages unverified |
| ICSA | DOL [national claims](https://oui.doleta.gov/unemploy/claims.asp), [release archive](https://oui.doleta.gov/unemploy/claims_arch.asp) | National SA series selected; administrative source reports are not interchangeable with ICSA |
| NFCI | Chicago Fed [current data](https://www.chicagofed.org/research/data/nfci/current-data) | Entire history re-estimated; vintage coverage and [terms](https://www.chicagofed.org/utilities/legal-notices) need clarification |
| DCOILWTICO | EIA [definitions and sources](https://www.eia.gov/dnav/pet/TblDefs/pet_pri_spt_tbldef2.asp) | Includes Refinitiv/LSEG data; do not assume EIA's general reuse permission covers this series |
| VIXCLS | Cboe [historical data](https://www.cboe.com/tradable_products/vix/vix_historical_data) | Shared-storage and training permissions unverified |
| UMCSENT | Michigan [tables](https://www.sca.isr.umich.edu/tables.html) | Copyright notice; preliminary/final histories and permitted uses unverified |
| BAA10Y | [Series notes](https://fred.stlouisfed.org/series/BAA10Y): Moody's Baa minus Treasury 10Y | Moody's permission required; no open original-provider endpoint found; no substitute spread used |

## Acquisition acceptance checks

1. Store unchanged source response bytes by provider, dataset and retrieval snapshot, with create-only uploads. Implemented layout: `raw/macro/<provider>/<dataset>/<snapshot>/...`; manifest at `_manifests/<snapshot>/manifest.json`.
2. Record source URL, license/attribution, SHA-256, retrieval time and fetcher metadata. Record observation/vintage ranges in the manifest/report. Keep keys out of URLs, reports, metadata and git.
3. Distinguish created / exists / failures / gaps. Record each indicator's coverage, vintage depth and availability evidence. Do not label a latest snapshot as complete point-in-time data.
4. Verify offline tests, identical cached replay, create-only reruns, at least one GDP revision difference, GCS content/metadata hashes and a consistent raw digest. Put actual results in the work log, STATUS and data_versions.yaml.
5. This 22-indicator acquisition and publication passed verification. Do not claim all original 27 indicators are acquired or that macro features are ready for training.

## Observed coverage and known gaps

| Indicator | First observation period | Last observation period | Numeric rows in window |
|---|---|---|---|
| CES0500000003 | 2011-01-01 | 2026-09-01 | 189 |
| CPIAUCSL | 2011-01-01 | 2026-09-01 | 188 |
| CPILFESL | 2011-01-01 | 2026-09-01 | 188 |
| DEXCHUS | 2011-01-03 | 2026-10-09 | 3946 |
| DEXJPUS | 2011-01-03 | 2026-10-09 | 3946 |
| DEXUSEU | 2011-01-03 | 2026-10-09 | 3946 |
| DFF | 2011-01-01 | 2026-10-13 | 5765 |
| DGS10 | 2011-01-03 | 2026-10-13 | 3946 |
| DGS2 | 2011-01-03 | 2026-10-13 | 3946 |
| DTWEXBGS | 2011-01-03 | 2026-10-09 | 3931 |
| GDPC1 | 2011-01-01 | 2026-04-01 | 62 |
| ICSA | 2011-01-01 | 2026-09-19 | 821 |
| INDPRO | 2011-01-01 | 2026-08-01 | 188 |
| NEWORDER | 2011-01-01 | 2026-08-01 | 188 |
| PAYEMS | 2011-01-01 | 2026-09-01 | 189 |
| PCEC96 | 2011-01-01 | 2026-08-01 | 188 |
| PCEPILFE | 2011-01-01 | 2026-08-01 | 188 |
| PNFI | 2011-01-01 | 2026-04-01 | 62 |
| PPIACO | 2011-01-01 | 2026-09-01 | 189 |
| RSAFS | 2011-01-01 | 2026-08-01 | 188 |
| T5YIE | 2011-01-03 | 2026-10-14 | 3947 |
| UNRATE | 2011-01-01 | 2026-09-01 | 188 |

Dates in this table are **observation periods**, not release dates. All series cover 2011 through 2026, but observations need not exist for every day or month:

- CPI, core CPI and unemployment source responses lack **2025-10**; no values were imputed. Daily missing values/non-trading days are not filled either.
- The DOL national-claims query currently returns data only through **2026-09-19**; retail monthly histories end **2026-08**. Saved retail release HTML also contains the September 2026 advance release, whose figures were not automatically merged into the history table.
- Three BLS release-archive index pages returned **403**, while the statistical API succeeded. These supplemental release-evidence gaps are in the manifest; access restrictions were not bypassed. They are distinct from missing statistical histories.
- The BEA GDP vintage workbook retains **1,076 publication-estimate rows** (current-dollar levels and real growth). For example, 2026Q2 real GDP growth was 1.5% in the second estimate and 2.2% in the third. This is not complete GDPC1 real-level vintage history.
- The H.10 XML Broad index `UNIT` label still refers to a 1997 base; current JRXWTFB_N.B is the new series starting in 2006. The source label is retained verbatim, with the conflict noted in configuration; source bytes were not silently corrected.
- Complete historical release/vintage reconstruction remains unfinished. `historical_vintages_complete=false`; D23 remains **TBD**. No claim joins, model training or held-out evaluation were performed.
