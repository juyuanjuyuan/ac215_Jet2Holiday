# Claim Ledger predict stage: M2-09 numeric outcome baselines on development (sample profile: the resolver's sample output).
# Build from the REPO ROOT:
#   docker build -f src/predict/Dockerfile -t claimledger-predict .
# src/resolve and src/process are copied because the implied labels use src.resolve.rule.predicate, which imports src.process.fiscal and
# src.process.xbrl; their own dependencies are not installed (the imported modules need only numpy and pandas, which src/predict declares).
# Build state: docs/pipeline.md.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/predict/pyproject.toml src/predict/uv.lock src/predict/
RUN uv sync --project src/predict --frozen --no-dev

COPY src/predict src/predict
COPY src/resolve src/resolve
COPY src/process src/process
COPY --chmod=755 deploy/entrypoint.sh deploy/entrypoint.sh

ENTRYPOINT ["deploy/entrypoint.sh", "uv", "run", "--project", "src/predict", "--no-sync", "python", "-m", "src.predict.run"]
