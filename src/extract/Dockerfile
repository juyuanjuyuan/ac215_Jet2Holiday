# Claim Ledger extract stage, credential-free image (M2-01.3, option A). Build from the REPO ROOT:
#   docker build -f src/extract/Dockerfile -t claimledger-extract .
# The default entrypoint is the sample replay (src/extract/replay.py): it checks the committed ext_doc_v1 records against their manifest
# and schema v0 and makes no LLM call. The image has no Claude Code CLI and no credentials, so `src.extract.run run|preflight` cannot work
# in it: ext_doc_v1 was produced on the team's hosts (docs/extraction/shard_runbook.md). Build state: docs/pipeline.md.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/extract/pyproject.toml src/extract/uv.lock src/extract/
RUN uv sync --project src/extract --frozen --no-dev

COPY src/extract src/extract
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

ENTRYPOINT ["deploy/entrypoint.sh", "uv", "run", "--project", "src/extract", "--no-sync", "python", "-m", "src.extract.replay"]
