# Claim Ledger audit stage (ADR-0017 build PR 2).  Build from the REPO ROOT:
#   docker build -f src/audit/Dockerfile -t claimledger-audit .
# Run (ingest_outputs/ holds the committed tables, the referee cache and the run directories; the raw cache and Application
# Default Credentials are mounted, not baked in; SEC_USER_AGENT is passed only when SEC must be asked):
#   docker run --rm -v "$PWD/ingest_outputs:/app/ingest_outputs" -v "<raw cache>:/cache:ro" claimledger-audit \
#       run --run-id <id> --inventory /cache/_inventory_raw.jsonl --cache /cache --offline
# The image carries src/process/config/expectations.yaml as the default expectations template (its hash goes into every manifest).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/audit/pyproject.toml src/audit/uv.lock src/audit/
RUN uv sync --project src/audit --frozen --no-dev

COPY src/audit src/audit
COPY src/process/config/expectations.yaml src/process/config/expectations.yaml
COPY data/universe data/universe
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

ENTRYPOINT ["deploy/entrypoint.sh", "uv", "run", "--project", "src/audit", "--no-sync", "python", "-m", "src.audit.run"]
