# Claim Ledger processed/ layer.  Build from the REPO ROOT:
#   docker build -f src/process/Dockerfile -t claimledger-process .
# Run (the raw cache, audit artifacts and Application Default Credentials are mounted, not baked in):
#   docker run --rm -v "$PWD/ingest_outputs:/app/ingest_outputs" \
#       -v "$HOME/.config/gcloud:/root/.config/gcloud:ro" claimledger-process --stage all --run-id <id>
# It has NOT been built or run yet unless docs/pipeline.md says so (M2-01.6).  The entrypoint wrapper prints the container's
# DATA_VERSION line first (DATA_VERSION_VAR, deploy/entrypoint.sh); `upload` is a separate explicit stage and is never part of `make run-full`.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/process/pyproject.toml src/process/uv.lock src/process/
RUN uv sync --project src/process --frozen --no-dev

COPY src/process src/process
COPY data/universe data/universe
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

ENTRYPOINT ["deploy/entrypoint.sh", "uv", "run", "--project", "src/process", "--no-sync", "python", "-m", "src.process.run"]
