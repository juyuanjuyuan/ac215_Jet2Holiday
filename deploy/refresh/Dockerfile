# M5-04.9: the weekly refresh image (deploy/refresh/refresh.sh). One image holds every stage's environment, the Claude Code CLI (used
# with longtimenos' Claude Code token passed at run time, never in the image), gcloud and the Docker CLI (it builds the API image through the VM's Docker socket).
# Build it from a git archive of a commit, never from a working tree with local data (deploy/refresh/setup.sh build):
#   deploy/refresh/setup.sh build <commit>   (a builder VM: Cloud Build is refused in this project)
# No credential is in the image: the VM's service account authenticates gcloud, the bucket and Vertex AI; the SEC contact comes from
# Secret Manager at start (ADR-0017 as amended 2026-11-24).
FROM python:3.13-slim-bookworm

ARG GIT_COMMIT=unknown
ARG CLAUDE_CODE_VERSION=2.1.321
ENV GIT_COMMIT=${GIT_COMMIT} UV_LINK_MODE=copy UV_PYTHON_INSTALL_DIR=/opt/python PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1

RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates curl gnupg git libgomp1 \
 && install -m 0755 -d /etc/apt/keyrings \
 && curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg | gpg --dearmor -o /etc/apt/keyrings/cloud.google.gpg \
 && echo "deb [signed-by=/etc/apt/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" > /etc/apt/sources.list.d/google-cloud-sdk.list \
 && curl -fsSL https://download.docker.com/linux/debian/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg \
 && echo "deb [signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/debian bookworm stable" > /etc/apt/sources.list.d/docker.list \
 && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - > /dev/null \
 && apt-get install -y -qq --no-install-recommends google-cloud-cli docker-ce-cli docker-buildx-plugin nodejs \
 && npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} && npm cache clean --force \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /usr/local/bin/uv
RUN uv python install 3.13.15

WORKDIR /app
COPY . /app
# one environment per stage, as each stage's own lock file says (TabPFN in predict's research group)
# src/api with its dev group: the bundle builder (deploy.sh bundle) imports src.resolve.split, which needs pandas (test run 9)
RUN for p in src/ingest src/audit src/process src/extract src/resolve; do uv sync -q --project $p --frozen --no-dev --python 3.13.15 || exit 1; done \
 && uv sync -q --project src/api --frozen --python 3.13.15 \
 && uv sync -q --project src/predict --frozen --no-dev --group research --python 3.13.15 \
 && uv run --no-project --with pyyaml python -c "import yaml" \
 && git config --global --add safe.directory /app
ENV UV_NO_SYNC=1
ENTRYPOINT ["bash", "deploy/refresh/refresh.sh"]
