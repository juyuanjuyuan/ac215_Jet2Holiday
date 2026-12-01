# Contract 1.4.0 deployed (M4-05, 2026-11-30)

Run by ewu18 from `main` `5694ecd7` with `deploy/cloudrun/deploy.sh` (work log `docs/worklog/ewu18/1130.md`, entry "M4-05: deploy contract 1.4.0").

- `bundle.txt`: the bundle build (`LABEL_RUN=labels_20261126_r5`, `SERVING_RUN=serving_20261126_r2`, manifest sha256 `694b4d5c...`, web evidence
  `docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv.gz`): 219,041 claims (held-out 31,728, read logged per ADR-0025), 350 companies,
  1,386 web pages joined, `ladder.json` and `calibration.json` written, `code_dirty: false`.
- `smoke_candidate.txt`: `scripts/smoke_cloudrun.py` on the candidate's tag URL (`cand-api140`, no traffic): 17 requests, 0 failed checks.
- `smoke_public.txt`: the same on the public URL after `deploy.sh promote`: 17 requests, 0 failed checks.
- Result: revision `claimledger-api-00019-baz` = commit `5694ecd7a410` takes 100% of traffic (created 2026-11-30 17:17 UTC); the previous
  revision `claimledger-api-00017-cel` (commit `6b649a78152d`, contract 1.3.0) keeps 0% and is the rollback target.

The two smoke transcripts are written on ewu18's machine and committed by him.
