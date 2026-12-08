# Claim Ledger serving bundle as its own image (M5-01, GKE): the data the API serves, apart from the code image (api-code:<commit>).
# The api Deployment (deploy/k8s/base/api.yaml) runs this image as an init container that copies /bundle/* into the pod's emptyDir at
# /srv/data/bundle, where the API reads it (BUNDLE_DIR). A code deploy replaces the api image and keeps this one; a data deploy replaces
# this one. Tag: api-bundle:<label run>-<first 12 hex of sha256(bundle.json)> (deploy/gke/gke.sh bundle-tag).
# Build from the REPO ROOT after `deploy/cloudrun/deploy.sh bundle` (it writes out/api_bundle), normally through
#   deploy/gke/gke.sh build-bundle
FROM busybox:1.37.0

# the same thirteen files as the Cloud Run image (deploy/cloudrun/Dockerfile; src/api/bundle.py writes them)
COPY out/api_bundle/claims.parquet out/api_bundle/companies.parquet out/api_bundle/filings.parquet out/api_bundle/predictions.parquet \
     out/api_bundle/dynamic.parquet out/api_bundle/analyst.parquet out/api_bundle/combined.parquet out/api_bundle/families.parquet \
     out/api_bundle/ladder.json out/api_bundle/calibration.json out/api_bundle/explanations.jsonl out/api_bundle/published.parquet \
     out/api_bundle/bundle.json \
     /bundle/

# copy into the shared volume, then print what was copied (the pod's init log names the bundle it serves)
CMD ["sh", "-c", "cp /bundle/* /srv/data/bundle/ && ls -l /srv/data/bundle && grep -o '\"data_version\": \"[^\"]*\"' /srv/data/bundle/bundle.json"]
