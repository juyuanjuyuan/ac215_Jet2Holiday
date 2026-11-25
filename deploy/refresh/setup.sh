#!/bin/bash
# M5-04.9: set up and operate the weekly refresh (ADR-0017 amendment of 2026-11-24). Run from the repository root by a person with the
# project's Owner role. Every command but `status` changes something in the cloud ([SIDE EFFECT]).
#   deploy/refresh/setup.sh apis             enable Cloud Scheduler, Secret Manager, Cloud Build and Compute Engine
#   deploy/refresh/setup.sh secret           store the SEC contact (ADR-0017 B2): typed in, never echoed, never in the repository
#   deploy/refresh/setup.sh build <commit>   build the refresh image from `git archive <commit>` with Cloud Build
#   deploy/refresh/setup.sh template <commit> [args]   an instance template that runs that image (args: e.g. "--no-release")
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

case "${1:-}" in
  apis)
    gcloud services enable cloudscheduler.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com compute.googleapis.com ;;
  secret)
    read -r -s -p "SEC User-Agent (name and contact e-mail): " UA; echo
    [ -n "$UA" ] || { echo "empty"; exit 1; }
    gcloud secrets describe sec-user-agent > /dev/null 2>&1 || gcloud secrets create sec-user-agent --replication-policy=automatic
    printf '%s' "$UA" | gcloud secrets versions add sec-user-agent --data-file=- > /dev/null
    gcloud secrets add-iam-policy-binding sec-user-agent --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor > /dev/null
    echo "stored (not shown)" ;;
  build)
    C=$(git rev-parse "${2:?commit}")
    git archive --format=tar.gz "$C" > /tmp/refresh_src.tgz
    gcloud builds submit /tmp/refresh_src.tgz --region=$REGION --machine-type=e2-highcpu-8 --timeout=3600s \
      --config=/dev/stdin <<EOF
steps:
- name: gcr.io/cloud-builders/docker
  args: [build, -f, deploy/refresh/Dockerfile, --build-arg, GIT_COMMIT=$C, -t, $(img "$C"), .]
images: [$(img "$C")]
EOF
    ;;
  template)
    C=$(git rev-parse "${2:?commit}"); ARGS=${3:-}
    gcloud compute instance-templates create "$(tpl "$C")$( [ -n "$ARGS" ] && echo -test )" --machine-type=n2-standard-32 \
      --image-family=cos-stable --image-project=cos-cloud --boot-disk-size=200GB --boot-disk-type=pd-balanced \
      --service-account="$SA" --scopes=cloud-platform \
      --metadata-from-file=startup-script=deploy/refresh/vm_startup.sh \
      --metadata=refresh-image="$(img "$C")",refresh-args="$ARGS" ;;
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
  *) sed -n '2,12p' "$0"; exit 2 ;;
esac
