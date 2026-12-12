# Runbook: refresh the LLM explanations on GKE (M5-01.8)

**Why.** Every cached explanation was written for one probability on one date. The deployed bundle (`labels_20261209_r1` /
`serving_20261209_r1`) moved `as_of`, so the API serves the template for 1,066 claims, including **all 603 live (dynamic) claims**
(`docs/evidence/ms5/gke/explanations_labels_20261209_r1.md`). This run writes the missing explanations, keeps the 15,840 that still
hold, and redeploys the GKE data bundle with them. The code on the cluster does not change.

**Who.** Anyone with read and create access to `gs://claimledger`, and for the last phase also GKE Developer, Artifact Registry
Writer and Docker. The GKE data redeploy belongs to the M5-01 owner (juyuanjuyuan). If someone else runs it, it also counts as
M5-01.6's second-person redeploy: say so in the PR.

## What runs where

| Phase | Needs | Time | Side effect |
|---|---|---|---|
| `fetch` | `gcloud` login | ~10 min (~1 GB) | none (read-only) |
| `compute` | `uv`, a logged-in `claude` CLI | ~1 h drivers (TabPFN, CPU) + LLM batch (~600 claims) | LLM calls on the runner's Claude account |
| `publish` | `gcloud` login | 1 min | create-only upload to `gs://claimledger/explanations/$RUN_ID/` |
| `deploy` | `gcloud`, `kubectl` + `gke-gcloud-auth-plugin`, Docker `buildx` | ~15 min | new bundle image; `kubectl apply` on the showcase cluster |

All four run on one machine (the files `fetch` downloads are what `compute` reads). Every step skips the work it already finished,
so rerun the same phase after an interruption.

## Steps

```bash
git fetch origin && git switch -c <your-handle>/mlops-explain-run origin/paranxia919/mlops-explain-refresh   # or from main once merged
gcloud auth login && gcloud auth application-default login && gcloud config set project ac215-508218
export RUN_ID=explain_$(date +%Y%m%d)_r1                                 # a new id; publish refuses an existing one

scripts/explain_refresh.sh fetch
nohup scripts/explain_refresh.sh compute > explain_compute.log 2>&1 &    # keep the machine awake (caffeinate -i on macOS)
tail -f explain_compute.log                                              # "compute done: <sha256>  explanations.jsonl"
scripts/explain_refresh.sh publish
scripts/explain_refresh.sh deploy
```

- `compute` exits with code 2 at a Claude usage limit: wait, then run `compute` again (done claims are kept).
- `ONLY=all` also rewrites the 463 stale base-rate claims (more LLM calls). The default `ONLY=dynamic` writes the 603 live claims.
- `attach` stops if the refitted B2p does not reproduce the served p within 0.02. Report that; do not loosen it.
- The first TabPFN run downloads the model weights from Hugging Face.

## Done when

- `ingest_outputs/explain_local/$RUN_ID/check.json` has `"errors": 0`. Its `seed.json` says what was carried over.
- `docs/evidence/ms5/gke/explanations_labels_20261209_r1_$RUN_ID.md` shows the dynamic claims as `llm`. The 11-30 file showed 0 of 603.
- `smoke_explain_$RUN_ID.txt` passes. `deploy/gke/gke.sh url` shows an LLM explanation on a live claim's page.
- A PR on the branch with those two evidence files and the numbers in the M5-01.8 row of
  `docs/plans/milestone5/01-gke-deployment-and-scaling.md`.

## Prompt for your agent (paste as is)

> In the Claim Ledger repo, follow `AGENTS.md`, then run `docs/runbooks/explain-refresh.md` end to end on your own branch
> `<your-handle>/mlops-explain-run` cut from `origin/paranxia919/mlops-explain-refresh`. First write a work log entry in your own `docs/worklog/<handle>/MMDD.md` citing M5-01.8 and
> that runbook. Check `gcloud storage ls gs://claimledger/labels/labels_20261209_r1/`; if it fails, stop and ask me to log in.
> Run `fetch`, then `compute` under `nohup` while you watch its log, then `publish` and `deploy`. Show me the `seed.json` and
> `check.json` numbers before `publish`, and the coverage table before `deploy`. Stop and ask me if any step fails, if `attach`
> reports a driver gap above 0.02, or if the coverage table shows fewer `llm` claims than the 15,840 before. Do not change any gate,
> overwrite or delete a bucket object, or touch held-out claims. At the end, commit the evidence files, update the M5-01.8 row with
> the new counts, open a PR, and report the run id, the sha256 of `explanations.jsonl`, and the bundle image.
