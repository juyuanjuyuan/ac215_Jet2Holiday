# Claim Ledger API image for Cloud Run (M3-05.3): the API plus the data it serves, baked in (loading from GCS is M5-03).
# Build from the REPO ROOT after `make run` (which writes out/resolve and out/predict of the sample stack), normally through
#   deploy/cloudrun/deploy.sh build
# which runs: docker buildx build --platform linux/amd64 -f deploy/cloudrun/Dockerfile --build-arg GIT_COMMIT=... --build-arg DATA_VERSION_API=... .
# Cloud Run runs linux/amd64 only and sets PORT (8080). The API writes its own JSON request line, so uvicorn's access log is off.
FROM python:3.13-slim

ARG GIT_COMMIT=unknown
ARG DATA_VERSION_API="DATA_VERSION container=api profile=cloudrun (no line passed at build)"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    GIT_COMMIT=${GIT_COMMIT} DATA_VERSION_API=${DATA_VERSION_API} DATA_VERSION_VAR=DATA_VERSION_API \
    SAMPLE_DIR=/srv/data/sample/processed \
    RESOLVED_PATH=/srv/data/out/resolve/resolved_v0.parquet \
    EXTRACTIONS_PATH=/srv/data/sample/extractions/ext_doc_v1.records.jsonl \
    PREDICTIONS_PATH=/srv/data/out/predict/baselines_dev.parquet \
    STAGE_STATUS_DIR=/srv/data/out \
    PORT=8080
RUN pip install --no-cache-dir uv==0.12.5 && useradd --system --no-create-home api

WORKDIR /app
COPY src/api/pyproject.toml src/api/uv.lock src/api/
RUN uv sync --project src/api --frozen --no-dev

COPY src/api src/api
COPY docs/api/openapi.yaml docs/api/openapi.yaml
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

# the served data: the committed sample (5 companies) and the sample stack's resolver and M2-09 outputs
COPY data/sample/SAMPLE.json /srv/data/sample/SAMPLE.json
COPY data/sample/processed/dim_company.parquet data/sample/processed/filings.parquet data/sample/processed/sentences.parquet /srv/data/sample/processed/
COPY data/sample/extractions/ext_doc_v1.records.jsonl /srv/data/sample/extractions/
COPY out/resolve/ /srv/data/out/resolve/
COPY out/predict/ /srv/data/out/predict/
COPY out/extract/stage_status.json /srv/data/out/extract/stage_status.json

USER api
EXPOSE 8080
ENTRYPOINT ["deploy/entrypoint.sh"]
CMD ["sh", "-c", "exec /opt/venv/bin/uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT} --no-access-log"]
