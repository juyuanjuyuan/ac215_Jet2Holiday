---
name: data-stage
description: Rules for pipeline stages that read or write data layers (ingest, process, extract, resolve): GCS write-once layers, point-in-time correctness, determinism, QC gates, SEC access, containers.
---

# 2. Data stage

Applies to `src/ingest`, `src/process`, and future `src/extract` / `src/resolve`. The shape to copy is `src/process/`.

## 2.1 Before you code

Read: `docs/STATUS.md` (data caveats and open decisions first), the READMEs of the stage you change and of the stages that consume
its output, `config/expectations.yaml` if the stage has one. Many data quirks are not visible in code: for example 9 CIKs carry Eastern
wall-clock `published_at` labelled `Z`, YHOO's CIK becomes Altaba, and revenue concepts switch at the 2018 standard. They are listed in STATUS.

## 2.2 Layers and write rules

| Prefix in `gs://claimledger/` | Rule |
|---|---|
| `raw/` | Exactly as fetched. Create-only (`if_generation_match=0`). Never overwritten or deleted. Cannot be regenerated if lost. |
| `processed/<run_id>/` | Produced by code only, from `raw/` and `annotations/`. Never hand-edited. Create-only under a new run id. |
| `annotations/` | Human labels. Append-only, timestamped exports. Cannot be regenerated. |
| `runs/` | One JSON report per run. |

- Run id format used so far: `proc_YYYYMMDD_rN`. Any code change after a run makes its manifest code hash stale: publish a **new** run id.
- Publishing is a separate explicit step from building (`--stage upload` in `src/process`) and is a **[SIDE EFFECT]** in your work log entry.
- Superseded runs stay in the bucket. Deleting them is a human decision. Say which run id is current in STATUS.
- Prefer the local raw cache over re-reading `raw/` from GCS; use the read meter if the stage has one. Record bytes read in your entry.

## 2.3 Correctness rules

- **Point in time.** `t0` is the acceptance time, as a New York calendar day (see the t0 rules in `src/process/README.md`). Use `xbrl.as_of(...)`
  for anything evaluated at `t0`. A feature that uses a later filing, a restated value, or `*_latest` is look-ahead and invalid.
- **First-reported values** for resolution. Periods from fact start/end dates, never from `fy`/`fp`. Q4 = FY minus 9M YTD, flagged `derived`.
- **No silent fixes.** Missing or ambiguous becomes an explicit status (`ambiguous`, `unresolvable`, `indeterminate`) with a reason, not an imputed value.
- **Key by CIK.** Tickers are labels. An entity can change name and ticker; check continuity before joining across years.
- Rule tables (lexicons, concept maps, overrides) live in versioned YAML under the stage, with hashes recorded in the manifest. Do not hard-code them.

## 2.4 Determinism, gates, provenance

- A rerun with the same inputs must be byte-identical (`--compare-with <earlier run>` in `src/process`). No wall-clock, unseeded randomness, or dict-order dependence in outputs.
- Every QC check and in-stage assertion is a recorded gate with expected vs actual. A failed gate stops the run.
  **Never relax a gate or edit `expectations.yaml` to make a run pass.** If you believe the expectation is wrong, explain with evidence in your entry and ask.
- Every output row traces back: source accession, content hash, run id, code hash. Spans carry character offsets that are asserted against the source text.
- A stage that finds something it cannot handle writes a reject/known-gap row with the reason. It does not skip it quietly.

## 2.5 SEC access (ingest and anything that calls sec.gov / data.sec.gov)

- At most 10 requests/second in total across all workers (shared token bucket), a User-Agent that names the project and a contact, exponential backoff on 429/5xx.
- Restartable and idempotent: a rerun skips what is already stored and never duplicates it. Write a run report.
- Scope rules drop things (for example the Item 2.02 rule misses some earnings releases filed under other items). Changing scope means re-ingest: ask first.

## 2.6 Containers

- One `Dockerfile` per stage, built from the repo root, credentials and large inputs mounted rather than baked in, `uv sync --frozen`.
- If you have not built and run it, say "not built" in the README and your entry. Do not describe an unbuilt image as working.
- Dependencies go in the stage's `pyproject.toml` with `uv.lock` committed. A new heavy dependency is an "ask first".

## 2.7 Done means

Gates pass, unit tests pass, rerun is byte-identical, stage README documents inputs, outputs, schemas and gates, STATUS row updated
(including the current run id and anything you could not resolve). See `skills/5-verify.md` and `skills/6-handoff-and-pr.md`.
