#!/usr/bin/env bash
# Build, push, deploy, roll back and inspect the Claim Ledger API on Cloud Run (M3-05.3, runbook: deploy/cloudrun/README.md).
# Run from the repo root:
#   deploy/cloudrun/deploy.sh check                 read-only: login, project, APIs, bucket region, repo, service account, service
#   deploy/cloudrun/deploy.sh setup                 [SIDE EFFECT] only what is missing: enable the Run and Artifact Registry APIs, create
#                                                   the repo and the runtime service account (no roles); always: let docker push to the repo
#   deploy/cloudrun/deploy.sh bundle                read-only on GCS: fetch the label store LABEL_RUN and its inputs, then build the
#                                                   serving bundle out/api_bundle (src/api/bundle.py; held-out claims included while
#                                                   INCLUDE_HELDOUT=1, ADR-0025; the read is logged to ingest_outputs/heldout_access.jsonl;
#                                                   with SERVING_RUN set, the prediction tables of models/SERVING_RUN/; or PREDICT_RUN's;
#                                                   with EXPLANATIONS set, M4-10's cached LLM explanations, M4-05.9;
#                                                   with SERVING_RUN, the probabilities earlier serving runs published, PUBLISHED_RUNS)
#   deploy/cloudrun/deploy.sh build                 build the linux/amd64 image locally (bakes in out/api_bundle: run bundle first)
#   deploy/cloudrun/deploy.sh push                  [SIDE EFFECT] push the image to Artifact Registry
#   deploy/cloudrun/deploy.sh deploy                [SIDE EFFECT] deploy it as a new revision and send all traffic to it
#   deploy/cloudrun/deploy.sh all                   build, push, deploy, then the smoke test (it waits until this commit answers)
#   deploy/cloudrun/deploy.sh url | revisions       read-only
#   deploy/cloudrun/deploy.sh rollback <revision>   [SIDE EFFECT] send all traffic to that revision (pinned)
#   deploy/cloudrun/deploy.sh latest                [SIDE EFFECT] send all traffic to the newest revision and follow later deploys
#   CANDIDATE_TAG=<tag> deploy/cloudrun/deploy.sh candidate   [SIDE EFFECT] deploy a revision with no traffic, print its tag URL (M5-04.9)
#   CANDIDATE_TAG=<tag> deploy/cloudrun/deploy.sh promote     [SIDE EFFECT] send all traffic to that revision (M5-04.9)
#   deploy/cloudrun/deploy.sh logs [n] | errors [n] read-only: the last n request lines / warning-or-error lines from Cloud Logging
# Settings come from the environment (defaults below). Nothing here deletes anything; deleting the service is a human's call.
set -euo pipefail

PROJECT="${PROJECT:-ac215-508218}"
REGION="${REGION:-us-central1}"
REPO="${REPO:-claimledger}"                # Artifact Registry repository (Docker format)
SERVICE="${SERVICE:-claimledger-api}"
SA_NAME="${SA_NAME:-claimledger-api}"      # runtime identity with no roles: the image carries its data, it reads no GCP resource
AUTH="${AUTH:-public}"                     # public: anyone may call the read-only API (D11 default) | iam: only granted principals
MIN_INSTANCES="${MIN_INSTANCES:-0}"        # 0 = no cost while idle; 1 only for demo days (cold starts), then back to 0
MAX_INSTANCES="${MAX_INSTANCES:-2}"        # caps cost and load on a public URL
MEMORY="${MEMORY:-1Gi}"                    # 2026-12-08, 24 workers: at most 0.38 of 1 GiB (docs/evidence/ms5/cloudrun_memory/)
LABEL_RUN="${LABEL_RUN:-labels_20261106_r1}"   # the label store the image serves (M3-05.2; data_versions.yaml layer labels)
PREDICT_RUN="${PREDICT_RUN:-}"                  # the M3-04 predictions run under gs://claimledger/models/ (empty: no model, model_version baseline)
PREDICTIONS_SHA256="${PREDICTIONS_SHA256:-}"    # the sha256 its owner published for predictions.parquet (required with PREDICT_RUN; checked by the builder)
SERVING_RUN="${SERVING_RUN:-}"                  # instead of PREDICT_RUN: the serving tables under gs://claimledger/models/ (serving_<date>_r<N>:
                                                # A0's predictions, B2p's dynamic probability, M4-15's families; docs/runbooks/serving-predictions.md;
                                                # since M4-11.6 also the analyst and combined probabilities, when the run has them)
SERVING_MANIFEST_SHA256="${SERVING_MANIFEST_SHA256:-}"   # the sha256 of its manifest.json (required with SERVING_RUN; data_versions.yaml layer serving)
PUBLISHED_RUNS="${PUBLISHED_RUNS-auto}"         # contract 1.5.0 (ADR-0051): earlier serving runs whose published dynamic probabilities the claim
                                                # page charts; auto: every gs://claimledger/models/serving_* run sorting before SERVING_RUN;
                                                # or run ids separated by spaces; empty: none (dynamic.published is [])
API_BUNDLE="${API_BUNDLE:-out/api_bundle}"     # the serving bundle baked into the image (git-ignored; rebuilt from GCS by `bundle`)
BUNDLE_INPUTS="ingest_outputs/scratch/api_bundle_inputs/${LABEL_RUN}"   # git-ignored and docker-ignored download folder
INCLUDE_HELDOUT="${INCLUDE_HELDOUT:-1}"        # 1: the API shows the held-out claims, predictions withheld (ADR-0025); 0: not served
WEB_EVIDENCE="${WEB_EVIDENCE-docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv.gz}"   # contract 1.4.0: M4-13's committed web
                                                # evidence (retrieval time and hash of each web page a verdict cites); empty: none
EXPLANATIONS="${EXPLANATIONS:-}"                # M4-05.9: M4-10's cached LLM explanations (explanations.jsonl), a local path or a
                                                # gs://claimledger/... URI (read-only copy); empty: the API serves the template only
EXPLANATIONS_SHA256="${EXPLANATIONS_SHA256:-}"  # its published sha256 (required with EXPLANATIONS)

if [ -n "${GIT_COMMIT:-}" ]; then            # M5-04.9: the weekly refresh image has no .git; its build arg names the commit
  COMMIT="$GIT_COMMIT"; TAG="${TAG:-${GIT_COMMIT:0:12}}"
else
  COMMIT="$(git rev-parse HEAD)"
  TAG="${TAG:-$(git rev-parse --short=12 HEAD)}"
  if ! git diff --quiet HEAD -- src/api docs/api deploy data/sample; then
    TAG="${TAG}-dirty"
  fi
fi
CANDIDATE_TAG="${CANDIDATE_TAG:-}"             # M5-04.9: `candidate` deploys a revision with no traffic under this tag; `promote` moves traffic
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/api:${TAG}"
LOCAL_IMAGE="claimledger-api-cloudrun:local"
SA_EMAIL="${SA_NAME}@${PROJECT}.iam.gserviceaccount.com"

die() { echo "deploy.sh: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 is not installed (see deploy/cloudrun/README.md, Prerequisites)"; }
logged_in() {
  gcloud auth print-access-token >/dev/null 2>&1 \
    || die "gcloud is not logged in, or the login expired: run 'gcloud auth login' yourself, then retry (AGENTS.md section 3)"
}
say() { printf '%-28s %s\n' "$1" "$2"; }

data_version_line() {
  # the bundle's line (docs/data-versioning.md section 6): label run and hash, processed run, extraction runs, bundle hash
  python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["data_version"])' "$API_BUNDLE/bundle.json"
}

manifest_get() {
  # manifest_get <manifest.json> <key>...: one value of a serving manifest (empty when a key is missing)
  python3 -c 'import json,sys
v = json.load(open(sys.argv[1]))
for k in sys.argv[2:]:
    v = v.get(k, "") if isinstance(v, dict) else ""
print(v)' "$@"
}

cmd_check() {
  need gcloud; need docker; logged_in
  say "account" "$(gcloud config get-value account 2>/dev/null)"
  say "project" "$(gcloud projects describe "$PROJECT" --format='value(projectId,projectNumber)' 2>&1 | tr '\t' ' ')"
  say "region" "$REGION"
  local apis
  apis="$(gcloud services list --enabled --project "$PROJECT" --format='value(config.name)' 2>/dev/null \
          | grep -E '^(run|artifactregistry)\.googleapis\.com$' | tr '\n' ' ' || true)"
  say "enabled APIs (need both)" "${apis:-none of run, artifactregistry}"
  say "bucket region" "$(gcloud storage buckets describe gs://claimledger --format='value(location)' 2>&1 | tail -1)"
  if gcloud artifacts repositories describe "$REPO" --location "$REGION" --project "$PROJECT" >/dev/null 2>&1; then
    say "artifact repo" "exists: ${REGION}-docker.pkg.dev/${PROJECT}/${REPO}"
  else
    say "artifact repo" "missing (setup creates it)"
  fi
  if gcloud iam service-accounts describe "$SA_EMAIL" --project "$PROJECT" >/dev/null 2>&1; then
    say "service account" "exists: $SA_EMAIL"
  else
    say "service account" "missing (setup creates it)"
  fi
  local url
  url="$(gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" --format='value(status.url)' 2>/dev/null || true)"
  say "service" "${url:-not deployed yet}"
  say "image this commit gives" "$IMAGE"
}

cmd_setup() {
  need gcloud; need docker; logged_in
  local enabled
  enabled="$(gcloud services list --enabled --project "$PROJECT" --format='value(config.name)' 2>/dev/null \
             | grep -cE '^(run|artifactregistry)\.googleapis\.com$' || true)"
  if [ "$enabled" = 2 ]; then
    echo "run.googleapis.com and artifactregistry.googleapis.com are already enabled in $PROJECT"
  else
    echo "[SIDE EFFECT] enabling run.googleapis.com and artifactregistry.googleapis.com in $PROJECT"
    gcloud services enable run.googleapis.com artifactregistry.googleapis.com --project "$PROJECT"
  fi
  if ! gcloud artifacts repositories describe "$REPO" --location "$REGION" --project "$PROJECT" >/dev/null 2>&1; then
    echo "[SIDE EFFECT] creating Artifact Registry repository $REPO in $REGION"
    gcloud artifacts repositories create "$REPO" --repository-format=docker --location "$REGION" --project "$PROJECT" \
      --description="Claim Ledger images (M3-05)"
  fi
  if ! gcloud iam service-accounts describe "$SA_EMAIL" --project "$PROJECT" >/dev/null 2>&1; then
    echo "[SIDE EFFECT] creating service account $SA_EMAIL (no roles granted)"
    gcloud iam service-accounts create "$SA_NAME" --project "$PROJECT" --display-name="Claim Ledger API (Cloud Run runtime, no roles)"
  fi
  echo "local change: letting docker push to ${REGION}-docker.pkg.dev with your gcloud login (~/.docker/config.json)"
  gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
}

cmd_bundle() {
  # fail fast, before any download: the image must hold exactly the published prediction objects
  [ -z "$PREDICT_RUN" ] || [ -n "$PREDICTIONS_SHA256" ] \
    || die "PREDICT_RUN needs PREDICTIONS_SHA256: the sha256 of predictions.parquet in gs://claimledger/models/${PREDICT_RUN}/manifest.json"
  [ -z "$SERVING_RUN" ] || [ -z "$PREDICT_RUN" ] || die "set SERVING_RUN or PREDICT_RUN, not both (a serving run has its own predictions.parquet)"
  [ -z "$SERVING_RUN" ] || [ -n "$SERVING_MANIFEST_SHA256" ] \
    || die "SERVING_RUN needs SERVING_MANIFEST_SHA256: the sha256 of gs://claimledger/models/${SERVING_RUN}/manifest.json (data_versions.yaml layer serving)"
  need gcloud; need uv; need python3; logged_in
  local in="$BUNDLE_INPUTS" proc
  local sdir="$in/models/$SERVING_RUN" man="$in/models/$SERVING_RUN/manifest.json" got t sha
  mkdir -p "$in/labels" "$in/processed"
  if [ -n "$SERVING_RUN" ]; then
    # before the large downloads: the manifest must have the pinned hash and score LABEL_RUN; it gives every table's sha256 (checked
    # by the builder) and A0's model version
    mkdir -p "$sdir"
    echo "reading gs://claimledger/models/${SERVING_RUN}/manifest.json (read-only)"
    gcloud storage cp --no-clobber "gs://claimledger/models/${SERVING_RUN}/manifest.json" "$sdir/"
    got="$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$man")"
    [ "$got" = "$SERVING_MANIFEST_SHA256" ] \
      || die "$man has sha256 $got, not SERVING_MANIFEST_SHA256 ($SERVING_MANIFEST_SHA256); delete a stale local copy and retry"
    [ "$(manifest_get "$man" label_run_id)" = "$LABEL_RUN" ] \
      || die "the serving tables score $(manifest_get "$man" label_run_id), but LABEL_RUN is $LABEL_RUN"
    [ -n "$(manifest_get "$man" files predictions.parquet sha256)" ] || die "$man lists no predictions.parquet"
  fi
  echo "reading gs://claimledger/labels/${LABEL_RUN}/ and the inputs its manifest names into $in (read-only, about 380 MB; kept files are not fetched again)"
  gcloud storage cp --no-clobber "gs://claimledger/labels/${LABEL_RUN}/labels.parquet" "gs://claimledger/labels/${LABEL_RUN}/manifest.json" "$in/labels/"
  proc="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["processed_run"])' "$in/labels/manifest.json")"
  gcloud storage cp --no-clobber "gs://claimledger/processed/${proc}/dim_company.parquet" "gs://claimledger/processed/${proc}/filings.parquet" "$in/processed/"
  python3 -c 'import json,sys
for run, files in json.load(open(sys.argv[1]))["extraction_inputs"].items():
    for name in files: print(run, name)' "$in/labels/manifest.json" | while read -r run name; do
    mkdir -p "$in/extractions/$run"
    gcloud storage cp --no-clobber "gs://claimledger/extractions/${run}/${name%.records.jsonl}/${name}" "$in/extractions/$run/"
  done
  # the builder checks every input's sha256 against the label store manifest and stops on a mismatch
  local heldout_flag=""
  case "$INCLUDE_HELDOUT" in
    1) heldout_flag="--include-heldout"; echo "held-out claims are included (ADR-0025); the read is logged to ingest_outputs/heldout_access.jsonl" ;;
    0) echo "held-out claims are not included (INCLUDE_HELDOUT=0)" ;;
    *) die "INCLUDE_HELDOUT must be 1 or 0, not $INCLUDE_HELDOUT" ;;
  esac
  local model_flags=()
  if [ -n "$WEB_EVIDENCE" ]; then
    [ -f "$WEB_EVIDENCE" ] || die "WEB_EVIDENCE=$WEB_EVIDENCE is not a file (set WEB_EVIDENCE= to build without web evidence)"
    echo "web evidence: $WEB_EVIDENCE (committed, M4-13)"; model_flags+=(--web-evidence "$WEB_EVIDENCE")
  else
    echo "no WEB_EVIDENCE: web-sourced verdicts carry no retrieval time or hash"
  fi
  if [ -n "$EXPLANATIONS" ]; then
    [ -n "$EXPLANATIONS_SHA256" ] || die "EXPLANATIONS needs EXPLANATIONS_SHA256 (the sha256 M4-10 published for the file)"
    local expl="$EXPLANATIONS"
    case "$EXPLANATIONS" in
      gs://*) mkdir -p "$in/explanations"; echo "reading $EXPLANATIONS (read-only)"
              gcloud storage cp --no-clobber "$EXPLANATIONS" "$in/explanations/"; expl="$in/explanations/$(basename "$EXPLANATIONS")" ;;
    esac
    [ -f "$expl" ] || die "EXPLANATIONS=$EXPLANATIONS is not a file"
    echo "explanations: $EXPLANATIONS (M4-10; served only while the probability shown is the one explained)"
    model_flags+=(--explanations "$expl" --explanations-sha256 "$EXPLANATIONS_SHA256")
  else
    echo "no EXPLANATIONS: the API serves the template explanation"
  fi
  if [ -n "$SERVING_RUN" ]; then
    echo "reading the prediction tables of gs://claimledger/models/${SERVING_RUN}/ (read-only)"
    # M4-11.6: predictions_analyst and predictions_combined map to --analyst and --combined like the dynamic table
    for t in predictions predictions_dynamic predictions_analyst predictions_combined predictions_families; do
      sha="$(manifest_get "$man" files "$t.parquet" sha256)"
      [ -n "$sha" ] || { echo "no $t.parquet in $SERVING_RUN: the bundle has no ${t#predictions_} block"; continue; }
      gcloud storage cp --no-clobber "gs://claimledger/models/${SERVING_RUN}/$t.parquet" "$sdir/"
      case "$t" in
        predictions) model_flags+=(--predictions "$sdir/$t.parquet" --predictions-sha256 "$sha"
                                   --model-version "$(manifest_get "$man" tables predictions.parquet model_version)") ;;
        *) model_flags+=("--${t#predictions_}" "$sdir/$t.parquet" "--${t#predictions_}-sha256" "$sha") ;;
      esac
    done
  elif [ -n "$PREDICT_RUN" ]; then
    mkdir -p "$in/models/$PREDICT_RUN"
    echo "reading gs://claimledger/models/${PREDICT_RUN}/predictions.parquet and run.json (read-only)"
    gcloud storage cp --no-clobber "gs://claimledger/models/${PREDICT_RUN}/predictions.parquet" "gs://claimledger/models/${PREDICT_RUN}/run.json" \
      "$in/models/$PREDICT_RUN/"
    model_flags=(--predictions "$in/models/$PREDICT_RUN/predictions.parquet" --model-version "m3-04-v0:${PREDICT_RUN}"
                 --predictions-sha256 "$PREDICTIONS_SHA256")
  else
    echo "no SERVING_RUN or PREDICT_RUN: the bundle has no M3-04 predictions and the API reports model_version baseline"
  fi
  if [ -n "$SERVING_RUN" ] && [ -n "$PUBLISHED_RUNS" ] && [ -n "$(manifest_get "$man" files predictions_dynamic.parquet sha256)" ]; then
    local runs r pdirs=()
    if [ "$PUBLISHED_RUNS" = auto ]; then
      # serving_<date>_r<N> sorts by date, then N as a number; keep the runs before SERVING_RUN
      runs="$(gcloud storage ls gs://claimledger/models/ | sed -n 's#^gs://claimledger/models/\(serving_[0-9]\{8\}_r[0-9][0-9]*\)/$#\1#p' \
              | python3 -c 'import re,sys
key = lambda r: (r.split("_")[1], int(r.split("_r")[-1]))
cur = key(sys.argv[1])
print(" ".join(r for r in sorted(set(sys.stdin.read().split()), key=key) if key(r) < cur))' "$SERVING_RUN")"
    else
      runs="$PUBLISHED_RUNS"
    fi
    echo "published probabilities of the earlier serving runs (ADR-0051, read-only): ${runs:-none}"
    for r in $runs; do
      [ "$r" != "$SERVING_RUN" ] || die "PUBLISHED_RUNS lists SERVING_RUN ($r): its probability is the current one"
      mkdir -p "$in/models/$r"
      gcloud storage cp --no-clobber "gs://claimledger/models/$r/manifest.json" "$in/models/$r/"
      [ -n "$(manifest_get "$in/models/$r/manifest.json" files predictions_dynamic.parquet sha256)" ] \
        || { echo "  $r has no predictions_dynamic.parquet: skipped"; continue; }
      gcloud storage cp --no-clobber "gs://claimledger/models/$r/predictions_dynamic.parquet" "$in/models/$r/"
      pdirs+=("$in/models/$r")      # the builder checks each table against its manifest's sha256
    done
    [ ${#pdirs[@]} -eq 0 ] || model_flags+=(--published "${pdirs[@]}")
  fi
  uv run --project src/api python -m src.api.bundle --labels "$in/labels/labels.parquet" --label-manifest "$in/labels/manifest.json" \
    --processed "$in/processed" --records "$in"/extractions/*/*.records.jsonl --out "$API_BUNDLE" $heldout_flag ${model_flags[@]+"${model_flags[@]}"}
}

cmd_build() {
  need docker; need python3
  [ -f "$API_BUNDLE/bundle.json" ] && [ -f "$API_BUNDLE/claims.parquet" ] \
    || die "no serving bundle in $API_BUNDLE: run 'deploy/cloudrun/deploy.sh bundle' first (the image bakes it in)"
  [ "$API_BUNDLE" = out/api_bundle ] || die "the Dockerfile copies out/api_bundle; build the bundle there"
  case "$TAG" in
    *-dirty) [ "${ALLOW_DIRTY:-0}" = 1 ] \
               || die "uncommitted changes in src/api, docs/api, deploy or data/sample: commit first (the tag is the commit), or ALLOW_DIRTY=1 for a local test" ;;
  esac
  local dv; dv="$(data_version_line)"
  echo "building $IMAGE (linux/amd64) with: $dv"
  docker buildx build --platform linux/amd64 -f deploy/cloudrun/Dockerfile \
    --build-arg GIT_COMMIT="$COMMIT" --build-arg DATA_VERSION_API="$dv" \
    -t "$IMAGE" -t "$LOCAL_IMAGE" --load .
}

cmd_push() {
  need docker; need gcloud; logged_in
  case "$TAG" in *-dirty) die "refusing to push a -dirty image: commit first" ;; esac
  docker image inspect "$IMAGE" >/dev/null 2>&1 || die "no local image $IMAGE: run 'deploy/cloudrun/deploy.sh build' first"
  echo "[SIDE EFFECT] pushing $IMAGE"
  docker push "$IMAGE"
}

cmd_deploy() {
  need gcloud; logged_in
  local auth_flag
  case "$AUTH" in
    public) auth_flag="--allow-unauthenticated" ;;
    iam) auth_flag="--no-allow-unauthenticated" ;;
    *) die "AUTH must be public or iam, not $AUTH" ;;
  esac
  echo "[SIDE EFFECT] deploying $IMAGE as service $SERVICE in $REGION ($AUTH, min $MIN_INSTANCES, max $MAX_INSTANCES instances)"
  gcloud run deploy "$SERVICE" --project "$PROJECT" --region "$REGION" --image "$IMAGE" \
    --port 8080 --cpu 1 --memory "$MEMORY" --concurrency 20 --timeout 30 \
    --min-instances "$MIN_INSTANCES" --max-instances "$MAX_INSTANCES" \
    --service-account "$SA_EMAIL" \
    --set-env-vars "GOOGLE_CLOUD_PROJECT=${PROJECT}" \
    --labels "app=claimledger,component=api,commit=${TAG}" \
    "$auth_flag" --quiet
  # a rollback pins traffic to one revision, and then gcloud run deploy above names the pinned (old) revision as serving 100%;
  # a deploy is meant to serve the new one, so route all traffic to the latest again (the Traffic block printed here is what counts)
  gcloud run services update-traffic "$SERVICE" --project "$PROJECT" --region "$REGION" --to-latest --quiet
  cmd_url
}

cmd_candidate() {
  # M5-04.9: a revision that takes no traffic, reachable at its tag URL for the smoke test; the serving revision keeps all traffic
  need gcloud; logged_in
  [ -n "$CANDIDATE_TAG" ] || die "candidate needs CANDIDATE_TAG (letters, digits and dashes)"
  echo "[SIDE EFFECT] deploying $IMAGE as a candidate revision of $SERVICE with no traffic (tag $CANDIDATE_TAG)"
  gcloud run deploy "$SERVICE" --project "$PROJECT" --region "$REGION" --image "$IMAGE" \
    --port 8080 --cpu 1 --memory "$MEMORY" --concurrency 20 --timeout 30 \
    --min-instances "$MIN_INSTANCES" --max-instances "$MAX_INSTANCES" \
    --service-account "$SA_EMAIL" \
    --set-env-vars "GOOGLE_CLOUD_PROJECT=${PROJECT}" \
    --labels "app=claimledger,component=api,commit=${TAG}" \
    --no-traffic --tag "$CANDIDATE_TAG" --quiet           # the service's public access covers every revision (no IAM change)
  gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" \
    --format="value(status.traffic[].url)" | tr ';' '\n' | grep -- "//${CANDIDATE_TAG}---" | head -1
}

cmd_promote() {
  need gcloud; logged_in
  [ -n "$CANDIDATE_TAG" ] || die "promote needs CANDIDATE_TAG"
  echo "[SIDE EFFECT] sending 100% of traffic of $SERVICE to the revision tagged $CANDIDATE_TAG"
  gcloud run services update-traffic "$SERVICE" --project "$PROJECT" --region "$REGION" --to-tags "${CANDIDATE_TAG}=100" --quiet
}

cmd_latest() {
  need gcloud; logged_in
  echo "[SIDE EFFECT] sending 100% of traffic of $SERVICE to its newest revision (later deploys get the traffic too)"
  gcloud run services update-traffic "$SERVICE" --project "$PROJECT" --region "$REGION" --to-latest --quiet
}

cmd_url() {
  need gcloud; logged_in
  gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" --format='value(status.url)'
}

cmd_revisions() {
  need gcloud; logged_in
  gcloud run revisions list --service "$SERVICE" --region "$REGION" --project "$PROJECT" \
    --format='table(metadata.name, metadata.labels.commit:label=COMMIT, metadata.creationTimestamp:label=CREATED)'
  echo
  echo "traffic:"
  gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" --flatten=status.traffic \
    --format='table(status.traffic.revisionName:label=REVISION, status.traffic.percent:label=PERCENT, status.traffic.latestRevision:label=LATEST)'
}

cmd_rollback() {
  local rev="${1:-}"
  [ -n "$rev" ] || die "usage: deploy/cloudrun/deploy.sh rollback <revision>  (names: deploy/cloudrun/deploy.sh revisions)"
  need gcloud; logged_in
  echo "[SIDE EFFECT] sending 100% of traffic of $SERVICE to $rev"
  gcloud run services update-traffic "$SERVICE" --project "$PROJECT" --region "$REGION" --to-revisions "${rev}=100" --quiet
}

cmd_logs() {
  need gcloud; logged_in
  gcloud logging read \
    "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${SERVICE}\" AND jsonPayload.message=\"request\" ${2:-}" \
    --project "$PROJECT" --limit "${1:-20}" --freshness 7d \
    --format='table(timestamp, resource.labels.revision_name:label=REVISION, severity, jsonPayload.status, jsonPayload.method, jsonPayload.route, jsonPayload.latency_ms, jsonPayload.request_id)'
}

case "${1:-}" in
  check) cmd_check ;;
  setup) cmd_setup ;;
  bundle) cmd_bundle ;;
  build) cmd_build ;;
  push) cmd_push ;;
  deploy) cmd_deploy ;;
  all) cmd_build; cmd_push; cmd_deploy; python3 scripts/smoke_cloudrun.py "$(cmd_url)" --expect-commit "$COMMIT" ;;
  url) cmd_url ;;
  revisions) cmd_revisions ;;
  rollback) cmd_rollback "${2:-}" ;;
  latest) cmd_latest ;;
  candidate) cmd_candidate ;;
  promote) cmd_promote ;;
  logs) cmd_logs "${2:-20}" ;;
  errors) cmd_logs "${2:-20}" 'AND severity>=WARNING' ;;
  *) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
