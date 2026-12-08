#!/usr/bin/env bash
# Rollout, undo, restart and pod loss under light load (M5-01 acceptance: "a rollout and an undo were both executed once"; "restarting a
# pod keeps the service up"). Each step is a phase of deploy/loadtest/load.py, so summary.md shows the errors and latency per step.
#   deploy/loadtest/rollout_demo.sh <old commit tag> [out_dir]     (the cluster runs <old>; this checkout's commit is pushed already)
# Steps: steady on <old>; apply this commit; undo to <old>; apply this commit again; rollout restart (1 replica, maxSurge 1 /
# maxUnavailable 0); scale to 2 and delete one api pod; scale back to 1.
# Settings: URL (default: deploy/gke/gke.sh url), WORKERS (4), NAMESPACE (claimledger). [SIDE EFFECT] changes deployment/api.
set -euo pipefail
OLD="${1:?usage: deploy/loadtest/rollout_demo.sh <old commit tag> [out_dir]}"
NAMESPACE="${NAMESPACE:-claimledger}"
WORKERS="${WORKERS:-4}"
URL="${URL:-$(deploy/gke/gke.sh url)}"
NEW="${TAG:-$(git rev-parse --short=12 HEAD)}"; export TAG="$NEW"   # TAG: an already pushed commit tag
OUT="${2:-docs/evidence/ms5/gke/rollout_$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$OUT"; PHASE="$OUT/phase.txt"; LOG="$OUT/steps.log"
k() { kubectl --namespace "$NAMESPACE" "$@"; }
step() { echo "$1" > "$PHASE"; echo; echo "=== $(date -u +%FT%TZ)  $1" | tee -a "$LOG"; }
run() { echo "\$ $*" | tee -a "$LOG"; "$@" 2>&1 | tee -a "$LOG"; }
served() { curl -s --max-time 10 "$URL/v1/version" | python3 -c 'import json,sys; print("served commit:", json.load(sys.stdin)["code_commit"][:12])' | tee -a "$LOG"; }
wait_commit() {  # 10 answers in a row from <commit>: the old pods have left the load balancer (preStop 15 s + draining 30 s)
  local n=0 t0; t0=$(date +%s)
  while [ $n -lt 10 ] && [ $(( $(date +%s) - t0 )) -lt 300 ]; do
    if curl -s --max-time 10 "$URL/v1/version" | grep -q "\"code_commit\":\"$1"; then n=$((n + 1)); else n=0; fi; sleep 1
  done
  echo "only $1 answers since $(( $(date +%s) - t0 )) s after the rollout finished (10 answers in a row)" | tee -a "$LOG"; served
}

echo "# Rollout, undo, restart, pod loss; url $URL; old $OLD; new $NEW; started $(date -u +%FT%TZ)" | tee "$LOG"
echo "first: $OLD is deployed (no load yet)" | tee -a "$LOG"
TAG="$OLD" deploy/gke/gke.sh apply >> "$LOG" 2>&1; wait_commit "$OLD"
echo "steady on $OLD" > "$PHASE"
python3 deploy/loadtest/load.py "$URL" --workers "$WORKERS" --duration 3600 --interval 10 --phase-file "$PHASE" --out "$OUT" \
  > "$OUT/load.log" 2>&1 & LOAD=$!
trap 'kill -TERM $LOAD 2>/dev/null || true' EXIT

step "steady on $OLD"; served; sleep 30
step "rollout to $NEW"; run deploy/gke/gke.sh apply; wait_commit "$NEW"; run k rollout history deployment/api
step "undo to $OLD"; run deploy/gke/gke.sh rollback api; wait_commit "$OLD"
step "forward to $NEW"; run deploy/gke/gke.sh apply; wait_commit "$NEW"
step "rollout restart"; run k rollout restart deployment/api; run k rollout status deployment/api --timeout 10m; sleep 20
step "scale to 2"; run deploy/gke/gke.sh scale 2
until [ "$(k get deployment api -o jsonpath='{.status.readyReplicas}')" = 2 ]; do sleep 3; done; run k get pods -l app.kubernetes.io/name=api -o wide
step "delete one api pod (2 replicas)"
victim="$(k get pods -l app.kubernetes.io/name=api -o jsonpath='{.items[0].metadata.name}')"
run k delete pod "$victim" --wait=false
sleep 5; until [ "$(k get deployment api -o jsonpath='{.status.readyReplicas}')" = 2 ]; do sleep 3; done
run k get pods -l app.kubernetes.io/name=api -o wide; sleep 20
step "scale back to 1"; run deploy/gke/gke.sh scale 1
until [ "$(k get pods -l app.kubernetes.io/name=api --no-headers | wc -l | tr -d ' ')" = 1 ]; do sleep 3; done; sleep 30
step "end"; kill -TERM "$LOAD"; wait "$LOAD" 2>/dev/null || true; trap - EXIT; rm -f "$PHASE"
run k get deploy,pods -o wide
cat "$OUT/summary.md" | tee -a "$LOG"
