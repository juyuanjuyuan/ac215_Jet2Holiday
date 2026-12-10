#!/usr/bin/env bash
# Create, deploy, scale, roll back and inspect Claim Ledger on GKE (M5-01; runbook: docs/deployment.md). Run from the repo root:
#   deploy/gke/gke.sh check                 read-only: login, project, APIs, bucket region, cluster, static IP, hostname, images, identities
#   deploy/gke/gke.sh apis                  [SIDE EFFECT] enable the Kubernetes Engine, Compute Engine and IAM credentials APIs (if missing)
#   deploy/gke/gke.sh ip                    [SIDE EFFECT] reserve the global static IP claimledger-ip (if missing); print the hostname
#   deploy/gke/gke.sh cluster               [SIDE EFFECT] create the Autopilot cluster (if missing; about 10 minutes), then credentials
#   deploy/gke/gke.sh credentials           local: kubectl context for the cluster (~/.kube/config; needs gke-gcloud-auth-plugin)
#   deploy/gke/gke.sh identity              [SIDE EFFECT] Workload Identity: let the pod's service account act as claimledger-api@ (no roles)
#   deploy/gke/gke.sh deployer              [SIDE EFFECT] the GitHub Actions deploy identity for M5-02.4 (service account, roles; main only)
#   deploy/gke/gke.sh build                 build api-code:<commit> and frontend:<commit> for linux/amd64 (refuses uncommitted changes)
#   deploy/gke/gke.sh build-bundle          build api-bundle:<label run>-<hash> from out/api_bundle (deploy/cloudrun/deploy.sh bundle first)
#   deploy/gke/gke.sh push | push-bundle    [SIDE EFFECT] push those images to Artifact Registry
#   deploy/gke/gke.sh apply                 [SIDE EFFECT] kubectl apply the showcase overlay with this commit's images and wait for the rollout
#                                           (keeps the live replica counts of api and frontend; KEEP_REPLICAS=0: the manifests' counts)
#   deploy/gke/gke.sh all                   build, push, apply, smoke (keeps the bundle the cluster runs)
#   deploy/gke/gke.sh status | url | hostname | history | cost      read-only
#   deploy/gke/gke.sh smoke                 read-only: scripts/smoke_cloudrun.py against the public URL, waiting for this commit
#   deploy/gke/gke.sh scale <n> [deploy]    [SIDE EFFECT] set the replica count of deployment api (or frontend)
#   deploy/gke/gke.sh rollback [deploy]     [SIDE EFFECT] kubectl rollout undo deployment api (or frontend), wait, print the image
#   deploy/gke/gke.sh logs [n] | errors [n] read-only: the last n request lines / warning-or-error lines from Cloud Logging
#   deploy/gke/gke.sh teardown              prints the commands that delete everything this script created; runs nothing
# Settings come from the environment (defaults below). Nothing here deletes anything; teardown is the named owner's call (D10, 2026-12-16).
set -euo pipefail

PROJECT="${PROJECT:-ac215-508218}"
REGION="${REGION:-us-central1}"
REPO="${REPO:-claimledger}"                    # Artifact Registry repository (created by deploy/cloudrun/deploy.sh setup, M3-05)
CLUSTER="${CLUSTER:-claimledger}"              # Autopilot, regional (D10 for GKE: cap USD 50, teardown 2026-12-16, owner juyuanjuyuan)
NAMESPACE="${NAMESPACE:-claimledger}"
IP_NAME="${IP_NAME:-claimledger-ip}"           # global static IP of the Ingress (deploy/k8s/base/ingress.yaml)
OVERLAY="${OVERLAY:-deploy/k8s/overlays/showcase}"
API_SA="${API_SA:-claimledger-api}"            # the Cloud Run runtime account (no roles), reused for the pod through Workload Identity
DEPLOYER_SA="${DEPLOYER_SA:-claimledger-deployer}"
WIF_POOL="${WIF_POOL:-github}"
WIF_PROVIDER="${WIF_PROVIDER:-claimledger-repo}"     # the pool and provider of docs/ci-credentials.md (longtimenos, M5-03), reused
API_BUNDLE="${API_BUNDLE:-out/api_bundle}"
REGISTRY="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}"
BUNDLE_IMAGE="${BUNDLE_IMAGE:-}"               # empty: keep the bundle image the cluster runs (else the overlay's)
KEEP_REPLICAS="${KEEP_REPLICAS:-1}"            # apply keeps the live replica counts of api and frontend; 0: the manifests' counts

if [ -n "${GIT_COMMIT:-}" ]; then              # CI (M5-02.4) passes the commit it builds
  COMMIT="$GIT_COMMIT"; TAG="${TAG:-${GIT_COMMIT:0:12}}"
else
  COMMIT="$(git rev-parse HEAD)"
  TAG="${TAG:-$(git rev-parse --short=12 HEAD)}"
  if ! git diff --quiet HEAD -- src/api src/frontend docs/api deploy; then
    TAG="${TAG}-dirty"
  fi
fi

die() { echo "gke.sh: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 is not installed (docs/deployment.md, Prerequisites)"; }
logged_in() {
  gcloud auth print-access-token >/dev/null 2>&1 \
    || die "gcloud is not logged in, or the login expired: run 'gcloud auth login' yourself, then retry (AGENTS.md section 3)"
}
say() { printf '%-30s %s\n' "$1" "$2"; }
k() { kubectl --namespace "$NAMESPACE" "$@"; }
project_number() { gcloud projects describe "$PROJECT" --format='value(projectNumber)'; }

static_ip() { gcloud compute addresses describe "$IP_NAME" --global --project "$PROJECT" --format='value(address)' 2>/dev/null || true; }
hostname_of() { local ip; ip="$(static_ip)"; [ -n "$ip" ] || die "no static IP $IP_NAME yet: deploy/gke/gke.sh ip"; echo "${ip//./-}.sslip.io"; }

bundle_tag() {
  # <label run>-<first 12 hex of sha256(bundle.json)>: the label run for people, the hash for the exact data
  [ -f "$API_BUNDLE/bundle.json" ] || die "no $API_BUNDLE/bundle.json: run 'deploy/cloudrun/deploy.sh bundle' first"
  python3 - "$API_BUNDLE/bundle.json" <<'PY'
import hashlib, json, sys
raw = open(sys.argv[1], "rb").read()
print(f"{json.loads(raw)['label_run_id']}-{hashlib.sha256(raw).hexdigest()[:12]}")
PY
}

live_image() {  # live_image <deployment> <init|main>: the image the cluster runs now (empty if none)
  local path='{.spec.template.spec.containers[0].image}'
  [ "$2" = init ] && path='{.spec.template.spec.initContainers[0].image}'
  k get deployment "$1" -o jsonpath="$path" 2>/dev/null || true
}

cmd_check() {
  need gcloud; logged_in
  say "account" "$(gcloud config get-value account 2>/dev/null)"
  say "project" "$(gcloud projects describe "$PROJECT" --format='value(projectId,projectNumber)' 2>&1 | tr '\t' ' ')"
  say "region" "$REGION"
  local apis
  apis="$(gcloud services list --enabled --project "$PROJECT" --format='value(config.name)' 2>/dev/null \
          | grep -E '^(container|compute|artifactregistry|iamcredentials|sts)\.googleapis\.com$' | sed 's/.googleapis.com//' | tr '\n' ' ' || true)"
  say "enabled APIs (need 5)" "${apis:-none} (container compute artifactregistry iamcredentials sts)"
  say "bucket region" "$(gcloud storage buckets describe gs://claimledger --format='value(location)' 2>&1 | tail -1)"
  say "artifact repo" "$(gcloud artifacts repositories describe "$REPO" --location "$REGION" --project "$PROJECT" --format='value(name)' 2>/dev/null || echo missing)"
  say "cluster" "$(gcloud container clusters describe "$CLUSTER" --region "$REGION" --project "$PROJECT" \
                   --format='value(status,currentMasterVersion,autopilot.enabled)' 2>/dev/null | tr '\t' ' ' || true)"
  local ip; ip="$(static_ip)"
  say "static IP $IP_NAME" "${ip:-missing (deploy/gke/gke.sh ip)}"
  [ -z "$ip" ] || say "hostname" "${ip//./-}.sslip.io"
  say "api runtime account" "$(gcloud iam service-accounts describe "${API_SA}@${PROJECT}.iam.gserviceaccount.com" --project "$PROJECT" --format='value(email)' 2>/dev/null || echo missing)"
  say "deploy account (M5-02.4)" "$(gcloud iam service-accounts describe "${DEPLOYER_SA}@${PROJECT}.iam.gserviceaccount.com" --project "$PROJECT" --format='value(email)' 2>/dev/null || echo missing)"
  say "WIF pool $WIF_POOL" "$(gcloud iam workload-identity-pools describe "$WIF_POOL" --location global --project "$PROJECT" --format='value(state)' 2>/dev/null || echo missing)"
  say "kubectl context" "$(kubectl config current-context 2>/dev/null || echo none)"
  say "images this commit gives" "$REGISTRY/api-code:$TAG $REGISTRY/frontend:$TAG"
  if [ -f "$API_BUNDLE/bundle.json" ]; then say "bundle image (out/api_bundle)" "$REGISTRY/api-bundle:$(bundle_tag)"; fi
}

cmd_apis() {
  need gcloud; logged_in
  echo "[SIDE EFFECT] enabling container, compute, iamcredentials and sts APIs in $PROJECT (no-op for those already enabled)"
  gcloud services enable container.googleapis.com compute.googleapis.com iamcredentials.googleapis.com sts.googleapis.com --project "$PROJECT"
}

cmd_ip() {
  need gcloud; logged_in
  if [ -z "$(static_ip)" ]; then
    echo "[SIDE EFFECT] reserving the global static IP $IP_NAME"
    gcloud compute addresses create "$IP_NAME" --global --ip-version IPV4 --project "$PROJECT" \
      --description "Claim Ledger GKE Ingress (M5-01; teardown 2026-12-16, owner juyuanjuyuan)"
  fi
  say "static IP" "$(static_ip)"
  say "hostname" "$(hostname_of)"
}

cmd_cluster() {
  need gcloud; logged_in
  if gcloud container clusters describe "$CLUSTER" --region "$REGION" --project "$PROJECT" >/dev/null 2>&1; then
    echo "cluster $CLUSTER exists in $REGION"
  else
    echo "[SIDE EFFECT] creating the Autopilot cluster $CLUSTER in $REGION (Workload Identity is always on in Autopilot; about 10 minutes)"
    gcloud container clusters create-auto "$CLUSTER" --region "$REGION" --project "$PROJECT" --release-channel regular \
      --labels "app=claimledger,plan=m5-01,owner=juyuanjuyuan,teardown=2026-12-16"
  fi
  cmd_credentials
}

cmd_credentials() {
  need gcloud; need kubectl; logged_in
  command -v gke-gcloud-auth-plugin >/dev/null 2>&1 \
    || die "gke-gcloud-auth-plugin is missing: run 'gcloud components install gke-gcloud-auth-plugin' yourself"
  gcloud container clusters get-credentials "$CLUSTER" --region "$REGION" --project "$PROJECT"
}

cmd_identity() {
  need gcloud; logged_in
  local gsa="${API_SA}@${PROJECT}.iam.gserviceaccount.com"
  echo "[SIDE EFFECT] letting Kubernetes service account $NAMESPACE/claimledger-api act as $gsa (it holds no roles)"
  gcloud iam service-accounts add-iam-policy-binding "$gsa" --project "$PROJECT" --role roles/iam.workloadIdentityUser \
    --member "serviceAccount:${PROJECT}.svc.id.goog[${NAMESPACE}/claimledger-api]" --condition=None --quiet >/dev/null
  echo "done"
}

cmd_deployer() {
  # M5-02.4 (ewu18): keyless deploys from GitHub Actions. The pool and provider exist (docs/ci-credentials.md: they accept only this
  # repository's tokens); the binding below lets only runs on refs/heads/main act as the deploy account, like gha-retrain.
  need gcloud; logged_in
  local num sa; num="$(project_number)"; sa="${DEPLOYER_SA}@${PROJECT}.iam.gserviceaccount.com"
  gcloud iam workload-identity-pools providers describe "$WIF_PROVIDER" --workload-identity-pool "$WIF_POOL" --location global \
    --project "$PROJECT" >/dev/null 2>&1 \
    || die "no provider $WIF_POOL/$WIF_PROVIDER: it is created once for the repository (docs/ci-credentials.md), not by this script"
  if ! gcloud iam service-accounts describe "$sa" --project "$PROJECT" >/dev/null 2>&1; then
    echo "[SIDE EFFECT] creating service account $sa"
    gcloud iam service-accounts create "$DEPLOYER_SA" --project "$PROJECT" \
      --display-name "Claim Ledger deploy on merge (GitHub Actions, M5-02.4)"
  fi
  echo "[SIDE EFFECT] roles: Kubernetes Engine Developer on $PROJECT, Artifact Registry Writer on $REPO, Workload Identity User for main"
  gcloud projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$sa" --role roles/container.developer \
    --condition=None --quiet >/dev/null
  gcloud artifacts repositories add-iam-policy-binding "$REPO" --location "$REGION" --project "$PROJECT" \
    --member "serviceAccount:$sa" --role roles/artifactregistry.writer --quiet >/dev/null
  gcloud iam service-accounts add-iam-policy-binding "$sa" --project "$PROJECT" --role roles/iam.workloadIdentityUser \
    --member "principalSet://iam.googleapis.com/projects/${num}/locations/global/workloadIdentityPools/${WIF_POOL}/attribute.ref/refs/heads/main" \
    --condition=None --quiet >/dev/null
  echo
  echo "for .github/workflows/deploy.yml (google-github-actions/auth):"
  say "  workload_identity_provider" "projects/${num}/locations/global/workloadIdentityPools/${WIF_POOL}/providers/${WIF_PROVIDER}"
  say "  service_account" "$sa"
}

guard_dirty() {
  case "$TAG" in
    *-dirty) [ "${ALLOW_DIRTY:-0}" = 1 ] \
               || die "uncommitted changes in src/api, src/frontend, docs/api or deploy: commit first (the tag is the commit), or ALLOW_DIRTY=1 for a local test" ;;
  esac
}

cmd_build() {
  need docker; guard_dirty
  echo "building $REGISTRY/api-code:$TAG and $REGISTRY/frontend:$TAG (linux/amd64, commit $COMMIT)"
  docker buildx build --platform linux/amd64 -f deploy/cloudrun/Dockerfile --target code \
    --build-arg GIT_COMMIT="$COMMIT" -t "$REGISTRY/api-code:$TAG" --load .
  docker buildx build --platform linux/amd64 -f src/frontend/Dockerfile -t "$REGISTRY/frontend:$TAG" --load .
}

cmd_build_bundle() {
  need docker; need python3
  local t; t="$(bundle_tag)"
  [ "$API_BUNDLE" = out/api_bundle ] || die "deploy/gke/bundle.Dockerfile copies out/api_bundle; build the bundle there"
  echo "building $REGISTRY/api-bundle:$t"
  docker buildx build --platform linux/amd64 -f deploy/gke/bundle.Dockerfile -t "$REGISTRY/api-bundle:$t" --load .
}

push_one() {
  docker image inspect "$1" >/dev/null 2>&1 || die "no local image $1: build it first"
  echo "[SIDE EFFECT] pushing $1"
  docker push "$1"
}

cmd_push() {
  need docker; need gcloud; logged_in
  case "$TAG" in *-dirty) die "refusing to push a -dirty image: commit first" ;; esac
  push_one "$REGISTRY/api-code:$TAG"; push_one "$REGISTRY/frontend:$TAG"
}

cmd_push_bundle() { need docker; need gcloud; logged_in; push_one "$REGISTRY/api-bundle:$(bundle_tag)"; }

cmd_apply() {
  need kubectl
  case "$TAG" in *-dirty) die "refusing to deploy a -dirty tag: commit first" ;; esac
  local bundle="$BUNDLE_IMAGE"
  [ -n "$bundle" ] || bundle="$(live_image api init)"
  if [ -z "$bundle" ]; then   # first deploy: the overlay's committed bundle tag
    bundle="$(kubectl kustomize "$OVERLAY" | sed -n 's/^ *- image: \(.*api-bundle:.*\)$/\1/p' | head -1)"
  fi
  case "$bundle" in *:TAG|"") die "no bundle image: set BUNDLE_IMAGE=$REGISTRY/api-bundle:<tag> (deploy/gke/gke.sh build-bundle prints it)" ;; esac
  # Keep the replica counts the cluster runs: kubectl apply sets every field whose live value differs from the manifest, so the base's
  # `replicas: 1` would undo `gke.sh scale` at every deploy, deploy on merge included (M5-06.5: 2 replicas for the showcase).
  # A deployment that does not exist yet gets the manifest's count; KEEP_REPLICAS=0 applies the manifests' counts.
  local replicas="" kept="" dep n
  if [ "$KEEP_REPLICAS" != 0 ]; then
    for dep in api frontend; do
      n="$(k get deployment "$dep" -o jsonpath='{.spec.replicas}' 2>/dev/null || true)"
      if [[ "$n" =~ ^[0-9]+$ ]]; then
        replicas+="  - {name: $dep, count: $n}"$'\n'
        kept+=" $dep=$n"
      fi
    done
  fi
  RENDER_DIR="$(mktemp -d "deploy/k8s/overlays/.render.XXXXXX")"   # global: the EXIT trap runs after this function returns
  trap 'rm -rf "${RENDER_DIR:-}"' EXIT
  local render="$RENDER_DIR"
  cat > "$render/kustomization.yaml" <<EOF
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources: [../$(basename "$OVERLAY")]
images:
  - {name: $REGISTRY/api-code, newTag: "$TAG"}
  - {name: $REGISTRY/frontend, newTag: "$TAG"}
  - {name: $REGISTRY/api-bundle, newName: "${bundle%:*}", newTag: "${bundle##*:}"}
EOF
  [ -z "$replicas" ] || printf 'replicas:\n%s' "$replicas" >> "$render/kustomization.yaml"
  echo "[SIDE EFFECT] applying $OVERLAY to $(kubectl config current-context): api-code:$TAG, frontend:$TAG, bundle ${bundle##*/}," \
    "replicas: ${kept:+kept live}${kept:-from the manifests}"
  kubectl kustomize "$render" | kubectl apply -f -
  k rollout status deployment/api --timeout 15m
  k rollout status deployment/frontend --timeout 15m
  k get deploy,pods -o wide
}

cmd_url() { echo "https://$(hostname_of)"; }

cmd_status() {
  need kubectl
  k get deploy,svc,ingress,managedcertificate,pdb -o wide
  echo; k get pods -o wide
  echo; say "api image" "$(live_image api main)"; say "bundle image" "$(live_image api init)"; say "frontend image" "$(live_image frontend main)"
  if command -v gcloud >/dev/null 2>&1 && gcloud auth print-access-token >/dev/null 2>&1; then say "url" "$(cmd_url)"; fi
}

cmd_smoke() {
  need python3
  python3 scripts/smoke_cloudrun.py "$(cmd_url)" --expect-commit "$COMMIT" "$@"
}

cmd_scale() {
  local n="${1:-}" dep="${2:-api}"
  [[ "$n" =~ ^[0-9]+$ ]] || die "usage: deploy/gke/gke.sh scale <replicas> [api|frontend]"
  [ "$n" -le 6 ] || die "more than 6 replicas is outside the D10 plan (cap USD 50); change MAX in docs/deployment.md first"
  need kubectl
  echo "[SIDE EFFECT] $(date -u +%FT%TZ) scaling deployment/$dep to $n replicas"
  k scale "deployment/$dep" --replicas "$n"
}

cmd_rollback() {
  local dep="${1:-api}"
  need kubectl
  echo "[SIDE EFFECT] rolling deployment/$dep back to its previous revision"
  k rollout undo "deployment/$dep"
  k rollout status "deployment/$dep" --timeout 10m
  say "now serving" "$(live_image "$dep" main)"
}

cmd_history() { need kubectl; k rollout history deployment/api; k rollout history deployment/frontend; }

cmd_cost() {
  # the requests Autopilot bills, and an estimate at the list prices of docs/deployment.md (check the pricing page; not a bill)
  need kubectl
  k get pods -o json | python3 -c '
import json, sys
cpu = mem = 0.0
def q(v, unit):
    if v.endswith("m"): return float(v[:-1]) / 1000
    for s, f in (("Gi", 1.0), ("Mi", 1 / 1024)):
        if v.endswith(s): return float(v[:-2]) * f
    return float(v)
pods = [p for p in json.load(sys.stdin)["items"] if p["status"].get("phase") == "Running"]
for p in pods:
    for c in p["spec"]["containers"]:
        r = c.get("resources", {}).get("requests", {})
        cpu += q(r.get("cpu", "0"), "cpu"); mem += q(r.get("memory", "0"), "mem")
day = 24 * (cpu * 0.0445 + mem * 0.0049225)
print(f"running pods {len(pods)}: {cpu:.2f} vCPU, {mem:.2f} GiB requested -> about USD {day:.2f}/day for pods;")
print("plus about USD 0.60/day for the load balancer and USD 2.40/day cluster fee unless the GKE free-tier credit covers it")'
}

cmd_logs() {
  need gcloud; logged_in
  gcloud logging read \
    "resource.type=\"k8s_container\" AND resource.labels.cluster_name=\"${CLUSTER}\" AND resource.labels.namespace_name=\"${NAMESPACE}\" AND resource.labels.container_name=\"api\" AND jsonPayload.message=\"request\" ${2:-}" \
    --project "$PROJECT" --limit "${1:-20}" --freshness 7d \
    --format='table(timestamp, resource.labels.pod_name:label=POD, severity, jsonPayload.status, jsonPayload.method, jsonPayload.route, jsonPayload.latency_ms, jsonPayload.request_id)'
}

cmd_teardown() {
  local num; num="$(project_number 2>/dev/null || echo '<project number>')"
  cat <<EOF
Teardown (D10 for GKE: Wed 2026-12-16, owner juyuanjuyuan). Nothing below has been run. Check the list with 'deploy/gke/gke.sh check' first.
  kubectl delete namespace $NAMESPACE                      # Ingress -> the load balancer, NEGs and the managed certificate go with it
  gcloud container clusters delete $CLUSTER --region $REGION --project $PROJECT
  gcloud compute addresses delete $IP_NAME --global --project $PROJECT
  gcloud iam service-accounts remove-iam-policy-binding ${API_SA}@${PROJECT}.iam.gserviceaccount.com --project $PROJECT \\
    --role roles/iam.workloadIdentityUser --member "serviceAccount:${PROJECT}.svc.id.goog[${NAMESPACE}/claimledger-api]"
  # the deploy identity (M5-02.4), once deploy.yml no longer deploys to GKE:
  gcloud projects remove-iam-policy-binding $PROJECT --member serviceAccount:${DEPLOYER_SA}@${PROJECT}.iam.gserviceaccount.com --role roles/container.developer
  gcloud iam service-accounts delete ${DEPLOYER_SA}@${PROJECT}.iam.gserviceaccount.com --project $PROJECT
  # the pool $WIF_POOL and provider $WIF_PROVIDER (projects/$num) stay: M5-03's CI uses them (docs/ci-credentials.md)
  # images under $REGISTRY (api-code, frontend, api-bundle) stay unless the owner deletes them (Artifact Registry, about USD 0.10/GB-month)
EOF
}

case "${1:-}" in
  check) cmd_check ;;
  apis) cmd_apis ;;
  ip) cmd_ip ;;
  cluster) cmd_cluster ;;
  credentials) cmd_credentials ;;
  identity) cmd_identity ;;
  deployer) cmd_deployer ;;
  build) cmd_build ;;
  build-bundle) cmd_build_bundle ;;
  bundle-tag) bundle_tag ;;
  push) cmd_push ;;
  push-bundle) cmd_push_bundle ;;
  apply) cmd_apply ;;
  all) cmd_build; cmd_push; cmd_apply; cmd_smoke ;;
  status) cmd_status ;;
  url) cmd_url ;;
  hostname) hostname_of ;;
  smoke) shift; cmd_smoke "$@" ;;
  scale) cmd_scale "${2:-}" "${3:-api}" ;;
  rollback) cmd_rollback "${2:-api}" ;;
  history) cmd_history ;;
  cost) cmd_cost ;;
  logs) cmd_logs "${2:-20}" ;;
  errors) cmd_logs "${2:-20}" 'AND severity>=WARNING' ;;
  teardown) cmd_teardown ;;
  *) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
