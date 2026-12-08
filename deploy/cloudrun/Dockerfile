# Claim Ledger API image for Cloud Run (M3-05.3): the API plus the data it serves, baked in (loading from GCS is M5-03).
# The data is the serving bundle out/api_bundle (M3-05.2): built by `deploy/cloudrun/deploy.sh bundle` (src/api/bundle.py) from the
# published label store: the development, purged and live claims, and the held-out claims with predictions withheld while
# INCLUDE_HELDOUT=1 (ADR-0025).
# Build from the REPO ROOT after `deploy/cloudrun/deploy.sh bundle`, normally through
#   deploy/cloudrun/deploy.sh build
# which runs: docker buildx build --platform linux/amd64 -f deploy/cloudrun/Dockerfile --build-arg GIT_COMMIT=... --build-arg DATA_VERSION_API=... .
# Cloud Run runs linux/amd64 only and sets PORT (8080). The API writes its own JSON request line, so uvicorn's access log is off.
# M5-01 (GKE): the stage `code` is the same API without the bundle (`--target code`, image api-code:<commit>); on GKE an init container
# copies the bundle from its own image (deploy/gke/bundle.Dockerfile) into /srv/data/bundle, so a code deploy needs no bucket access.
# The default target (the last stage) is the Cloud Run image as before: `code` plus the baked-in bundle.
FROM python:3.13-slim AS code

ARG GIT_COMMIT=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    GIT_COMMIT=${GIT_COMMIT} DATA_VERSION_VAR=DATA_VERSION_API \
    BUNDLE_DIR=/srv/data/bundle \
    PREDICTIONS_PATH=/srv/data/no_baselines.parquet \
    STAGE_STATUS_DIR=/srv/data/no_stage_status \
    PORT=8080
RUN pip install --no-cache-dir uv==0.12.5 && useradd --system --no-create-home api

WORKDIR /app
COPY src/api/pyproject.toml src/api/uv.lock src/api/
RUN uv sync --project src/api --frozen --no-dev

COPY src/api src/api
COPY docs/api/openapi.yaml docs/api/openapi.yaml
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

USER api
EXPOSE 8080
ENTRYPOINT ["deploy/entrypoint.sh"]
CMD ["sh", "-c", "exec /opt/venv/bin/uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT} --no-access-log"]

# ---- the Cloud Run image (default target): `code` plus the bundle ----
FROM code
ARG DATA_VERSION_API="DATA_VERSION container=api profile=label_store (no line passed at build)"
ENV DATA_VERSION_API=${DATA_VERSION_API}

# the served data: every file of the serving bundle (src/api/bundle.py writes these thirteen; tests/api/test_bundle.py checks the list;
# explanations.jsonl is M4-10's cached LLM explanations, empty without bundle.py --explanations, M4-05.9; published.parquet is the
# probabilities earlier weekly runs published, empty without bundle.py --published, ADR-0051);
# no M2-09 baselines file
# (M2-09 ran on resolve_v0; the API says so in each claim's prediction block and answers POST /v1/predict with the base rate)
COPY out/api_bundle/claims.parquet out/api_bundle/companies.parquet out/api_bundle/filings.parquet out/api_bundle/predictions.parquet \
     out/api_bundle/dynamic.parquet out/api_bundle/analyst.parquet out/api_bundle/combined.parquet out/api_bundle/families.parquet \
     out/api_bundle/ladder.json out/api_bundle/calibration.json out/api_bundle/explanations.jsonl out/api_bundle/published.parquet \
     out/api_bundle/bundle.json \
     /srv/data/bundle/
