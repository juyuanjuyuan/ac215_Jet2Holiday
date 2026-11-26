#!/bin/bash
# M4-11.6: pull I/B/E/S (revenue consensus) and Compustat (daily prices) on a member's own machine and put them in the private bucket,
# create-only, for the weekly cloud run (deploy/refresh/refresh.sh step 7b reads the newest gs://claimledger/raw/{ibes,compustat}/<day>/).
# Why here and not in the cloud: WRDS asks for a Duo approval for each username and IP; an unattended cloud run cannot approve it and
# on 2026-11-26 the unanswered pushes locked the account. Licensed data (ADR-0041 amendment): the bucket only, never git or an image.
# The WRDS password comes from libpq's own sources (~/.pgpass), which this script never reads. Run from the repository root:
#     deploy/refresh/wrds_pull_local.sh            (approve the Duo push if WRDS sends one)
# Needed only when WRDS has newer data; on 2026-11-24 its I/B/E/S ended at 2026-08-20.
set -euo pipefail
export CLOUDSDK_CORE_PROJECT=ac215-508218
B=gs://claimledger; DAY=$(date -u +%F); W=ingest_outputs/wrds_pull_$DAY
gcloud storage ls "$B/raw/ibes/$DAY/" > /dev/null 2>&1 && { echo "STOP: $B/raw/ibes/$DAY/ exists (create-only)"; exit 1; }
mkdir -p $W/crsp_links $W/compustat
gcloud storage cp -r "$B/raw/crsp/_links" $W/crsp_links/ > /dev/null
uv run --project src/predict --frozen --with "psycopg[binary]" python -m src.predict.ibes_pull live \
  --crsp-links "$W/crsp_links/_links/*/crsp_links*.csv" --out $W/ibes
uv run --project src/predict --frozen --with "psycopg[binary]" python -m src.predict.compustat fetch --out $W/compustat/raw/compustat
tar -C $W/compustat -czf $W/compustat_daily.tgz raw
gcloud storage cp --no-clobber $W/ibes/* "$B/raw/ibes/$DAY/"
gcloud storage cp --no-clobber $W/compustat_daily.tgz "$B/raw/compustat/$DAY/compustat_daily.tgz"
echo "uploaded $B/raw/ibes/$DAY/ and $B/raw/compustat/$DAY/compustat_daily.tgz"
