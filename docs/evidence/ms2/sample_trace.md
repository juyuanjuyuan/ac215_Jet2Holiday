# Sample trace (M2-01.7): one claim through every link of the sample stack

Date: 2026-10-18. Every value below was read from the output of the `make run` recorded in [`run.log`](run.log) (fresh local clone at `62d9ad3`, on top of `main` `8296c81`, owner's Mac, arm64)
or from the committed inputs that run read. The containers produced links 3, 5 and 6; links 1, 2 and 4 are committed inputs (the sample does not re-run `process` or the extractor, ADR-0002 D3 = B); the `extract` container checked link 2's file before `resolve` read it (sha256 against `EXTRACTIONS.json`, schema v0, unique ids).
Replaces the partial trace of 2026-10-10 (links 2, 3, 5, 6 missing then; that version is in git history, commit `b571d2b`). Sample data only. Not investment advice; a miss is not an accusation of bad faith.

## The claim

| | |
|---|---|
| Company | FB (Meta), CIK `0001326801` |
| Source filing | 8-K `0001326801-22-000015`, exhibit `EX-99.1`, section `press_release_outlook` |
| `t0` (EDGAR acceptance time, the day) | 2022-02-02 (`t0_rule` utc, basis `sgml_header_acceptance_datetime`) |
| Sentence | `6da5f7e5122fd22a1cba`: "We expect first quarter 2022 total revenue to be in the range of $27-29 billion, which represents 3-11% year-over-year growth." |
| Propositions | `6da5f7e5122fd22a1cba#1` (level, traced below) and `#2` (year-over-year growth 3-11 %, same verdict, values at the end) |

## Chain

| Link | Produced by | Where | Value for `6da5f7e5122fd22a1cba#1` |
|---|---|---|---|
| 1. Source sentence with provenance | `process` (`proc_20261002_r2`), committed sample | `data/sample/processed/sentences.parquet`, `filings.parquet` | accession above, characters 4340-4466 of the section, `pre_tier` 3, `horizon_kind` explicit |
| 2. Structured proposition (schema v0) | extractor `ext_doc_v1` (`claude-sonnet-5-5`, few-shot `examples_v1` + verifier call; verifier `origin` kept), committed sample; checked in the stack by the `extract` container (replay, no LLM call) | `data/sample/extractions/ext_doc_v1.records.jsonl` line 872 | revenue, GAAP, target `FY2022Q1` (explicit), comparison level, `between` 27,000,000,000 and 29,000,000,000 USD (stated), unconditional, tier 3; `raw_span` characters 4340-4419. No person checked this record (ADR-0010 rejected) |
| 3. Outcome prediction made without the outcome | `predict` container (M2-09 numeric baselines) | `out/predict/baselines_dev.parquet` | B1 always fulfilled: p = 1.0; B2 development base rate: p = 0.968 (fit on 63 claims of earlier folds); B3 guidance midpoint: 28,000,000,000; B4 prior surprise: 28,000,000,000 (fewer than 2 earlier FB claims resolved before `t0`: falls back to the midpoint). Every baseline implies fulfilled |
| 4. Later first-reported actual from XBRL | `process` `fin_periods`, committed sample | `data/sample/processed/fin_periods.parquet` | Q1 2022 (2022-01-01 to 2022-03-31) revenue 27,908,000,000 USD, concept `RevenueFromContractWithCustomerExcludingAssessedTax`, `period_status` ok, first reported in `0001326801-22-000057` on 2022-04-28 |
| 5. Verdict | `resolve` container (resolver v0, ADR-0012) | `out/resolve/resolved_v0.parquet` | **fulfilled**: realized 27,908,000,000 within [27,000,000,000, 29,000,000,000], tolerance 0, `fact_accession` `0001326801-22-000057`, `resolved_at` 2022-04-28, `derived` false |
| 6. API response carrying the data version | `api` container through `frontend` (nginx) | `GET localhost:3000/api/claims/6da5f7e5122fd22a1cba%231` (full response in `run.log`) | `data_version` = `DATA_VERSION container=api profile=sample reads=verdicts:resolve_v0@8a6317e9b399 ...`; `claim`, `source` (sentence text and SEC filing link), `verdict` fulfilled, `actual` 27,908,000,000 with its filing link, `prediction` with the four baselines; `/version` reports `code_commit` `62d9ad3...` and lists `extract` and `resolve` under `stages` |

Point-in-time check: the actual was first reported on 2022-04-28, after `t0` 2022-02-02, so it is a legitimate outcome label for this claim. The baselines use only the claim itself (B1, B3) and claims resolved before `t0` (B2's earlier folds, B4's company history); `predict` reads development rows only (`t0` before 2025-01-01).

Proposition `#2` (year-over-year, same sentence): guided 3 to 11 %, realized 6.64 % (27,908,000,000 against the Q1 2021 base 26,171,000,000 from `0001326801-21-000033`), verdict fulfilled; B3 and B4 predict 7.0 %.

## What this trace does not show

- It is one claim of the five-company sample (2,000 extraction records, 204 scored rows, 76 development claims evaluated by `predict`), not a result of the full universe (`docs/evidence/ms2/resolver_v0_report.md`, `outcome_baselines_dev.md`).
- The extractor and `process` did not run in this stack; their outputs are the committed sample (the `extract` container only checks it). Their own runs: `ext_doc_v1` (PR 47), `proc_20261002_r2` and the one container run of `process` in `make run-full` (2026-10-10, `run_full_check.md`).
- The pretrained-LLM outcome baseline is not in the chain: it is scored once on the held-out test in M4-02 (team decision, plan M2-09).

## Reproduce

```bash
make run
curl -s 'localhost:3000/api/claims/6da5f7e5122fd22a1cba%231' | python3 -m json.tool
grep '"6da5f7e5122fd22a1cba#1"' data/sample/extractions/ext_doc_v1.records.jsonl | python3 -m json.tool
uv run --project src/predict python - <<'PY'
import pandas as pd
r = pd.read_parquet("out/resolve/resolved_v0.parquet"); p = pd.read_parquet("out/predict/baselines_dev.parquet")
print(r[r.proposition_id.str.startswith("6da5f7e5122fd22a1cba")].T)
print(p[p.proposition_id.str.startswith("6da5f7e5122fd22a1cba")].T)
PY
make down
```
