#!/bin/bash
# M4-11.6: startup script of the one-off WRDS approval VM (`setup.sh wrds-approve`). WRDS asks for a Duo push approval for each
# username and IP address, valid 30 days; the weekly VM uses the static IP `claimledger-refresh-ip`, so a person approves one push
# from this VM (same IP) and the weekly runs can then reach WRDS. Tries `ibes_pull latest` up to 10 times (each try sends a push and
# waits 60 s), prints the result to the serial console, then deletes this VM. Never prints the password.
MD=http://metadata.google.internal/computeMetadata/v1
md() { curl -sf -H "Metadata-Flavor: Google" "$MD/$1"; }
TOKEN=$(md instance/service-accounts/default/token | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
PROJECT=$(md project/project-id); ZONE=$(md instance/zone | sed 's#.*/##'); NAME=$(md instance/name)
IMAGE=$(md instance/attributes/refresh-image)
PGPW=$(curl -sf -H "Authorization: Bearer $TOKEN" "https://secretmanager.googleapis.com/v1/projects/$PROJECT/secrets/wrds-password/versions/latest:access" \
  | sed -nE 's/.*"data": *"([^"]+)".*/\1/p' | base64 -d)
mkdir -p /mnt/stateful_partition/home && export HOME=/mnt/stateful_partition/home
echo "$TOKEN" | docker login -u oauth2accesstoken --password-stdin https://us-central1-docker.pkg.dev
docker pull "$IMAGE" && docker run --rm --network host -e PGPASSWORD="$PGPW" -e WRDS_USERNAME=brianfan_fbl --entrypoint bash "$IMAGE" -c '
  for i in $(seq 1 10); do
    echo "wrds-approve: try $i (approve the Duo push now)"
    uv run --project src/predict --frozen --with "psycopg[binary]" python -m src.predict.ibes_pull latest && { echo "wrds-approve: ok"; exit 0; }
    sleep 5
  done; echo "wrds-approve: no approval"; exit 1'
echo "wrds-approve: exit $?; deleting $NAME"
TOKEN=$(md instance/service-accounts/default/token | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" \
  "https://compute.googleapis.com/compute/v1/projects/$PROJECT/zones/$ZONE/instances/$NAME" > /dev/null
