---
name: verify
description: How to prove a change works before calling it done, and how to report results honestly, including skipped and unrun checks.
---

# 5. Verify

Verification is the exit condition of every task, and the numbers go in your work log entry.

## 5.1 What to run

| Change | Run |
|---|---|
| Any code in a stage | That stage's tests: `uv run --project src/<stage> pytest tests/<stage> -q` |
| Data layer or pipeline logic | The stage's gates and count checks against `config/expectations.yaml`; a rerun with the same run id inputs and `--compare-with` for byte-identical output; spot-check a sample of rows against the source filing |
| Model or experiment | The leakage tests (split boundaries, purge, no feature after `t0`); the same seed reproduces the metric within tolerance; baselines computed on the same split |
| Repo tooling (`scripts/`, workflows) | `pytest tests/scripts -q` and a simulated run of the script |
| Service or container | Build from a clean checkout; hit `/health`; run the demo path |

## 5.2 Writing tests

- New pure logic (period alignment, t0 conversion, parsers, metric resolution, split/purge) gets a unit test with a tiny inline fixture.
- A bug fix gets a regression test that fails without the fix.
- Unit tests run offline: no network, no GCS, no dependence on gitignored files. A test that needs a local run or cache must skip with a clear reason and
  must not be the only coverage of that behaviour.
- Tests clean up after themselves (temp dirs, servers, connections) and never depend on one developer's login, cache or data directory.

## 5.3 Debugging order

Reproduce and keep the evidence (command, output, row ids). Find the smallest root cause. Write the regression test or gate. Make the minimal fix. Rerun. Record symptom, cause, fix and guard in your entry's Outcome. Do not stack several speculative fixes.

## 5.4 Reporting (this is where agents fail most)

- Quote the commands and the real results: "`pytest tests/process -q`: 68 passed, 0 skipped" or "60 passed, 8 skipped (no local processed run, data-level checks did not execute)".
- **A skip is not a pass. A warning is not a pass. "Should work" is not a pass.**
- Say what you did not run and why, and what that leaves unproven. Say if an image was never built or a path was never exercised.
- If something failed, say so first, with the output, even if you fixed it afterwards.
- Do not weaken a test, gate or expectation to get green. If you think it is wrong, show the evidence and ask.
