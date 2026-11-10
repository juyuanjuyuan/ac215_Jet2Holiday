#!/usr/bin/env bash
# Build, push and submit the M3-03 training image as a Vertex AI custom job (CPU only, ADR-0026). Runbook: deploy/vertex/README.md.
# Run from the repo root:
#   deploy/vertex/train.sh check            read-only: login, project, Vertex AI API, repository, label store, existing model runs
#   deploy/vertex/train.sh build            build the linux/amd64 training image locally (src/predict/Dockerfile.train)
#   deploy/vertex/train.sh push             [SIDE EFFECT] push it to Artifact Registry (storage counts toward the ADR-0026 USD 10 cap)
#   deploy/vertex/train.sh submit           [SIDE EFFECT] one Vertex AI custom job: Vertex spend, and a create-only write to
#                                           gs://claimledger/models/<RUN_ID>/ (the job refuses an existing output directory)
#   deploy/vertex/train.sh pipeline-compile compile the Vertex AI pipeline (KFP) for this image to out/vertex/pipeline.json, offline
#   deploy/vertex/train.sh pipeline-submit  [SIDE EFFECT] one Vertex AI pipeline run: prepare -> train -> evaluate -> export, Vertex
#                                           spend, create-only writes under gs://claimledger/runs/vertex_pipelines/ and models/<RUN_ID>/
#   deploy/vertex/train.sh status <job>     read-only: state, start and end time of a job (full resource name or numeric id)
#   deploy/vertex/train.sh sync <RUN_ID>    read-only on GCS: download the run's offline W&B directory and upload it with `wandb sync`
# Every push and submit is confirmed by the M3-03 owner first (ADR-0026). The W&B key never leaves the operator's machine: the job logs
# W&B offline into its output directory and `sync` uploads it from here. Nothing here deletes anything.
set -euo pipefail

PROJECT="${PROJECT:-ac215-508218}"
REGION="${REGION:-us-central1}"
REPO="${REPO:-claimledger}"
BUCKET="${BUCKET:-claimledger}"
LABEL_RUN="${LABEL_RUN:-labels_20261106_r1}"
# The M3-04 predictor's other inputs (data_versions.yaml): the label store's processed run and the extraction record files (a glob over
# ext_doc_v1, ext_doc_v1_d25 and ext_doc_v1_d25b; 11 files). Without them the image would train the placeholder model.
PROCESSED_RUN="${PROCESSED_RUN:-proc_20261104_r1}"
RECORDS="${RECORDS:-/gcs/${BUCKET}/extractions/ext_doc_v1*/shard_*/shard_*.records.jsonl}"
MACHINE="${MACHINE:-n1-standard-4}"          # CPU only (ADR-0026)
TIMEOUT="${TIMEOUT:-1800s}"                  # 30-minute maximum run time (ADR-0026)
SEED="${SEED:-20261017}"
# Job identity (M3-03.3): the project's existing Compute Engine default service account. The bucket grants objects only through the
# project's owner/editor/viewer roles (legacy bucket roles), which the Vertex AI custom code service agent does not hold; this account is
# a project editor already. No new account, no new role, no key file. A dedicated least-privilege account is the project owner's call.
JOB_SA="${JOB_SA:-663206877183-compute@developer.gserviceaccount.com}"
WANDB_ENTITY="${WANDB_ENTITY:-emilyliu-harvard-university}"
WANDB_PROJECT="${WANDB_PROJECT:-claimledger}"

# The image is named after the last commit that changed what goes into it, so docs-only commits (work log lines) do not change the tag.
IMAGE_INPUTS=(src/predict src/resolve src/process)
COMMIT="$(git log -1 --format=%H -- "${IMAGE_INPUTS[@]}")"
TAG="${TAG:-${COMMIT:0:12}}"
if ! git diff --quiet HEAD -- "${IMAGE_INPUTS[@]}"; then
  TAG="${TAG}-dirty"
fi
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/predict-train:${TAG}"
RUN_ID="${RUN_ID:-train_$(date -u +%Y%m%d_%H%M%S)_${TAG}}"

die() { echo "train.sh: $*" >&2; exit 1; }
need_image() {   # never submit a job whose image is not in the registry (it would fail at pull time)
  gcloud artifacts docker images describe "$IMAGE" --format='value(image_summary.digest)' >/dev/null 2>&1 \
    || die "$IMAGE is not in Artifact Registry: run build and push first"
}

case "${1:-}" in
  check)
    gcloud auth list --filter=status:ACTIVE --format='value(account)'
    gcloud config get-value project
    gcloud services list --enabled --project "$PROJECT" --filter='config.name:aiplatform.googleapis.com' --format='value(config.name)'
    gcloud artifacts repositories describe "$REPO" --location "$REGION" --project "$PROJECT" --format='value(name,format)'
    gcloud storage ls -l "gs://${BUCKET}/labels/${LABEL_RUN}/labels.parquet"
    gcloud storage ls "gs://${BUCKET}/models/" 2>/dev/null || echo "models/: empty"
    gcloud iam service-accounts describe "$JOB_SA" --project "$PROJECT" --format='value(email,disabled)'
    echo "image would be: $IMAGE"
    ;;
  build)
    docker build --platform linux/amd64 -f src/predict/Dockerfile.train --build-arg GIT_COMMIT="$COMMIT" -t "$IMAGE" .
    echo "built $IMAGE"
    ;;
  push)
    [[ "$TAG" != *-dirty ]] || die "uncommitted changes under src/: commit first, a pushed image must match a commit"
    gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
    docker push "$IMAGE"
    ;;
  submit)
    [[ "$TAG" != *-dirty ]] || die "uncommitted changes under src/: commit first"
    need_image
    cfg="$(mktemp -t vertex_job).yaml"
    cat > "$cfg" <<EOF
workerPoolSpecs:
  - machineSpec:
      machineType: ${MACHINE}
    replicaCount: 1
    containerSpec:
      imageUri: ${IMAGE}
      args:
        - --labels=/gcs/${BUCKET}/labels/${LABEL_RUN}/labels.parquet
        - --out=/gcs/${BUCKET}/models/${RUN_ID}
        - --run-id=${RUN_ID}
        - --seed=${SEED}
        - --artifact-uri=gs://${BUCKET}/models/${RUN_ID}
        - --processed-dir=/gcs/${BUCKET}/processed/${PROCESSED_RUN}
        - --records=${RECORDS}
      env:
        - name: WANDB_MODE
          value: offline
        - name: WANDB_ENTITY
          value: ${WANDB_ENTITY}
        - name: WANDB_PROJECT
          value: ${WANDB_PROJECT}
serviceAccount: ${JOB_SA}
scheduling:
  timeout: ${TIMEOUT}
EOF
    echo "--- job config ($cfg)"; cat "$cfg"
    gcloud ai custom-jobs create --project "$PROJECT" --region "$REGION" \
      --display-name "claimledger-${RUN_ID}" --labels "task=m3-03,model=m3-04-v0" --config "$cfg"
    echo "RUN_ID=${RUN_ID}  output gs://${BUCKET}/models/${RUN_ID}/"
    ;;
  pipeline-compile)
    mkdir -p out/vertex
    uv run --project deploy/vertex/pipeline python deploy/vertex/pipeline/pipeline.py compile --image "$IMAGE" --out out/vertex/pipeline.json \
      --bucket "$BUCKET"
    ;;
  pipeline-submit)
    [[ "$TAG" != *-dirty ]] || die "uncommitted changes under src/: commit first"
    need_image
    [[ "$TIMEOUT" == 1800s ]] || die "TIMEOUT applies to the custom job only; pipeline steps stop after 1800 s (pipeline.py STEP_TIMEOUT)"
    RUN_ID="${RUN_ID/#train_/pipe_}"
    uv run --project deploy/vertex/pipeline python deploy/vertex/pipeline/pipeline.py submit --image "$IMAGE" --run-id "$RUN_ID" \
      --labels "/gcs/${BUCKET}/labels/${LABEL_RUN}/labels.parquet" --seed "$SEED" \
      --processed-dir "/gcs/${BUCKET}/processed/${PROCESSED_RUN}" --records "$RECORDS" \
      --project "$PROJECT" --region "$REGION" --bucket "$BUCKET" --service-account "$JOB_SA"
    ;;
  status)
    [[ -n "${2:-}" ]] || die "usage: train.sh status <job>"
    gcloud ai custom-jobs describe "$2" --project "$PROJECT" --region "$REGION" \
      --format='yaml(displayName,state,createTime,startTime,endTime,error,jobSpec.workerPoolSpecs[0].machineSpec)'
    ;;
  sync)
    [[ -n "${2:-}" ]] || die "usage: train.sh sync <RUN_ID>"
    dest="ingest_outputs/scratch/vertex_runs/$2"
    mkdir -p "$dest"
    gcloud storage cp -r "gs://${BUCKET}/models/$2/*" "$dest/"
    WANDB_ENTITY="$WANDB_ENTITY" WANDB_PROJECT="$WANDB_PROJECT" \
      uv run --project src/predict wandb sync "$dest"/wandb/offline-run-*
    ;;
  *)
    sed -n '2,15p' "$0"; exit 64 ;;
esac
