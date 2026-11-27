#!/bin/bash
# M5-04.9: startup script of the weekly refresh VM (Container-Optimized OS; service account claimledger-refresh, no key file).
# Reads the image name from the VM's metadata and the SEC contact and the Claude Code token from Secret Manager, runs the refresh
# image with the host's Docker socket (it builds the API image), then deletes this VM. A run longer than 8 hours is stopped. Logs go
# to the serial console and to gs://claimledger/runs/refresh/<run id>/logs/.
MD=http://metadata.google.internal/computeMetadata/v1
md() { curl -sf -H "Metadata-Flavor: Google" "$MD/$1"; }
TOKEN=$(md instance/service-accounts/default/token | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
PROJECT=$(md project/project-id); ZONE=$(md instance/zone | sed 's#.*/##'); NAME=$(md instance/name)
IMAGE=$(md instance/attributes/refresh-image); ARGS=$(md instance/attributes/refresh-args || true)
UA=$(curl -sf -H "Authorization: Bearer $TOKEN" \
  "https://secretmanager.googleapis.com/v1/projects/$PROJECT/secrets/sec-user-agent/versions/latest:access" \
  | sed -nE 's/.*"data": *"([^"]+)".*/\1/p' | base64 -d)          # the response is indented JSON over several lines
[ -n "$UA" ] || echo "refresh: WARNING: the SEC contact secret is empty or unreadable"
# ADR-0017 amendment of 2026-11-27: extraction calls Claude with longtimenos' Claude Code token (`claude setup-token`). Exported, then
# passed by name only (`-e CLAUDE_CODE_OAUTH_TOKEN`), so the value is not on a command line or in a log. Without it no extraction.
export CLAUDE_CODE_OAUTH_TOKEN=$(curl -sf -H "Authorization: Bearer $TOKEN" \
  "https://secretmanager.googleapis.com/v1/projects/$PROJECT/secrets/claude-code-oauth-token/versions/latest:access" \
  | sed -nE 's/.*"data": *"([^"]+)".*/\1/p' | base64 -d)
[ -n "$CLAUDE_CODE_OAUTH_TOKEN" ] || echo "refresh: the Claude Code token secret is missing or unreadable (extraction will be skipped)"
mkdir -p /mnt/stateful_partition/work /mnt/stateful_partition/home
export HOME=/mnt/stateful_partition/home              # COS: /root is read-only, so docker's credentials need a writable home
echo "$TOKEN" | docker login -u oauth2accesstoken --password-stdin https://us-central1-docker.pkg.dev
echo "refresh: pulling $IMAGE"
docker pull "$IMAGE" && timeout 8h docker run --rm --network host -e SEC_USER_AGENT="$UA" -e CLAUDE_CODE_OAUTH_TOKEN \
  -v /var/run/docker.sock:/var/run/docker.sock -v /mnt/stateful_partition/work:/work "$IMAGE" $ARGS
echo "refresh: exit $?; deleting $NAME"
TOKEN=$(md instance/service-accounts/default/token | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" \
  "https://compute.googleapis.com/compute/v1/projects/$PROJECT/zones/$ZONE/instances/$NAME" > /dev/null
