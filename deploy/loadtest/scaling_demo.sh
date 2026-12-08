#!/usr/bin/env bash
# Manual scaling demonstration on GKE (M5-01.5, course C5.1): steady load from deploy/loadtest/load.py while deployment/api is scaled
# 1 -> 4 -> 1 with kubectl. Writes everything with UTC timestamps into one evidence folder:
#   load.log, intervals.csv, summary.md   the load generator's rows (requests/s, errors, latency) and its per-phase table
#   kubectl.log                          every POLL seconds: deployment api, its pods (node, age), kubectl top (CPU, memory)
#   steps.log                            each scale command, when it was sent and when the ready count reached the target
#   events.log                           the namespace's Kubernetes events at the end
# Run from the repo root with kubectl pointed at the cluster (deploy/gke/gke.sh credentials):
#   deploy/loadtest/scaling_demo.sh [out_dir]          default out_dir: docs/evidence/ms5/scaling/<UTC date-time>
# Settings: URL (default: deploy/gke/gke.sh url), WORKERS (24), HOLD (180 s per steady phase), POLL (10 s), NAMESPACE (claimledger).
# [SIDE EFFECT] it scales deployment/api (and leaves it at 1 replica) and sends load to our own public URL.
set -euo pipefail

NAMESPACE="${NAMESPACE:-claimledger}"
WORKERS="${WORKERS:-24}"
HOLD="${HOLD:-180}"
POLL="${POLL:-10}"
URL="${URL:-$(deploy/gke/gke.sh url)}"
OUT="${1:-docs/evidence/ms5/scaling/$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$OUT"
PHASE="$OUT/phase.txt"
k() { kubectl --namespace "$NAMESPACE" "$@"; }
ts() { date -u +%FT%TZ; }
log() { echo "$(ts)  $*" | tee -a "$OUT/steps.log"; }

ready() { k get deployment api -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo 0; }
pods_total() { k get pods -l app.kubernetes.io/name=api --no-headers 2>/dev/null | wc -l | tr -d ' '; }

poll() {
  while :; do
    {
      echo "=== $(ts)  phase: $(head -1 "$PHASE" 2>/dev/null)"
      k get deployment api -o wide
      k get pods -l app.kubernetes.io/name=api -o wide
      k top pods -l app.kubernetes.io/name=api 2>&1 || true
      echo
    } >> "$OUT/kubectl.log" 2>&1
    sleep "$POLL"
  done
}

scale_to() {  # scale_to <n> <label>: scale, then wait until exactly n api pods exist and n are ready
  local n="$1" label="$2" t0 waited
  echo "scaling to $n" > "$PHASE"
  t0=$(date +%s)
  log "kubectl scale deployment/api --replicas=$n"
  k scale deployment/api --replicas "$n" >> "$OUT/steps.log"
  while [ "$(ready)" != "$n" ] || [ "$(pods_total)" != "$n" ]; do sleep 2; done
  waited=$(( $(date +%s) - t0 ))
  log "deployment/api: $n of $n ready, no other api pod left ($waited s after the scale command)"
  echo "$label" > "$PHASE"
}

{
  echo "# Scaling demonstration (M5-01.5)"
  echo "url: $URL"
  echo "started: $(ts)"
  echo "context: $(kubectl config current-context)"
  echo "api image: $(k get deployment api -o jsonpath='{.spec.template.spec.containers[0].image}')"
  echo "bundle image: $(k get deployment api -o jsonpath='{.spec.template.spec.initContainers[0].image}')"
  echo "api pod requests: $(k get deployment api -o jsonpath='{.spec.template.spec.containers[0].resources.requests}')"
  echo "workers: $WORKERS, hold: $HOLD s per steady phase"
  curl -s "$URL/v1/version" | python3 -c 'import json,sys; v=json.load(sys.stdin); print("version:", v.get("code_commit"), v.get("data_version"))' || true
} | tee "$OUT/steps.log"

scale_to 1 "1 replica"
poll & POLLER=$!
trap 'kill $POLLER 2>/dev/null || true' EXIT

# load runs through all phases: 1 replica, scale up, 4 replicas, scale down, 1 replica (scale times are not known in advance, so the
# load generator gets a generous duration and is stopped at the end)
python3 deploy/loadtest/load.py "$URL" --workers "$WORKERS" --duration $(( HOLD * 3 + 900 )) --phase-file "$PHASE" --out "$OUT" \
  > "$OUT/load.log" 2>&1 & LOAD=$!
trap 'kill $POLLER 2>/dev/null || true; kill -TERM $LOAD 2>/dev/null || true' EXIT

log "load started ($WORKERS workers); holding $HOLD s at 1 replica"; sleep "$HOLD"
scale_to 4 "4 replicas"; log "holding $HOLD s at 4 replicas"; sleep "$HOLD"
scale_to 1 "1 replica (after scale-down)"; log "holding $HOLD s at 1 replica"; sleep "$HOLD"

log "stopping the load generator"
kill -TERM "$LOAD" 2>/dev/null || true; wait "$LOAD" 2>/dev/null || true
kill "$POLLER" 2>/dev/null || true
k get events --sort-by=.lastTimestamp > "$OUT/events.log" 2>&1 || true
rm -f "$PHASE"
log "done; per-phase table: $OUT/summary.md"
cat "$OUT/summary.md" 2>/dev/null || tail -20 "$OUT/load.log"
