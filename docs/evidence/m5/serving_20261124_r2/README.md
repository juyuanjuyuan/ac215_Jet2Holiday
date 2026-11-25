# Serving tables `serving_20261124_r2` (M4-15.10)

`serving_20261124_r1` with M4-15's families table replaced by the one from the unified TabPFN 3.5 bundle (M4-15.10). Published
create-only on 2026-11-24. Work log: `docs/worklog/longtimenos/1124.md`, entry "M4-15.10". Results:
`docs/experiments/m4-15-multi-family.md`, section "M4-15.10". Commands: `docs/runbooks/serving-predictions.md`.

| Object | sha256 of `manifest.json` |
|---|---|
| `gs://claimledger/models/serving_20261124_r2/` (7 objects) | `c73eb92fdc0e50128e9225f1eeeb107c4d0c6966da432bd25d86721dfba72d7b` |
| `gs://claimledger/models/m415_bundle_20261124_r1/` (4 objects, the unified family bundle) | `4b56b246075f42d1a3620d373ca7b7ee1cac9ceb2be2a64de2e8f11d0dc2bd99` |

Both were uploaded with `docs/evidence/m5/serving_20261124_r1/publish_dir.py`: it stops if the prefix holds anything, uploads with
`--no-clobber` and downloads every object again; every object equals the local file by sha256.

| Table | Model | Run on | Rows | sha256 |
|---|---|---|---|---|
| `predictions.parquet` (`run.json`) | A0 `m401_A0_frozen_20261123_r1`; unchanged from `serving_20261124_r1` | longtimenos' Mac | 4,391 development, 603 live | `c1dd47fb9b33...` |
| `predictions_dynamic.parquet` (`run_dynamic.json`) | B2p `m401_B2p_frozen_20261123_r1`; unchanged from `serving_20261124_r1` | GCP VM, Linux | 603 | `a7e187376e68...` |
| `predictions_families.parquet` (`run_families.json`) | `m415_bundle_20261124_r1` (unified TabPFN 3.5, one Platt map), `families.py predict` | GCP VM `claimledger-m415u`, Linux | 1,250 (719 shown) | `b73d7a469112...` |

## Checks

- **Same rows as `serving_20261124_r1`'s families table:** 1,250 rows matched on claim and family; claims, companies, base rates and
  dates are unchanged; only `p_fulfilled`, `shown` and `model_version` change (`families_diff.txt`). Shown: revenue, gross margin and
  directional (719 rows) instead of capex (531 rows).
- **Held-out access log:** 0 -> 0 in `fit-bundle` and `predict`.
- **API bundle** (local, not deployed; built by `deploy/cloudrun/deploy.sh bundle` with `SERVING_RUN=serving_20261124_r2` into
  `out/api_bundle_r2check`, `bundle.json` sha256 `5a3545e5b6fc...`): only `families.parquet` differs from the bundle of revision
  `claimledger-api-00009-84g`; 1,185 family rows, 654 shown; the 65 directional rows whose claim is held-out are skipped, as before.
  `api_check.txt`: a live revenue claim now shows the family probability (0.723, next to the base rate 0.797); a live capex claim
  shows its base rate only (`display: reported_only`).

- **Deployed** on 2026-11-24 (19:11 EST; 00:11 UTC on 11-25) with longtimenos' yes: `deploy.sh bundle` with `SERVING_RUN`, then
  `make deploy-cloudrun` from the `deploy-serving` worktree; revision `claimledger-api-00010-54l` (image `api:15474778bab1`, API code as `00009-84g`),
  smoke test 11 of 11; the public URL gives the same two claim pages as `api_check.txt` (`deploy_20261124_r2.txt`).

Files: `serving_manifest.json`, `m415_bundle_manifest.json`, `families_diff.txt`, `api_check.txt`, `deploy_20261124_r2.txt`.
