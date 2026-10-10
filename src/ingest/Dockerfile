# Claim Ledger ingest stage (raw layer). Build from the REPO ROOT:
#   docker build -f src/ingest/Dockerfile -t claimledger-ingest .
# One image, two scripts. They are run as SCRIPTS (not `python -m`): ingest_market.py imports its sibling `ingest_edgar`.
# Credentials (Application Default Credentials) are mounted at run time, never baked in. In compose both services are forced to --dry-run:
# `make run-full` never writes to gs://claimledger. Not built yet unless docs/pipeline.md says so.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/ingest/pyproject.toml src/ingest/uv.lock src/ingest/
RUN uv sync --project src/ingest --frozen --no-dev

COPY src/ingest src/ingest
COPY data/universe data/universe
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

ENTRYPOINT ["deploy/entrypoint.sh", "uv", "run", "--project", "src/ingest", "--no-sync", "python"]
CMD ["src/ingest/ingest_edgar.py", "--help"]
