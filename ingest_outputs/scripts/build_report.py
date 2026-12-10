"""Assemble ingest_outputs/ingest_report.md from the run reports, manifests and derived tables (all under ingest_outputs/)."""
import csv, glob, json, re
from collections import Counter, defaultdict

def rd(p): return list(csv.DictReader(open(p)))
def jl(p): return json.load(open(p))
def tbl(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in r) + " |" for r in rows]
    return "\n".join(out)

# ------------------------------------------------------------------ load
P, F = "ingest_outputs/pilot/", "ingest_outputs/full/"
old = jl("src/ingest/run_report_2026-09-25T140818Z_b5fcf6.json")
pr = {"dry": jl(P + "run_report_2026-09-28T232635Z_895900.json"), "run1": jl(P + "run_report_2026-09-28T233105Z_86f4eb.json"), "run2": jl(P + "run_report_2026-09-28T233401Z_8ed375.json")}
fr = {"dry": jl(F + "run_report_2026-09-28T233953Z_4acb5f.json"), "run1": jl(F + "run_report_2026-09-29T004801Z_21902d.json"), "run2": jl(F + "run_report_2026-09-29T005712Z_aead9a.json")}
pm, fm = rd(P + "manifest.csv"), rd(F + "manifest.csv")
pex, fex = rd(P + "ex99_types.csv"), rd(F + "ex99_types.csv")
an = rd(F + "ex99_analysis.csv")
cs = {r["ticker"]: r for r in rd(F + "company_stats.csv")}
uni = {r["ticker_2015"]: r for r in rd("data/universe/universe.csv") if r["included"] == "true"}
ing = rd("data/universe/universe_ingest.csv")
cand = rd(F + "candidate_revisions_final.csv")
gsh = {r["ticker"]: r for r in rd(F + "guidance_share_by_company.csv")}
tz = rd(F + "acceptance_tz_check.csv")
FORMS = ("10-K", "10-Q", "8-K-2.02")
pilot_t = ["AAPL", "MSFT", "NVDA", "META", "GOOGL"]
stored_p = Counter((r["ticker"], r["source_type"]) for r in pm)
stored_f = Counter((r["ticker"], r["source_type"]) for r in fm)
assert all(stored_p[(t, k)] == pr["run1"]["expected"][t][k] for t in pilot_t for k in FORMS)
assert all(stored_f[(r["ticker"], k)] == fr["run1"]["expected"][r["ticker"]][k] for r in ing for k in FORMS)

# ------------------------------------------------------------------ sections
S = []
add = S.append
add("# Claim Ledger — EDGAR raw-layer ingest report\n")
add("Run window: 2026-09-28 (pilot) and 2026-09-29 UTC (full). Bucket `claimledger`, project `ac215-508218`, SEC User-Agent as specified. "
    "Fetcher `edgar-v0.3` (see §1: the script on disk was v0.2 and I added `--universe-csv`). Everything below was produced from files in `ingest_outputs/`; "
    "the scripts that produced the derived tables are in `ingest_outputs/scripts/`.\n")

add("## 0. Bottom line\n")
add(f"""- **Pilot (`pilot/`): all four Phase 1 checks passed.** 449 objects created (434 filings, 5 companyfacts, 10 submissions pages), 0 failures; the identical rerun created 0.
- **Full ingest (`raw/`): all Phase 2 checks passed.** 4,192 objects created (4,059 filings = 498 10-K + 1,470 10-Q + 2,091 8-K-2.02; 50 companyfacts; 83 submissions pages), 7.81 GB, **0 failures**, run time 46 min. The dry run predicted exactly 4,192. Rerun: `created` 0. All 50 CIKs present, 0 objects with missing required metadata, 150 of 150 (ticker, form) counts equal the run report's expected counts.
- **Nothing in the bucket was deleted, moved or overwritten.** `pilot/` is left in place for you. The bucket now holds `pilot/` (449 objects), `raw/` (4,192) and `runs/` (4 reports).
- **Things you should know before building on this (details in §8):**
  1. **The brief's "v0.3 with `--universe-csv`" did not exist in the repo** (it was v0.2). I implemented it (uncommitted working-tree change, §1).
  2. **`published_at` (the claim t0) is not uniformly UTC.** For 9 of the 50 companies (ALXN, ATVI, CELG, CERN, DISH, ESRX, FOXA, SIRI, WBA) the SEC API value is Eastern clock time carrying a `Z` suffix; for the other 41 it is true UTC. The raw layer stores what the API returned, so this has to be normalised downstream.
  3. **YHOO's CIK is now Altaba, a closed-end fund.** 18 of its 24 stored 8-K-2.02 filings are fund "Statement of Assets and Liabilities" exhibits from 2017-11 to 2026-05, not earnings releases.
  4. **Only 91.8% of 8-K-2.02 filings contain an exact `EX-99.1`;** most of the rest are the same press release typed `EX-99`, `EX-99.01`, or (ILMN) `EX-1`. 27 have no exhibit at all.
  5. **DISH furnishes earnings under Item 7.01/8.01, not 2.02,** so the 2.02 rule captures 1 DISH 8-K in ten years.
- **Phase 3 headline numbers (§7):** 1,531 of 2,064 earnings-release exhibits (74.2%) are flagged as containing an outlook/guidance section by my heuristic; two 10-filing hand-checks (my own reading) found 0 false positives in 20 and 3 false negatives (2 on the first version, since fixed; 1 remaining on the final version), so treat 74% as a lower bound. 152 8-K-2.02 filings are off-cadence (108 excluding Tesla's routine quarterly deliveries reports).
""")

add("## 1. Code change\n")
add("""The brief describes `ingest_edgar.py` as edgar-v0.3 with `--universe-csv`. The repo has only v0.2 with `--tickers` / `--tickers-file` (checked: no other branch on `origin`, no commit touching `universe-csv`; `data/universe/README.md` open issue 7 says the same). Phase 2 cannot run without it: YHOO, PCLN, FB, CELG, ESRX, ALXN, ATVI, DISH, EA, CERN and WBA are no longer in SEC's ticker map, and FOXA now maps to a different company (Fox Corp). So I changed the script; the change is uncommitted in the working tree (`git diff` saved as `ingest_outputs/ingest_edgar_v0.3.diff`).

What changed (28 added / 5 removed lines, one file):
- `FETCHER_VERSION` `edgar-v0.2` → `edgar-v0.3` (every object written in this task carries `fetcher=edgar-v0.3`).
- New `load_universe(path)`: reads a `cik,ticker` csv, zero-pads the CIK to 10 digits, exits on a missing header or on duplicate CIKs or tickers.
- New `--universe-csv` option, mutually exclusive with `--tickers` / `--tickers-file`. With it the ticker-map download is skipped and each company is looked up by CIK; the ticker in the csv is only the metadata label.
- The `--tickers` / `--tickers-file` path behaves as before.

The three guarantees are untouched: `RawStore.put` (create-only via `if_generation_match=0`), the `store.exists(...)` skip-before-fetch checks, and the per-object metadata dict were not edited. Object paths and metadata field names are unchanged (verified: all 4,192 + 449 objects have the same paths/fields the docstring specifies). Tested offline before any network use (real CSV parses to 50 pairs; missing header, duplicate CIK and duplicate ticker are rejected; argument-group exclusivity), then exercised for real in the Phase 2 dry run and run.

Consequence to be aware of: the pilot's earlier dry run (2018) was v0.2; the pilot in this task ran v0.3 with `--tickers`, so the new `--universe-csv` path was first exercised by the Phase 2 dry run.
""")

add("## 2. Commands run\n")
add("""Shorthand as in the brief: `INGEST` = `uv run --project src/ingest python src/ingest/ingest_edgar.py`, `MANIFEST` = `uv run --project src/ingest python src/ingest/rebuild_manifest.py`, `UA` = the SEC User-Agent with the operator's contact e-mail (`$SEC_USER_AGENT`). All run from the repo root.

```
# Phase 0
gcloud config get-value project ; gcloud auth application-default print-access-token ; gcloud storage ls gs://claimledger/
pgrep -f ingest_edgar.py ; uv sync --project src/ingest ; (csv validation with python3)
echo 'ingest_outputs/' >> .gitignore   # run_report_*.json was already ignored ; mkdir -p ingest_outputs/{pilot,full}

# Phase 1 (pilot)
INGEST --bucket claimledger --prefix pilot/ --tickers AAPL MSFT NVDA META GOOGL --start 2016-01-01 --user-agent "$UA" --dry-run   > pilot/dryrun.log
nohup caffeinate -i INGEST ... (same, no --dry-run)  > pilot/run1.log      # 23:27-23:31 UTC 2026-09-28
MANIFEST --bucket claimledger --prefix pilot/ --out ingest_outputs/pilot/manifest.csv
gcloud storage objects describe gs://claimledger/pilot/... (x3) ; curl EDGAR -index.htm pages (x2) ; scan_ex99.py (all 8-K .txt, streamed)
INGEST ... (identical to run1)                                             > pilot/run2.log
gcloud storage ls -l gs://claimledger/runs/ ; gcloud storage cat runs/<report> (x2)

# Phase 2 (full)
INGEST --bucket claimledger --prefix raw/ --universe-csv data/universe/universe_ingest.csv --start 2016-01-01 --user-agent "$UA" --dry-run > full/dryrun.log
PYTHONUNBUFFERED=1 nohup caffeinate -i INGEST ... (same, no --dry-run)     > full/run1.log      # 00:01-00:48 UTC 2026-09-29
MANIFEST --bucket claimledger --prefix raw/edgar --out ingest_outputs/full/manifest.csv
scan_ex99.py (2,091 8-K .txt, streamed) ; gcloud storage objects describe (x4) ; curl EDGAR index pages (x13) ; check_acceptance_tz.py (4 KB ranged reads)
PYTHONUNBUFFERED=1 nohup caffeinate -i INGEST ... (identical to run1)      > full/run2.log
gcloud storage ls -l gs://claimledger/runs/ ; gcloud storage cat runs/<report> (x4) ; gcloud storage ls -r raw/** pilot/** | count
```
Also: one read-only probe of live SEC submissions for DISH, YHOO, TSLA, REGN, CELG (`explain_8k_deviations.py`, ~15 requests at 5 rps, no ingest process running) and `curl` of 15 EDGAR filing-index pages in total (User-Agent as above, 1 s apart). Phase 3 scripts: `analyze_8k_exhibits.py`, `candidate_revisions.py`, `describe_candidates.py`, `classify_candidates.py`, `company_stats.py`, `phase3_stats.py`.

Operational notes (not failures): the first real full run was deliberately started at 00:01 UTC so that run1 and the idempotency rerun share one snapshot date (2026-09-29): the script fixes the snapshot date at launch, and a rerun after UTC midnight would have created a second set of 133 snapshot objects. A first launcher attempt refused to start because its `pgrep -f ingest_edgar.py` guard matched my own polling shell (no ingest process was running); I then started the identical command directly.
""")

add("## 3. Phase 0 — environment\n")
add(tbl(["Check", "Result", "Evidence"], [
    ["Python ≥ 3.9", "pass", "uv env: Python 3.13.15 (system python3 is 3.14.7)"],
    ["`gcloud config get-value project` = ac215-508218", "pass", "`ac215-508218`"],
    ["ADC token", "pass", "`gcloud auth application-default print-access-token` succeeded"],
    ["`gcloud storage ls gs://claimledger/`", "pass after re-login", "First two attempts failed (CLI login expired: 'Reauthentication failed'; then the Gmail account was active and got `storage.objects.list` denied). I did not work around it; you ran `gcloud auth login <Harvard account>`; then `ls` returned exit 0 and an empty bucket."],
    ["Scripts exist", "pass", "`src/ingest/ingest_edgar.py`, `src/ingest/rebuild_manifest.py`"],
    ["`universe_ingest.csv`", "pass", "header `cik,ticker`; 50 data rows; 50 unique CIKs (10-digit), 50 unique tickers"],
    ["No ingest process running before each start", "pass", "`pgrep -f ingest_edgar.py` empty before every launch"],
]))
add("\n`.gitignore` was missing `ingest_outputs/` (added); `run_report_*.json` was already present. `git status` shows only `.gitignore` and `src/ingest/ingest_edgar.py` modified.\n")

# ---------------------------------------------------------------- Phase 1
add("## 4. Phase 1 — pilot (`pilot/`)\n")
add("### 4.1 Dry run vs the earlier 2018 dry run\n")
rows = []
for t in pilot_t:
    o, n = old["expected"][t], pr["dry"]["expected"][t]
    rows.append([t, f"{o['10-K']} → {n['10-K']}", f"{o['10-Q']} → {n['10-Q']}", f"{o['8-K-2.02']} → {n['8-K-2.02']}", f"{sum(o.values())} → {sum(n.values())}", f"{stored_p[(t,'10-K')]} / {stored_p[(t,'10-Q')]} / {stored_p[(t,'8-K-2.02')]}"])
add(tbl(["Ticker", "10-K expected (2018 dry → 2016 dry)", "10-Q", "8-K-2.02", "Filings", "Stored 10-K / 10-Q / 8-K (= 2016 expected)"], rows))
add(f"""
Deviation: every company/form is exactly **+2 10-K, +6 10-Q, +8 8-K-2.02 (= +16)** relative to the 2018 numbers, which is what two extra years (1 + 3 + 4 per year) predict; there is no unexplained per-ticker or per-form difference. Totals: {old['stats']['would_create']} → {pr['dry']['stats']['would_create']} would_create = 80 extra filings + 1 extra paged submissions-history file that overlaps 2016 (`sec_requests` 10 → 11). Composition of {pr['dry']['stats']['would_create']}: 434 filings + 5 companyfacts + 10 submissions pages. Dry-run failures: 0.
""")
add("### 4.2 Real run and rerun\n")
add(tbl(["Run", "Report (also in `runs/`)", "stats", "failures", "SEC requests"], [
    ["run1", "run_report_2026-09-28T233105Z_86f4eb.json", json.dumps(pr["run1"]["stats"]), len(pr["run1"]["failures"]), pr["run1"]["sec_requests"]],
    ["run2 (identical command)", "run_report_2026-09-28T233401Z_8ed375.json", json.dumps(pr["run2"]["stats"]), len(pr["run2"]["failures"]), pr["run2"]["sec_requests"]]]))
add("\nrun1 hit one transient SEC `503` (GOOGL 0001652044-22-000068.txt) and recovered by the script's own retry (1/6, 5 s). run2: `exists` 10 = the 10 same-day submissions snapshots (identical content), `skipped_existing` 439 = 434 filings + 5 companyfacts.\n")
add("### 4.3 Checks\n")
add(tbl(["Check", "Result", "Evidence"], [
    ["3a manifest", "**pass**", "`MANIFEST --prefix pilot/`: 449 objects, **0 with missing required metadata**. Per-(ticker, source_type) filing counts equal the run report's `expected` in 15/15 cells; `sum(created)` 449 = manifest rows 449; all fetcher=`edgar-v0.3`, license=`sec_public`; every filing has non-empty `accession` and `published_at`."],
    ["3b describe + timestamp", "**pass** (see caveat)", "Described AAPL 10-K `0000320193-21-000105`, 10-Q `0000320193-21-000056`, 8-K `.txt` `0000320193-21-000055`: all metadata fields present (`accession, cik, fetcher, filing_date, form, items, license, published_at, report_date, retrieved_at, sha256, source_type, source_url, ticker`). Cross-check vs EDGAR: 8-K stored `2021-04-28T20:30:33.000Z`, index page 'Accepted 2021-04-28 16:30:33' (Eastern, EDT = UTC-4) and SGML header `<ACCEPTANCE-DATETIME>20210428163033`: consistent. 10-K stored `2021-10-28T22:04:28.000Z`, index 'Accepted 2021-10-28 18:04:28', filing date 2021-10-29 (after-hours filing): consistent. **Caveat:** the five pilot companies are all active filers, where the API value is true UTC. This does *not* hold for 9 companies in the full set (§8 item 1)."],
    ["3b 8-K scan", "done", "All **219** stored 8-K `.txt` streamed; 0 read errors; **0 sha256 mismatches** vs stored metadata. **217 contain `<TYPE>EX-99.1`; 2 do not:** GOOGL `0001652044-21-000054` (2021-10-26) has `EX-99.01` (Alphabet's earnings release); NVDA `0001045810-19-000168` (2019-11-14) has `EX-95.1` ('Q3FY20 PRESS RELEASE') plus `EX-99.2` (CFO commentary), i.e. NVIDIA mistyped its press release. Per-filing table: `pilot/ex99_types.csv`."],
    ["3c idempotency", "**pass**", "run2: filing-level `created` 0; overall `created` 0; `exists` 10 (snapshots), `skipped_existing` 439; failures 0; object count unchanged (449)."],
    ["3d runs/ reports", "**pass**", "Both pilot reports are in `gs://claimledger/runs/`, byte-identical to the local copies (`cmp`), and each has `args.prefix == \"pilot/\"`."],
]))

# ---------------------------------------------------------------- Phase 2
add("\n## 5. Phase 2 — full ingest (`raw/`)\n")
add("### 5.1 Dry run (all 50 companies)\n")
add(f"`would_create` **{fr['dry']['stats']['would_create']:,}** = 4,059 filings + 50 companyfacts + 83 submissions pages; 0 failures; 83 SEC requests; every one of the 50 CIKs resolved through `--universe-csv`. Expected ≈ 1 10-K, 3 10-Q, 4 8-K per year from 2016-01-01 to the earlier of today or the company's last report. The `per yr` column is filings per year of reporting life (expected ≈ 8).\n")
rows = []
for r in ing:
    t = r["ticker"]; c = cs[t]; u = uni[t]
    k, q, x = (stored_f[(t, f)] for f in FORMS)
    stop = u["stopped_sec_reporting_date"]
    import datetime as dt
    end = dt.date.fromisoformat(stop) if stop != "NA" else dt.date(2026, 9, 28)
    yrs = (end - dt.date(2016, 1, 1)).days / 365.25
    rows.append([t, r["cik"], k, q, x, k + q + x, f"{(k+q+x)/yrs:.1f}", f"{c['first_periodic']} → {c['last_periodic_10K_10Q']}", stop if stop != "NA" else "", ("stopped" if u["stopped_sec_reporting"] == "true" else "")])
add(tbl(["Ticker (2015)", "CIK", "10-K (expected = stored)", "10-Q (expected = stored)", "8-K-2.02 (expected = stored)", "Total", "per yr", "First → last 10-K/10-Q", "Form 15 date", "Status"], rows))
add("""
**Every company/form is within ±20% of the model except the seven below; none has zero of any form** (DISH has one 8-K-2.02, see below). Expected (dry run) equals stored for all 150 (ticker, form) cells.

Companies with a shorter history all stopped reporting, matching `data/universe/universe.csv` (`last_10k_10q` equals the last stored 10-K/10-Q for all 50): ESRX (Form 15 2018-12-31), FOXA (2019-04-01), CELG (2019-12-13), ALXN (2021-08-02), CERN (2022-06-23), ATVI (2023-10-23), WBA (2025-09-08), DISH (2026-03-31), YHOO (last 10-Q 2017-05-09). EA filed Form 15 on 2026-08-14, 11 days after its last 10-Q, so its counts are essentially full. None of these is an error.

Deviations > ~20% (sources: live SEC submissions probe for DISH/YHOO/TSLA/REGN/CELG before the real run, then the stored manifests and the exhibits):

| Company / form | Stored vs model | Explanation |
|---|---|---|
| **DISH 8-K-2.02** | 1 vs ~41 (−98%) | Genuine. DISH furnishes earnings under Item 7.01/8.01 (98 8-Ks since 2016; exactly 1 has Item 2.02, in 2023). The 2.02 rule does not select them. DISH is effectively absent from the 8-K path. |
| **YHOO 8-K-2.02** | 24 vs ~5 (+344%); 10-K 2 vs 1.4 | 6 are Yahoo earnings releases (2016-02 to 2017-04). The other **18 are Altaba Inc. (registered fund) "Statement of Assets and Liabilities" exhibits, 2017-11 to 2026-05**, filed under the same CIK. The 10-K figure is a short-window artefact of the 1-per-year model (FY2015 and FY2016 10-Ks both filed inside 1.4 years). |
| **TSLA 8-K-2.02** | 89 vs ~43 (+107%) | Tesla files two 2.02 8-Ks every quarter: a production/deliveries release in the first days of the quarter and the earnings update about 3 weeks later (plus 2 Musk employee emails in 2018/2019 and a July 2017 clarification). |
| **REGN 8-K-2.02** | 61 vs ~43 (+42%) | Annual JPM Healthcare Conference deck (January, Item 2.02) each year, plus, since 2023, a quarterly early 8-K pre-announcing an acquired-IPR&D charge. |
| **ILMN 8-K-2.02** | 60 vs ~43 (+40%) | JPM-conference transcripts/updates in January most years, 'preliminary revenue' pre-announcements (2016–2021) and January preliminary full-year results (2024–2026). |
| **CELG 8-K-2.02** | 20 vs ~16 (+27%) | One extra 2.02 every January (2016–2019): preliminary results and/or next-year guidance in JPM week, before the Q4 release. |
| **INTU 8-K-2.02** | 52 vs ~43 (+21%) | Off-cycle outlook adjustments (e.g. late tax season 2017/2018/2021, COVID 2020, Credit Karma close 2020). |

Other companies within ±20% but above the model (BIIB 47, PYPL 49, AAL 51, FISV 48) have similar mid-quarter 2.02s (§7.3). Per-filing detail is in `full/candidate_revisions_final.csv`.
""")
add("### 5.2 Real run and rerun\n")
add(tbl(["Run", "Report (also in `runs/`)", "stats", "failures", "SEC requests"], [
    ["run1 (00:01–00:48 UTC, 46 min)", "run_report_2026-09-29T004801Z_21902d.json", json.dumps(fr["run1"]["stats"]), len(fr["run1"]["failures"]), fr["run1"]["sec_requests"]],
    ["run2 (identical command)", "run_report_2026-09-29T005712Z_aead9a.json", json.dumps(fr["run2"]["stats"]), len(fr["run2"]["failures"]), fr["run2"]["sec_requests"]]]))
add("\nrun1 did not stop early (no run1b needed); one transient SEC `503` (CHTR 0001091667-16-000390.txt) was retried by the script and recovered. `created` 4,192 equals the dry run's `would_create`. run2: `exists` 83 (same-day snapshots), `skipped_existing` 4,109 = 4,059 filings + 50 companyfacts. No `conflict` or `snapshot_kept_first` occurred in any run.\n")

nofirst = [r for r in fex if r["has_ex99_1"] != "True"]
def cat(r):
    t = r["ex99_types"].split("|") if r["ex99_types"] else []
    if not t: return "no EX-99.x"
    if any(re.fullmatch(r"EX-99\.0*1", x) for x in t): return "EX-99.01 variant"
    return "other EX-99.x only"
grp = defaultdict(list)
for r in nofirst: grp[(r["ticker"], r["ex99_types"] or ("(none) " + "|".join(x for x in r["doc_types"].split("|") if not x.startswith(("EX-101", "XML", "ZIP", "JSON", "EXCEL", "GRAPHIC")))))].append(r["filing_date"])
gl = [[t, ty, len(ds), f"{min(ds)} → {max(ds)}"] for (t, ty), ds in sorted(grp.items())]
nocats = Counter(cat(r) for r in nofirst)
tzc = Counter(r["ticker"] for r in tz if r["offset_hours"] == "0.0")
add("### 5.3 Checks\n")
add(tbl(["Check", "Result", "Evidence"], [
    ["3a manifest", "**pass**", f"`MANIFEST --prefix raw/edgar` (covers `raw/edgar/`, `raw/edgar-index/`, `raw/edgar-xbrl/`): **4,192 objects, 0 with missing required metadata**. Per-(ticker, source_type) filing counts equal the report's `expected` in 150/150 cells; `sum(created)` 4,192 = manifest rows 4,192; exactly 1 companyfacts object per company (50) and 83 submissions pages (19 companies with 1, 29 with 2, 2 with 3); prefixes `raw/edgar` 4,059, `raw/edgar-index` 83, `raw/edgar-xbrl` 50; all snapshot paths carry date 2026-09-29. **All 50 CIKs in `universe_ingest.csv` are present and each row's ticker equals the csv label.** No accession folder holds more than one object."],
    ["3b spot-check (describe)", "**pass**", "Described `raw/edgar/0001532063/0001532063-18-000004/esrx-12312017x10k.htm` (ESRX 10-K; stopped reporting 2018-12), `raw/edgar/0000816284/0001104659-19-058070/0001104659-19-058070.txt` (CELG 8-K; stopped 2019-12), `raw/edgar/0000804753/0000804753-22-000024/cern-20220331.htm` (CERN 10-Q; stopped 2022-06), and `raw/edgar-xbrl/companyfacts/0001011006/2026-09-29.json` (YHOO). All required metadata present, `fetcher=edgar-v0.3`, `retrieved_at` 2026-09-29. This spot-check is what led to §8 item 1: for ESRX, CELG and CERN the stored `published_at` equals EDGAR's Eastern clock time (e.g. CELG stored `07:37:04Z`, index page 'Accepted 07:37:04'), unlike the active companies."],
    ["3b 8-K scan", "done", f"All **2,091** stored 8-K-2.02 `.txt` streamed (2.6 GB, bytes discarded): 0 read errors, **0 sha256 mismatches**. **{sum(1 for r in fex if r['has_ex99_1']=='True'):,} (91.8%) contain `<TYPE>EX-99.1`; {len(nofirst)} do not** ({nocats['other EX-99.x only']} other-typed EX-99.x, {nocats['EX-99.01 variant']} `EX-99.01`-style, {nocats['no EX-99.x']} no EX-99.x). Per-filing table: `full/ex99_types.csv`; what they contain instead is in Appendix A."],
    ["3c idempotency", "**pass**", "run2: `created` 0 (filing-level and overall), `exists` 83, `skipped_existing` 4,109, failures 0; object counts unchanged (raw 4,192, pilot 449)."],
    ["3d runs/ reports", "**pass**", "`runs/` holds 4 reports. The two full-run reports have `args.prefix == \"raw/\"` and `universe_csv == data/universe/universe_ingest.csv`, and are byte-identical to the local copies. (The two pilot reports have `prefix == \"pilot/\"`.)"],
]))

add("\n## 6. Failures (every `failures` entry in every run report)\n")
allr = {**{"pilot/" + k: v for k, v in pr.items()}, **{"raw/" + k: v for k, v in fr.items()}}
add(tbl(["Report", "dry_run", "failures"], [[k, v["args"]["dry_run"], json.dumps(v["failures"])] for k, v in allr.items()]))
add("\n**No `failures` entries in any of the six reports** (no `not_found`, `missing_primary_doc`, `ticker_not_in_sec_map`, `company_level_error`, or per-filing errors). The only transient events were the two retried `503`s noted above.\n")

# ---------------------------------------------------------------- Phase 3
add("## 7. Phase 3 — statistics for the MS1 proposal\n")
add("All from `full/manifest.csv` and streamed reads of `raw/`; nothing was written to `raw/`. Tables/CSVs: `full/company_stats.csv`, `full/ex99_analysis.csv`, `full/guidance_share_by_company.csv`, `full/candidate_revisions_final.csv`.\n")
add("### 7.1 Per company: stored filings, years, reporting status\n")
rows = []
for r in ing:
    t = r["ticker"]; c = cs[t]; u = uni[t]
    st = "stopped " + u["stopped_sec_reporting_date"] if u["stopped_sec_reporting"] == "true" else "reporting"
    if t == "YHOO": st += " (CIK now Altaba fund; 6 real Yahoo earnings 8-Ks)"
    if t == "EA": st += " (Form 15 2026-08-14)"
    rows.append([t, c["n_10K"], c["n_10Q"], c["n_8K_202"], c["n_total"], c["years_covered"], c["last_periodic_10K_10Q"], st])
add(tbl(["Ticker", "10-K", "10-Q", "8-K-2.02", "Total", "Years", "Last 10-K/10-Q", "Status as of 2026-09-28"], rows))
add("\nTotals: 498 10-K, 1,470 10-Q, 2,091 8-K-2.02 = 4,059. 10 companies stopped reporting before today (ALXN, ATVI, CELG, CERN, DISH, EA, ESRX, FOXA, WBA, YHOO), 40 are still reporting. Delisted from Nasdaq but still reporting: FISV, KHC (per the universe README). No gap of more than ~130 days between consecutive 10-K/10-Q filings suggests a missing filing except four explained cases: KHC 2018-11→2019-06 (217 d, FY2018 10-K delayed by the accounting investigation and restatement, Item 4.02 8-K on 2019-05-06), ALXN 2016-07→2017-01 (159 d, late Q3 2016 10-Q during an audit-committee review), DISH 2023-11→2024-03 (144 d), COST ~135 d each year (10-K → next 10-Q; normal for its fiscal calendar).\n")

ex = [r for r in an if r["source"] == "ex99"]
flag = sum(r["guidance_flag"] == "True" for r in ex)
altaba = [r for r in ex if r["ticker"] == "YHOO" and r["filing_date"] >= "2017-06-01"]
flag2 = sum(r["guidance_flag"] == "True" for r in ex if r not in altaba)
add("### 7.2 Share of 8-K earnings releases with a forward-looking outlook/guidance section\n")
add(f"""**Result: {flag:,} of {len(ex):,} 8-K-2.02 filings that carry an EX-99.x exhibit ({flag/len(ex):.1%}) are flagged as containing an outlook/guidance section** ({flag2:,}/{len(ex)-len(altaba):,} = {flag2/(len(ex)-len(altaba)):.1%} if YHOO's 18 Altaba fund filings are excluded). The 27 filings with no EX-99.x are outside the denominator. Company median share is 93%. By filing year the share is flat at 71–79% (2016: 72%, 2019: 79%, 2020: 71%, 2025: 75%). **The true share is probably higher than 74%:** the hand-check below found no false positives but three false negatives in 20.

**Heuristic (v2, `analyze_8k_exhibits.py`).** For each EX-99.x exhibit, strip HTML, drop lines containing cautionary-statement boilerplate ('forward-looking statement', 'safe harbor', 'risks and uncertainties', 'actual results may differ'). The exhibit is *positive* if either:
1. a **forward sentence** has all of: a cue (`guidance|outlook|expects|expected to|anticipates|forecasts`, or 'providing/raising/updating … targets'); a financial noun (revenue, EPS, margin, cash flow, capex, bookings …; not needed when the cue is guidance/outlook/targets); a forward period marker ('first/second/third/fourth/next/coming quarter|year|half', 'full-year', 'fiscal YYYY', 'Qn', or a year ≥ the filing year); and a number ($, %, million/billion, a range, or 'single/double-digit') in the sentence or the next 300 characters. Sentences that only compare results with prior guidance ('compared to our guidance', 'previously provided', 'missed guidance', 'accounting guidance') are excluded; or
2. a **heading** line (≤ 90 chars) containing 'outlook', 'guidance' or 'financial targets' (not 'forward-looking'/'accounting') followed within 800 characters by a number.

Development: tuned on the pilot's 219 filings (positives by company looked right: NVDA every quarter, Apple until 2019, MSFT never), v1 → v2 fixed two false-negative classes found by the first hand-check.  {sum(1 for r in ex if r['guidance_flag']=='True' and r['heading']):,} positives come via a heading, {sum(1 for r in ex if r['guidance_flag']=='True' and not r['heading']):,} via forward sentences only.

**Hand-check (my own reading of the exhibit text; not independent labellers).** For each sampled filing I read the exhibit's headings and the first 22 (round 1) / 14 (round 2) non-boilerplate lines containing a forward-looking keyword (not every line of the exhibit), and judged from that text whether it contains an outlook/guidance section. I could see the heuristic's flag when the sample was drawn, so this is not a blind labelling. Samples were seeded random draws (companies not used for tuning, one filing per company, positives and negatives), files `full/handcheck_round1_*.csv`, `full/handcheck_round2_*.csv`.
""")
r1, r2 = rd(F + "handcheck_round1_labels.csv"), rd(F + "handcheck_round2_labels.csv")
add("**Round 1 — heuristic v1** (5 positives, 5 negatives, 10 companies):\n")
add(tbl(["Company / date", "v1", "My label", "Verdict", "Basis"], [[f"{r['ticker']} {r['filing_date']}", r["heuristic_v1"], r["my_label"], r["verdict"], r["basis"]] for r in r1]))
add(f"\nRound 1: **FP 0, FN 2** (TP 5, TN 3). Both FNs are systematic and were fixed in v2 (word-form magnitudes such as 'mid-single-digit'; 'targets' as a guidance cue). The v2 change flipped 45 filings, all False → True (ADBE 29, SBUX 8, KHC 4, WBA 2, ATVI 1, MDLZ 1), moving the overall share from 72.0% to 74.2%; the pilot set was unchanged.\n")
add("**Round 2 — heuristic v2** on a fresh sample (seed differs; excludes round-1 filings; 1 filing drawn from the v2-newly-flagged set, 4 other positives, 5 negatives restricted to full-size earnings releases ≥15,000 chars):\n")
add(tbl(["Company / date", "v2", "My label", "Verdict", "Basis"], [[f"{r['ticker']} {r['filing_date']}", r["heuristic_v2"], r["my_label"], r["verdict"], r["basis"]] for r in r2]))
add("""
Round 2: **FP 0, FN 1** (TP 5, TN 4). The remaining known false-negative class is letter-spaced headings with qualitative outlook text (Tesla's update letters: 'O U T L O O K'); I did not fix it, so Tesla's 27% share is likely understated. **Combined 20 hand-checked filings: FP 0, FN 3** (v1: 2 fixed; 1 open). With n = 20 this only supports 'precision is high, recall is imperfect', not a rate. Caveats: exhibits that state guidance only on the call (MSFT, COST, MNST, CME, FOXA, CMCSA) are correctly negative; Apple's release guidance stops around 2020; DISH (1 filing) is not meaningful.
""")

add("### 7.3 Candidate guidance revisions (8-K Item 2.02 off the quarterly cadence)\n")
off = [r for r in cand if r["role"] == "off_cadence"]
reg = [r for r in cand if r["role"] == "regular_release"]
rawc = rd(F + "candidate_revisions_raw.csv")
role = {r["accession"]: r["role"] for r in cand}
flagged = [r for r in rawc if r["flags"]]
add(f"""**Rules as specified:** (A) filed ≤ 45 days after another 8-K-2.02 of the same company; (B) a 5th (or later) 8-K-2.02 in the company's fiscal year (fiscal year = year of the latest fiscal-quarter-end before the filing; fiscal-year-end month taken from each company's 10-Ks). Literal application flags **{len(flagged)}** filings (A: 152, B: 138, both: 75). But the rules flag the *later* member of a close pair, which is usually the ordinary earnings release; the off-cadence filing is usually the earlier one. So I also grouped filings into ≤ 45-day chains (147 chains of ≥ 2 filings, 299 filings), identified the regular quarterly release in each, and classified the rest.

| | Filings |
|---|---|
| Rule-flagged (A or B) | {len(flagged)}: {sum(1 for r in flagged if role.get(r['accession'])=='regular_release')} are ordinary earnings releases flagged only because of an adjacent off-cadence filing or fiscal-year count; **{sum(1 for r in flagged if role.get(r['accession'])=='off_cadence')} are themselves off-cadence** |
| Off-cadence but not flagged by A/B (the earlier member of a pair) | {len([r for r in off if not next(x for x in rawc if x['accession']==r['accession'])['flags']])} |
| **Off-cadence total** | **{len(off)}** ({sum(1 for r in off if r['type'].startswith('operational'))} are Tesla's routine quarterly production/deliveries 8-Ks, so **{len(off)-sum(1 for r in off if r['type'].startswith('operational'))} excluding those**) |
| Ordinary releases inside these chains | {len(reg)} |

Off-cadence filings by type: """ + ", ".join(f"{k} {v}" for k, v in Counter(r["type"] for r in off).most_common()) + f""".

**How to read this list.** The full list (company, date, days since the previous 2.02, type, one-line description) is Appendix B and `full/candidate_revisions_final.csv`. Types and descriptions are derived from the exhibit headline and lead text (streamed, not stored), and for filings whose extracted headline was uninformative (49 hand-written entries in `classify_candidates.py`, some of them ordinary releases) I wrote the description from the exhibit's opening text; the rest use the extracted headline verbatim, so a few are terse. Limits: an off-cadence 2.02 that is > 45 days from any other 2.02 and not the 5th in its fiscal year is not caught; JPM-conference decks (REGN, ILMN, ALXN) are furnished under 2.02 but are not guidance revisions; the strongest genuine guidance changes are the AAPL 2019-01-02 revision, the AAL quarterly Investor Relations Updates, INTU's outlook adjustments, GILD 2021-01-11, INTC 2021-01-14, CTSH 2023-01-12 and EA 2018-08-30.
""")

# ---------------------------------------------------------------- Issues
add("## 8. Open issues and surprises\n")
add(f"""1. **`published_at` timezone is inconsistent across companies (highest priority for t0).** Comparing the stored value with the SGML header `<ACCEPTANCE-DATETIME>` (Eastern) in all 2,091 stored 8-K `.txt` files: 1,876 filings differ by exactly 4 h (EDT) or 5 h (EST), i.e. the API value is UTC; **215 filings have offset 0, and they belong to exactly 9 companies, each all-or-nothing:** SIRI 46, WBA 40, ATVI 31, ALXN 26, CERN 26, CELG 20, FOXA 13, ESRX 12, DISH 1. For those, `published_at` is Eastern wall-clock time with a `Z` suffix (e.g. CELG `2019-10-31T07:37:04.000Z` = EDGAR 'Accepted 07:37:04'; true UTC would be 11:37:04Z). I confirmed the same for 10-K/10-Q filings of WBA, SIRI, ATVI, ALXN, FOXA, CERN and ESRX against their EDGAR index pages, and confirmed UTC for MSFT, EA and YHOO/Altaba. The affected set is companies that filed Form 15 or went through a deregistration/successor event (8 of 10 stopped filers plus SIRI); EA (Form 15 on 2026-08-14) is still UTC, so I cannot state the cause. The raw layer keeps the API value (correct for a create-only raw layer). **Recommendation:** in `processed/`, derive t0 from the header `ACCEPTANCE-DATETIME` (Eastern) for 8-Ks and, for 10-K/10-Q, treat `published_at` as America/New_York local time for these 9 CIKs; the per-filing offsets are in `full/acceptance_tz_check.csv`.
2. **YHOO (CIK 1011006) is Altaba after mid-2017.** 18 of 24 stored 8-K-2.02 filings are fund statements (2017-11-20 → 2026-05-07), not earnings releases; the universe's 'stopped reporting 2017-05-09' refers only to 10-K/10-Q. Restrict YHOO to filings ≤ 2017-04-18 (6 earnings 8-Ks, 2 10-Ks, 4 10-Qs) for claim extraction. I did not touch the universe file.
3. **Exhibit typing varies, so `EX-99.1` string matching is not enough.** Of 172 8-K-2.02 filings without an exact `EX-99.1`: bare `EX-99` 87 (TXN 41, ADP 40, PCLN 2, ORLY, ROST, SIRI, TSLA 1 each), `EX-99.01`-style 56 (INTU 52, EBAY, GOOG, PYPL, TSLA 1 each), 2 malformed (`EX-99..1` BIIB 2017-04-25, `EX-99.` TXN 2020-01-22), and 27 with no EX-99.x at all. Of those 27, 3 carry the release as `EX-1` (ILMN 2016-05-03 and 2016-07-26, KHC 2019-06-07; I verified ILMN against EDGAR's document list, which shows the same `EX-1` documents, so our `.txt` files are complete) and 24 are short 8-K bodies with the content in the body (REGN 7, PYPL 6, BIIB 5, AAL, ALXN, GILD, ILMN, KHC, TXN 1 each). In the pilot NVDA typed its press release `EX-95.1`. Downstream should treat any `EX-99*` (and `EX-1`) as the release and keep the body-only filings in scope.
4. **DISH earnings are not 2.02 filings** (§5.1), so DISH contributes 1 8-K and 0% guidance share. Other companies furnishing earnings under 7.01 would be invisible in the same way; only DISH showed up here (all other companies have ≥ 12 2.02 filings).
5. **Amendments (10-K/A, 10-Q/A, 8-K/A) are excluded by design** (`classify()`); I did not count them (a few 8-K/A were seen in the probes: YHOO 2, TSLA 2, REGN 3, CELG 5).
6. **CIK continuity across successors** (already in the universe README): CHTR and SIRI filings under one CIK can come from a legal successor; FOXA is 21st Century Fox (CIK 1308161), not Fox Corp.
7. **Repo/doc drift.** `data/universe/README.md` open issue 7 ('`--universe-csv` does not exist yet') is now stale (I did not edit `data/`). The script's `--start` default is still 2018-01-01 while the study window starts 2016-01-01; I always passed it explicitly. `src/ingest/` still holds a stale local report from your earlier dry run (`run_report_2026-09-25T140818Z_b5fcf6.json`, gitignored); I left it, and I removed a `__pycache__` my helper scripts created there.
8. **`runs/` upload is not create-only.** `store.bucket.blob(f"runs/{{out}}").upload_from_filename(...)` has no `if_generation_match=0`; the filename contains a UUID so an overwrite is practically impossible. I did not change it (not one of the three guarantees), but it is the one write path in the script that is not create-only.
9. **Snapshots.** The submissions/companyfacts snapshots are dated 2026-09-29 (raw) and 2026-09-28 (pilot) by UTC launch date; companyfacts is a live view, so the raw copy is as of 2026-09-29. A later rerun on another day will add new dated snapshots (by design); the ~7.6 GB of filing objects are never re-fetched.
10. **Companies whose history looks incomplete:** none unexpectedly. Short histories are all explained by deregistration (§5.1); KHC and ALXN have late-filing gaps that are real (§7.1).
11. **Universe is unchanged.** I did not regenerate, edit or re-derive it; nothing in it looked wrong or incomplete to me. INCY (rank 50, boundary case vs ISRG) and the 2015-12-09 ranking date remain the open judgement calls recorded in its README.
12. **Not done / limits.** Phase 3 guidance heuristic is regex-based with a 20-filing hand-check by me; a proper estimate needs an independent labeller and a larger sample. I did not verify content of 10-K/10-Q primary documents (only their metadata and, for a few, timestamps).
""")

# ---------------------------------------------------------------- Appendices
add("## Appendix A — 8-K-2.02 filings without an exact `EX-99.1` (172): what they contain instead\n")
add(f"Pilot: 2 of 219 (GOOGL `EX-99.01`, NVDA `EX-95.1` + `EX-99.2`, §4.3). Full: {len(nofirst)} of 2,091, grouped below (`ticker`, exhibit types present, number of filings, date range). Per-filing detail: `full/ex99_types.csv` (column `doc_types` lists every document in the submission).\n")
add(tbl(["Ticker", "EX-99.x types present (or non-XBRL documents if none)", "Filings", "Dates"], gl))
add("\n## Appendix B — off-cadence 8-K Item 2.02 filings (candidate guidance revisions)\n")
add(f"{len(off)} filings. `gap` = days since the same company's previous 8-K-2.02 (blank for the first in the window). Tesla's routine deliveries reports are listed last as a group. Full table incl. rule flags and extracted headline: `full/candidate_revisions_final.csv`.\n")
rows = [[r["ticker"], r["filing_date"], r["days_since_prev_202"], r["type"], r["one_line"].replace("\n", " ")[:170]] for r in off if not r["type"].startswith("operational")]
add(tbl(["Company", "Date", "gap", "Type", "What the exhibit announces"], rows))
tsla = [r for r in off if r["type"].startswith("operational")]
add(f"\nTesla routine quarterly production/deliveries 8-Ks (Item 2.02): {len(tsla)} filings, {tsla[0]['filing_date']} → {tsla[-1]['filing_date']} (first days of Jan/Apr/Jul/Oct each quarter; about 3 weeks before the quarterly update letter).\n")

add("## Appendix C — files\n")
add("""`ingest_outputs/` (gitignored): `pilot/` and `full/` each hold `dryrun.log`, `run1.log`, `run2.log`, the six run reports (dry, run1, run2 per phase), `manifest.csv`, `ex99_types.csv`; `full/` also `company_stats.csv`, `ex99_analysis.csv` (+ `_v1`), `guidance_share_by_company.csv`, `acceptance_tz_check.csv`, `candidate_revisions_{raw,described,final}.csv`, `handcheck_round{1,2}_{sample,labels}.csv`, `dryrun_deviation_probe.log`. `scripts/` holds every helper script. `ingest_edgar_v0.3.diff` is the code change.
""")
open("ingest_outputs/ingest_report.md", "w").write("\n".join(S))
print("report written:", len("\n".join(S)), "chars")
