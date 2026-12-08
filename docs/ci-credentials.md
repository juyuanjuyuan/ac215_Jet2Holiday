# CI credentials for GCP (M5-03)

GitHub Actions reaches project `ac215-508218` through workload identity federation: a workflow run trades its GitHub OIDC token for
a short-lived Google token. No key file exists, and no repository secret is needed. Set up by longtimenos on 2026-11-23
(`docs/worklog/longtimenos/1123.md`).

| What | Value |
|---|---|
| Pool / provider | `github` / `claimledger-repo` (issuer `https://token.actions.githubusercontent.com`); accepts only tokens of repository id `1362138890` (`juyuanjuyuan/ac215_Jet2Holiday`) with owner id `118494652` |
| Provider resource | `projects/663206877183/locations/global/workloadIdentityPools/github/providers/claimledger-repo` |
| `gha-eval@ac215-508218.iam.gserviceaccount.com` | `roles/storage.objectViewer` on `gs://claimledger`. Any workflow run of the repository, pull requests included: evaluate-only jobs |
| `gha-retrain@ac215-508218.iam.gserviceaccount.com` | `roles/aiplatform.user` (project), `roles/iam.serviceAccountUser` on the Compute Engine default account (the pipeline's job identity), `roles/storage.objectViewer` on the bucket, `roles/artifactregistry.writer` on the `claimledger` repository. Only runs on `refs/heads/main`: merges, the weekly check, manual runs |
| `claimledger-deployer@ac215-508218.iam.gserviceaccount.com` | `roles/container.developer` (project: deploy to the GKE cluster `claimledger`), `roles/artifactregistry.writer` on the `claimledger` repository. Only runs on `refs/heads/main`. Added 2026-12-08 by juyuanjuyuan for deploy on merge (M5-02.4); see `docs/deployment.md` section 8; removed at the GKE teardown |

A workflow needs `permissions: id-token: write` and the step
`google-github-actions/auth@v3` with `workload_identity_provider` and `service_account` as in `.github/workflows/gcp-credentials.yml`,
which checks the read-only account on every change to these two files: it lists the bucket and fails if a write succeeds.

Revoke: remove the account's `roles/iam.workloadIdentityUser` binding, or disable the provider
(`gcloud iam workload-identity-pools providers disable claimledger-repo --location=global --workload-identity-pool=github`).
