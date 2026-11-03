# Claim Ledger frontend (SKELETON, M2-01): static files behind nginx on port 3000; /api/ is proxied to API_UPSTREAM
# (the compose api service by default, or the Cloud Run URL: M3-05.6, nginx.conf.template).
# Build from the REPO ROOT: docker build -f src/frontend/Dockerfile -t claimledger-frontend .
# No pyproject.toml: there is no Python in this container. Not built yet unless docs/pipeline.md says so.
FROM nginx:1.27-alpine

ENV API_UPSTREAM=http://api:9000
COPY src/frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY src/frontend/index.html /usr/share/nginx/html/index.html
COPY --chmod=755 src/frontend/05-data-version.sh /docker-entrypoint.d/05-data-version.sh

EXPOSE 3000
