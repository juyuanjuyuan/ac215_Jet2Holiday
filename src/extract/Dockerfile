# Claim Ledger extract stage (M2-05 baselines). Build from the REPO ROOT:
#   docker build -f src/extract/Dockerfile -t claimledger-extract .
# Run. The processed-run copy and the Hugging Face model cache are mounted, not baked in: the FinBERT-FLS weights are
# downloaded on first use into the mounted cache and never enter the image (src/extract/README.md, "B1").
#   docker run --rm -v "$PWD/ingest_outputs:/app/ingest_outputs" -v "$HOME/.cache/huggingface:/root/.cache/huggingface" \
#       claimledger-extract --run-id <id> --baselines b0,b1
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv HF_HUB_DISABLE_TELEMETRY=1
RUN pip install --no-cache-dir uv==0.12.5

WORKDIR /app
COPY src/extract/pyproject.toml src/extract/uv.lock src/extract/
# CPU-only torch on Linux (pyproject: tool.uv.sources -> download.pytorch.org/whl/cpu)
RUN uv sync --project src/extract --frozen --no-dev --extra finbert

COPY src/extract src/extract

ENTRYPOINT ["uv", "run", "--project", "src/extract", "--no-sync", "python", "-m", "src.extract.run"]
