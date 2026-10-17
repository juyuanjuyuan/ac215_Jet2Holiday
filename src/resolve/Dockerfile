# Claim Ledger resolve stage: resolver v0 (M2-06). Build from the REPO ROOT:
#   docker build -f src/resolve/Dockerfile -t claimledger-resolve .
# src/process is copied because the resolver reads XBRL facts through src.process.xbrl.as_of; its own dependencies are not installed
# (the imported modules need only numpy and pandas, which src/resolve declares). Build state: docs/pipeline.md.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/resolve/pyproject.toml src/resolve/uv.lock src/resolve/
RUN uv sync --project src/resolve --frozen --no-dev

COPY src/resolve src/resolve
COPY src/process src/process
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

ENTRYPOINT ["deploy/entrypoint.sh", "uv", "run", "--project", "src/resolve", "--no-sync", "python", "-m", "src.resolve.run"]
