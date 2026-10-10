# Sample trace (M2-01.7): one sentence, as far as the pipeline goes today

Date: 2026-10-10. Built from the committed sample `data/sample/` (layer `sample-5co-r2@fa88066a500d`, a subset of `proc_20261002_r2`) with `pandas` on the parquet files, **by hand, not by a container**.
This is a **partial** trace: only the links that exist are shown, and the missing ones are named. Nothing below is a verdict or a prediction produced by the pipeline.

## The claim

| | |
|---|---|
| Company | FB (Meta), CIK `0001326801` |
| Source filing | 8-K `0001326801-22-000015`, items 2.02 and 9.01, exhibit `EX-99.1` (press release outlook section) |
| `t0` (EDGAR acceptance time, the day) | 2022-02-02 (`t0_rule` utc, basis `sgml_header_acceptance_datetime`) |
| Sentence id | `6da5f7e5122fd22a1cba` (`sentences.parquet`, `pre_tier` 3, `horizon_kind` explicit, `horizon_cue_text` "first quarter 2022") |
| Text | "We expect first quarter 2022 total revenue to be in the range of $27-29 billion, which represents 3-11% year-over-year growth." |
| Numbers found by `process` | range $27-29 billion (low 27.0e9, high 29.0e9); range 3-11 % |

## Chain: what exists

| Link | State | Where |
|---|---|---|
| 1. Source sentence with provenance (accession, section, character offsets, `t0`) | **exists** | `data/sample/processed/sentences.parquet`, `filings.parquet` |
| 2. Structured proposition (schema v0: metric, period, unit, bounds) | **does not exist in this repo's `main`**. The `numbers` and `horizon_*` columns above are rule-based features of `process` (STATUS caveat 10), not a proposition. The extractor is M2-05 (`longtimenos`, not merged) | n/a |
| 3. Outcome prediction made without the outcome | **does not exist** (M2-09, no owner) | n/a |
| 4. Later first-reported actual from XBRL | **exists** (below) | `fin_periods.parquet` |
| 5. Verdict from a resolver | **does not exist**; the `resolve` container is a skeleton (M2-06, no owner) | `out/resolve/stage_status.json` says `"implemented": false` |
| 6. API response carrying the data version | **only `/health` and `/version`** (skeleton); no claim endpoint yet (M2-07) | `curl localhost:9000/version` |

## Link 4: the later reported figure the resolver will read

`fin_periods`, CIK `0001326801`, `period_status` ok, concept `RevenueFromContractWithCustomerExcludingAssessedTax`, not `revenue_concept_suspect`, not restated (`revenue_latest` equals `revenue_first_reported`):

| Period | First-reported revenue | First reported in (filed) | `revenue_yoy` |
|---|---|---|---|
| 2021-01-01 to 2021-03-31 (Q1 2021, the base) | 26,171,000,000 | `0001326801-21-000033` (2021-04-29) | 0.4755 |
| 2022-01-01 to 2022-03-31 (Q1 2022, the target period) | 27,908,000,000 | `0001326801-22-000057` (2022-04-28) | 0.0664 |

Point-in-time check: the target figure was first reported on 2022-04-28, after `t0` 2022-02-02, so it is a legitimate outcome label for this claim and no feature at `t0` may use it.
For reading only (this is arithmetic, not the resolver's rule v0, which is M2-06.1): 27.908 is inside 27-29 billion, and 6.64 % is inside 3-11 %.

## Reproduce

```bash
uv run --project src/process python - <<'PY'
import pandas as pd
b = "data/sample/processed/"
s = pd.read_parquet(b + "sentences.parquet"); p = pd.read_parquet(b + "fin_periods.parquet")
print(s[s.sent_id == "6da5f7e5122fd22a1cba"].T)
print(p[(p.cik == "0001326801") & p.period_end.astype(str).isin(["2021-03-31", "2022-03-31"])].T)
PY
```
