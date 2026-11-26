#!/bin/bash
# M5-04.9: set up and operate the weekly refresh (ADR-0017 amendment of 2026-11-24). Run from the repository root by a person with the
# project's Owner role. Every command but `status` changes something in the cloud ([SIDE EFFECT]).
#   deploy/refresh/setup.sh apis             enable Cloud Scheduler, Secret Manager, Cloud Build and Compute Engine
#   deploy/refresh/setup.sh secret           store the SEC contact (ADR-0017 B2): typed in, never echoed, never in the repository
#   deploy/refresh/setup.sh wrds-secret      store the WRDS password (M4-11.6: I/B/E/S and Compustat pulls): typed in, never echoed
#   deploy/refresh/setup.sh static-ip        reserve the static IP of the weekly VM (WRDS approves Duo per IP, 30 days)
#   deploy/refresh/setup.sh wrds-approve <commit>   a small VM on that IP tries a WRDS login; approve the Duo push on the phone
#   deploy/refresh/setup.sh build <commit>   build the refresh image from `git archive <commit>` with Cloud Build
#   [IMAGE_COMMIT=<c>] deploy/refresh/setup.sh template <commit> [args]   an instance template (startup script of <commit>) that runs
#                                            the image of IMAGE_COMMIT (default <commit>); args: e.g. "--no-release"
#   deploy/refresh/setup.sh schedule <commit>  Cloud Scheduler job: Mondays 08:00 UTC, creates the VM from the template
#   deploy/refresh/setup.sh run-now <commit> [test]   create the VM once, now; `test` uses the template made with arguments
#   deploy/refresh/setup.sh status           the scheduler job, a running VM, the newest run records
set -euo pipefail
PROJECT=ac215-508218; REGION=us-central1; ZONE=us-central1-a
SA=claimledger-refresh@${PROJECT}.iam.gserviceaccount.com
REPO=${REGION}-docker.pkg.dev/${PROJECT}/claimledger
export CLOUDSDK_CORE_PROJECT=$PROJECT
img() { echo "$REPO/refresh:${1:0:12}"; }
tpl() { echo "claimledger-refresh-${1:0:12}"; }
sip() { gcloud compute addresses describe claimledger-refresh-ip --region=$REGION --format='value(address)'; }

case "${1:-}" in
  apis)
    gcloud services enable cloudscheduler.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com compute.googleapis.com ;;
  secret)
    read -r -s -p "SEC User-Agent (name and contact e-mail): " UA; echo
    [ -n "$UA" ] || { echo "empty"; exit 1; }
    gcloud secrets describe sec-user-agent > /dev/null 2>&1 || gcloud secrets create sec-user-agent --replication-policy=user-managed --locations=$REGION   # org policy gcp.resourceLocations: no global
    printf '%s' "$UA" | gcloud secrets versions add sec-user-agent --data-file=- > /dev/null
    gcloud secrets add-iam-policy-binding sec-user-agent --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor > /dev/null
    echo "stored (not shown)" ;;
  wrds-secret)
    read -r -s -p "WRDS password (for the WRDS user in deploy/refresh/vm_startup.sh): " PW; echo
    [ -n "$PW" ] || { echo "empty"; exit 1; }
    gcloud secrets describe wrds-password > /dev/null 2>&1 || gcloud secrets create wrds-password --replication-policy=user-managed --locations=$REGION
    printf '%s' "$PW" | gcloud secrets versions add wrds-password --data-file=- > /dev/null
    gcloud secrets add-iam-policy-binding wrds-password --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor > /dev/null
    echo "stored (not shown)" ;;
  static-ip)
    gcloud compute addresses create claimledger-refresh-ip --region=$REGION && sip ;;
  wrds-approve)
    C=$(git rev-parse "${2:?commit}")
    gcloud compute instances create claimledger-wrds-approve --zone=$ZONE --machine-type=e2-medium --address="$(sip)" \
      --image-family=cos-stable --image-project=cos-cloud --boot-disk-size=50GB --service-account="$SA" --scopes=cloud-platform \
      --metadata-from-file=startup-script=deploy/refresh/wrds_approve_startup.sh --metadata=refresh-image="$(img "$C")"
    echo "approve the Duo push on the phone; the result is in the serial console (wrds-approve: ok / no approval)" ;;
  build)
    # A builder VM, not Cloud Build: on 2026-11-24 `gcloud builds submit` was refused in this project even for a one-line image
    # (PERMISSION_DENIED on serviceusage.services.use for the project owner). The VM builds from `git archive <commit>`, pushes and
    # deletes itself; the archive goes to gs://claimledger/runs/refresh/src/ (create-only).
    C=$(git rev-parse "${2:?commit}"); SRC=gs://claimledger/runs/refresh/src/${C:0:12}.tgz
    git archive --format=tar.gz "$C" > /tmp/refresh_src.tgz
    gcloud storage cp --no-clobber /tmp/refresh_src.tgz "$SRC"
    cat > /tmp/refresh_build_startup.sh <<STARTUP
#!/bin/bash
exec > /var/log/refresh_build.log 2>&1
apt-get update -qq && apt-get install -y -qq docker.io > /dev/null
mkdir -p /src && gcloud storage cp $SRC /tmp/src.tgz && tar -xzf /tmp/src.tgz -C /src
gcloud auth configure-docker ${REGION}-docker.pkg.dev --quiet
cd /src && docker build -f deploy/refresh/Dockerfile --build-arg GIT_COMMIT=$C -t $(img "$C") . && docker push $(img "$C") \
  && echo ok > /tmp/built && gcloud storage cp --no-clobber /tmp/built gs://claimledger/runs/refresh/src/${C:0:12}.built \
  || gcloud storage cp --no-clobber /var/log/refresh_build.log gs://claimledger/runs/refresh/src/${C:0:12}.failed.log
gcloud compute instances delete \$(hostname) --zone=$ZONE --quiet
STARTUP
    gcloud compute instances create "claimledger-refresh-build" --zone=$ZONE --machine-type=n2-standard-8 \
      --image-family=debian-12 --image-project=debian-cloud --boot-disk-size=100GB --boot-disk-type=pd-balanced \
      --service-account="$SA" --scopes=cloud-platform --metadata-from-file=startup-script=/tmp/refresh_build_startup.sh
    echo "building $(img "$C"); done when gs://claimledger/runs/refresh/src/${C:0:12}.built (or .failed.log) appears" ;;
  template)
    C=$(git rev-parse "${2:?commit}"); ARGS=${3:-}
    gcloud compute instance-templates create "$(tpl "$C")$( [ -n "$ARGS" ] && echo -test )" --machine-type=n2-standard-32 \
      --image-family=cos-stable --image-project=cos-cloud --boot-disk-size=200GB --boot-disk-type=pd-balanced \
      --service-account="$SA" --scopes=cloud-platform --address="$(sip)" \
      --metadata-from-file=startup-script=deploy/refresh/vm_startup.sh \
      --metadata=refresh-image="$(img "$(git rev-parse "${IMAGE_COMMIT:-$C}")")",refresh-args="$ARGS" ;;
  schedule|run-now)
    C=$(git rev-parse "${2:?commit}"); T=$(tpl "$C")$( [ "${3:-}" = test ] && echo -test )
    URL="https://compute.googleapis.com/compute/v1/projects/$PROJECT/zones/$ZONE/instances?sourceInstanceTemplate=global/instanceTemplates/$T"
    if [ "$1" = schedule ]; then
      gcloud scheduler jobs describe claimledger-refresh --location=$REGION > /dev/null 2>&1 && J=update || J=create
      gcloud scheduler jobs $J http claimledger-refresh --location=$REGION --schedule="0 8 * * 1" --time-zone=UTC \
        --uri="$URL" --http-method=POST --headers=Content-Type=application/json --message-body='{"name": "claimledger-refresh-weekly"}' \
        --oauth-service-account-email="$SA" --oauth-token-scope=https://www.googleapis.com/auth/cloud-platform
    else
      gcloud compute instances create claimledger-refresh-weekly --zone=$ZONE --source-instance-template="$T"
    fi ;;
  status)
    gcloud scheduler jobs describe claimledger-refresh --location=$REGION --format='value(schedule,state,lastAttemptTime,status.code)' 2>/dev/null || echo "no scheduler job"
    gcloud compute instances list --filter='name~claimledger-refresh' --format='table(name,status,creationTimestamp)'
    gcloud storage ls 'gs://claimledger/runs/refresh/' 2>/dev/null | tail -3 ;;
  *) sed -n '2,14p' "$0"; exit 2 ;;
esac
