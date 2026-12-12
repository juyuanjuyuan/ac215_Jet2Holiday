#!/usr/bin/env bash
# M5-01.8: regenerate M4-10's cached LLM explanations for a new label/serving run and serve them on GKE.
# A new serving run moves `as_of` (and some probabilities), so the API falls back to the template for those claims. This script
# carries over every earlier explanation that still holds (`run.py seed`), writes only the missing ones with the LLM, publishes the
# file create-only under a new explain run id, and redeploys the GKE data bundle with it. Runbook: docs/runbooks/explain-refresh.md.
#
#   scripts/explain_refresh.sh fetch     LOGIN, read-only on GCS: the serving bundle without held-out claims, the processed run, the
#                                        B2p bundle and the earlier explanations
#   scripts/explain_refresh.sh compute   no GCP login (needs a logged-in `claude` CLI): facts, B2p snapshots, drivers (about 1 h of
#                                        TabPFN on CPU), retrieval, seed, the LLM batch, check. Resumable: rerun after a usage limit
#   scripts/explain_refresh.sh publish   LOGIN, [SIDE EFFECT] create-only upload to gs://claimledger/explanations/$RUN_ID/
#   scripts/explain_refresh.sh deploy    LOGIN + kubectl + docker, [SIDE EFFECT] the GKE data redeploy (docs/deployment.md section 6)
#                                        on the code the cluster already runs, then the smoke test and the coverage count
#   scripts/explain_refresh.sh all       the four in order
# Settings (environment): RUN_ID (required, e.g. explain_20261212_r1), LABEL_RUN, SERVING_RUN, SEED_FROM, ONLY (dynamic | base_rate
# | all: which stale claims the LLM writes), THREADS. Run from the repo root. Nothing here deletes or overwrites a bucket object.
set -euo pipefail

RUN_ID="${RUN_ID:?set RUN_ID, e.g. RUN_ID=explain_$(date +%Y%m%d)_r1}"
LABEL_RUN="${LABEL_RUN:-labels_20261209_r1}"
SERVING_RUN="${SERVING_RUN:-serving_20261209_r1}"
SEED_FROM="${SEED_FROM:-gs://claimledger/explanations/explain_20261130_r1_p2/explanations.jsonl}"
B2P="${B2P:-m401_B2p_frozen_20261123_r1}"                  # the weekly run's B2p (deploy/refresh/baseline.yaml models.b2p)
ONLY="${ONLY:-dynamic}"
THREADS="${THREADS:-8}"
CONFIG=src/explain/config/explain_v2.yaml                   # the shipped configuration (src/explain/README.md)
STRATEGY="cascade:claude-sonnet-5-5,claude-opus-5-5"         # the strategy explain_20261130_r1_p2 shipped
B=gs://claimledger
# Homebrew's gcloud lacks the gcloud-crc32c helper that sliced downloads call, so a large file fails with "gcloud crashed
# (TypeError): ExecutionError"; whole-file downloads check their hash in Python instead (this process only, no config change)
export CLOUDSDK_STORAGE_SLICED_OBJECT_DOWNLOAD_THRESHOLD=0

IN="ingest_outputs/scratch/api_bundle_inputs/$LABEL_RUN"   # where deploy.sh bundle downloads labels, records and serving tables
NOHO=out/api_bundle_noheldout                                # facts read a bundle without held-out claims (AGENTS.md section 5)
W="ingest_outputs/explain_local/work_$RUN_ID"               # facts, snapshots, drivers, the earlier file
R="ingest_outputs/explain_local/$RUN_ID"                    # the run directory (inputs.jsonl, explanations.jsonl, check.json, ...)
EVID="docs/evidence/ms5/gke/explanations_${LABEL_RUN}_${RUN_ID}.md"

log() { echo "$(date -u +%FT%TZ) $*"; }
die() { echo "explain_refresh.sh: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 is not installed"; }
[ -d src/explain ] || die "run from the repo root"
mkdir -p "$W" "$R"

serving_sha() { gcloud storage cat "$B/models/$SERVING_RUN/manifest.json" | shasum -a 256 | cut -d' ' -f1; }
processed_run() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["processed_run"])' "$IN/labels/manifest.json"; }

cmd_fetch() {
  need gcloud; need uv
  gcloud storage ls "$B/labels/$LABEL_RUN/" >/dev/null || die "no read access to $B: gcloud auth login (and application-default login)"
  local sman; sman="$(serving_sha)"; echo "$sman" > "$W/serving_manifest.sha256"
  log "serving bundle without held-out claims -> $NOHO (downloads labels, records and serving tables into $IN)"
  INCLUDE_HELDOUT=0 API_BUNDLE="$NOHO" LABEL_RUN="$LABEL_RUN" SERVING_RUN="$SERVING_RUN" SERVING_MANIFEST_SHA256="$sman" \
    deploy/cloudrun/deploy.sh bundle
  local proc; proc="$(processed_run)"; echo "$proc" > "$W/processed_run"
  log "processed run $proc (sentences, periods, context) -> ingest_outputs/processed_gcs/$proc"
  mkdir -p "ingest_outputs/processed_gcs/$proc"
  gcloud storage cp --no-clobber "$B/processed/$proc/*" "ingest_outputs/processed_gcs/$proc/"
  if [ ! -f "ingest_outputs/predict_local/$B2P/bundle.json" ]; then
    log "B2p bundle $B2P"; mkdir -p "ingest_outputs/predict_local/$B2P"
    gcloud storage cp --no-clobber -r "$B/models/$B2P/*" "ingest_outputs/predict_local/$B2P/"
  fi
  case "$SEED_FROM" in
    gs://*) gcloud storage cp --no-clobber "$SEED_FROM" "$W/seed_from.jsonl" ;;
    *) cp "$SEED_FROM" "$W/seed_from.jsonl" ;;
  esac
  log "fetch done"
}

cmd_compute() {
  need uv; need claude
  [ -f "$W/processed_run" ] && [ -d "$NOHO" ] || die "run fetch first"
  local proc P dyn asof
  proc="$(cat "$W/processed_run")"; P="ingest_outputs/processed_gcs/$proc"
  dyn="$IN/models/$SERVING_RUN/predictions_dynamic.parquet"
  [ -f "$dyn" ] || die "$dyn is missing (fetch downloads it)"
  asof="$(uv run -q --project src/predict python -c "import pandas as pd; print(pd.read_parquet('$dyn').as_of.max())" | tail -1 | cut -c1-10)"
  log "serving as_of $asof"

  [ -s "$W/facts.jsonl" ] || { log "facts"; BUNDLE_DIR="$NOHO" uv run --project src/api python -m src.explain.facts --out "$W/facts.jsonl"; }
  if [ ! -s "$W/snapshots.parquet" ]; then
    log "B2p snapshots of the live claims as of $asof"
    uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic --labels "$IN/labels/labels.parquet" \
      --processed-dir "$P" --records "$IN/extractions/*/*.records.jsonl" --bundle "ingest_outputs/predict_local/$B2P" --as-of "$asof" \
      --threads "$THREADS" --out "$W/serve_snapshots" --snapshots-out "$W/snapshots.parquet" --snapshots-only
  fi
  if [ ! -s "$W/drivers.parquet" ]; then
    log "drivers by occlusion (about 1 h of TabPFN on CPU; do not let the machine sleep)"
    uv run --project src/predict --group research --frozen python -m src.explain.drivers --bundle "ingest_outputs/predict_local/$B2P" \
      --snapshots "$W/snapshots.parquet" --out "$W/drivers.parquet" --threads "$THREADS"
  fi
  if [ ! -s "$R/inputs.jsonl" ]; then
    log "retrieval"
    uv run --project src/explain python -m src.explain.run retrieve --config "$CONFIG" --run-dir "$R" --facts "$W/facts.jsonl" --processed-dir "$P"
  fi
  if [ ! -f "$R/.attached" ]; then
    log "attach the drivers (stops if they do not reproduce the served p within 0.02)"
    uv run --project src/explain python -m src.explain.run attach --config "$CONFIG" --run-dir "$R" --drivers "$W/drivers.parquet" --dynamic "$dyn"
    touch "$R/.attached"
  fi
  if [ ! -f "$R/seed.json" ]; then
    log "seed: carry over the earlier explanations that still hold"
    uv run --project src/explain python -m src.explain.run seed --config "$CONFIG" --run-dir "$R" --seed-from "$W/seed_from.jsonl"
  fi
  local only=(--only-source "$ONLY"); [ "$ONLY" = all ] && only=()
  if ! claude auth status 2>/dev/null | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("loggedIn") else 1)'; then
    log "the claude CLI is not signed in: run \`claude auth login\`, then this phase again (the steps before are kept)"; exit 2
  fi
  log "batch ($ONLY): LLM calls through the claude CLI; exit 2 = usage limit or signed out, rerun compute later (done claims are kept)"
  uv run --project src/explain python -m src.explain.run batch --config "$CONFIG" --run-dir "$R" --strategy "$STRATEGY" ${only[@]+"${only[@]}"}
  log "check"
  uv run --project src/explain python -m src.explain.run check --config "$CONFIG" --run-dir "$R"
  shasum -a 256 "$R/explanations.jsonl" | sed "s#  .*#  explanations.jsonl#" > "$R/explanations.sha256"
  log "compute done: $(cat "$R/explanations.sha256")"
}

cmd_publish() {
  need gcloud
  [ -s "$R/check.json" ] && [ -s "$R/explanations.sha256" ] || die "run compute first"
  python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); sys.exit(1 if s["errors"] else 0)' "$R/check.json" || die "check.json has errors"
  if gcloud storage ls "$B/explanations/$RUN_ID/" >/dev/null 2>&1; then die "$B/explanations/$RUN_ID/ exists: publish under a new RUN_ID"; fi
  log "publishing create-only to $B/explanations/$RUN_ID/"
  for f in explanations.jsonl explanations.sha256 check.json inputs.json seed.json; do
    gcloud storage cp --no-clobber "$R/$f" "$B/explanations/$RUN_ID/$f"
  done
  log "publish done"
}

cmd_deploy() {
  need gcloud; need kubectl; need docker
  [ -s "$R/explanations.sha256" ] || die "run compute and publish first"
  gcloud storage ls "$B/explanations/$RUN_ID/explanations.jsonl" >/dev/null || die "publish first"
  local sha sman live full img
  sha="$(cut -d' ' -f1 "$R/explanations.sha256")"; sman="$(serving_sha)"
  deploy/gke/gke.sh credentials
  live="$(kubectl -n claimledger get deploy api -o jsonpath='{.spec.template.spec.containers[0].image}' | sed 's#.*:##')"
  git fetch -q origin
  full="$(git rev-parse --verify -q "${live%-dirty}^{commit}")" || die "the live code tag $live is not a commit here (git fetch)"
  log "the cluster runs code $live; the data redeploy keeps it"
  log "serving bundle with the explanations -> out/api_bundle"
  LABEL_RUN="$LABEL_RUN" SERVING_RUN="$SERVING_RUN" SERVING_MANIFEST_SHA256="$sman" \
    EXPLANATIONS="$B/explanations/$RUN_ID/explanations.jsonl" EXPLANATIONS_SHA256="$sha" deploy/cloudrun/deploy.sh bundle
  uv run --project src/api python scripts/explanation_coverage.py out/api_bundle --out "$EVID"
  img="$(GIT_COMMIT="$full" deploy/gke/gke.sh build-bundle | sed -n 's/^building //p' | tail -1)"
  [ -n "$img" ] || die "build-bundle printed no image"
  GIT_COMMIT="$full" deploy/gke/gke.sh push-bundle
  GIT_COMMIT="$full" BUNDLE_IMAGE="$img" deploy/gke/gke.sh apply
  GIT_COMMIT="$full" deploy/gke/gke.sh smoke | tee "docs/evidence/ms5/gke/smoke_explain_${RUN_ID}.txt"
  GIT_COMMIT="$full" deploy/gke/gke.sh status > "docs/evidence/ms5/gke/status_explain_${RUN_ID}.txt"
  log "deploy done: bundle $img on code $live; coverage in $EVID"
}

case "${1:-}" in
  fetch) cmd_fetch ;;
  compute) cmd_compute ;;
  publish) cmd_publish ;;
  deploy) cmd_deploy ;;
  all) cmd_fetch; cmd_compute; cmd_publish; cmd_deploy ;;
  *) sed -n '2,17p' "$0"; exit 2 ;;
esac
