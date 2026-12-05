#!/bin/bash
# M5-03.6 rollback (ADR-0047): serve an earlier promoted predictor again by writing one new pointer naming it, create-only.
# Nothing in gs://claimledger/models/ is deleted or overwritten. The next weekly refresh (deploy/refresh/refresh.sh) serves the newest
# pointer's model; to apply it now, start a refresh run (deploy/refresh/setup.sh run-now <commit>) and check /v1/health's model_version.
#   deploy/vertex/rollback.sh <earlier run id> "<reason>"            [SIDE EFFECT: one create-only object under models/_pointers/predictor/]
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 <earlier run id> \"<reason>\""; exit 2; }
TO=$1; REASON=$2
PTRS=gs://claimledger/models/_pointers/predictor
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
gcloud storage cp "$PTRS/*.json" "$D/" > /dev/null
cd "$(dirname "$0")/../.."
NEW=$(uv run --project src/predict --frozen python -m src.predict.steps rollback --to "$TO" --pointers "$D" --reason "$REASON" | sed 's/^rollback: //')
gcloud storage cp --no-clobber "$NEW" "$PTRS/$(basename "$NEW")"
echo "new pointer: $PTRS/$(basename "$NEW")"
gcloud storage cat "$PTRS/$(basename "$NEW")"
