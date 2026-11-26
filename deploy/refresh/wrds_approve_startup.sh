#!/bin/bash
# M4-11.6: startup script of the one-off WRDS approval VM (`setup.sh wrds-approve`). WRDS asks for a Duo push approval for each
# username and IP address, valid 30 days; the weekly VM uses the static IP `claimledger-refresh-ip`, so a person approves one push
# from this VM (same IP) and the weekly runs can then reach WRDS. Tries a plain login (python:3.13-slim with psycopg) up to 3 times
# (each try sends a push and waits up to 120 s), prints the result to the serial console, then deletes this VM. Never prints the password.
MD=http://metadata.google.internal/computeMetadata/v1
md() { curl -sf -H "Metadata-Flavor: Google" "$MD/$1"; }
TOKEN=$(md instance/service-accounts/default/token | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
PROJECT=$(md project/project-id); ZONE=$(md instance/zone | sed 's#.*/##'); NAME=$(md instance/name)
PGPW=$(curl -sf -H "Authorization: Bearer $TOKEN" "https://secretmanager.googleapis.com/v1/projects/$PROJECT/secrets/wrds-password/versions/latest:access" \
  | sed -nE 's/.*"data": *"([^"]+)".*/\1/p' | base64 -d)
mkdir -p /mnt/stateful_partition/home && export HOME=/mnt/stateful_partition/home
echo "$TOKEN" | docker login -u oauth2accesstoken --password-stdin https://us-central1-docker.pkg.dev
docker run --rm --network host -e PGPASSWORD="$PGPW" -e PGUSER=brianfan_fbl python:3.13-slim bash -c '
  pip install -q "psycopg[binary]" 2>/dev/null
  for i in 1 2 3; do
    echo "wrds-approve: try $i (approve the Duo push now)"
    python -c "import psycopg; c=psycopg.connect(host=\"wrds-pgdata.wharton.upenn.edu\", port=9737, dbname=\"wrds\", sslmode=\"require\", connect_timeout=120); print(\"wrds-approve: ok\", c.execute(\"select 1\").fetchone())" && exit 0
    sleep 20
  done; echo "wrds-approve: no approval"; exit 1'
echo "wrds-approve: exit $?; deleting $NAME"
TOKEN=$(md instance/service-accounts/default/token | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" \
  "https://compute.googleapis.com/compute/v1/projects/$PROJECT/zones/$ZONE/instances/$NAME" > /dev/null
