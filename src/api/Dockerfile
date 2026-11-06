# Claim Ledger API (SKELETON, M2-01). Build from the REPO ROOT:
#   docker build -f src/api/Dockerfile --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t claimledger-api .
# Serves on port 9000 (the compose sample stack). The Cloud Run image is deploy/cloudrun/Dockerfile. Build state: docs/pipeline.md.
FROM python:3.13-slim

ARG GIT_COMMIT=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv GIT_COMMIT=${GIT_COMMIT}
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/api/pyproject.toml src/api/uv.lock src/api/
RUN uv sync --project src/api --frozen --no-dev

COPY src/api src/api
COPY docs/api/openapi.yaml docs/api/openapi.yaml
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

EXPOSE 9000
ENTRYPOINT ["deploy/entrypoint.sh", "uv", "run", "--project", "src/api", "--no-sync", "uvicorn"]
CMD ["src.api.main:app", "--host", "0.0.0.0", "--port", "9000", "--no-access-log"]
