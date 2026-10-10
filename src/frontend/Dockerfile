# Claim Ledger frontend (SKELETON, M2-01): static files behind nginx on port 3000; /api/ is proxied to the api service.
# Build from the REPO ROOT: docker build -f src/frontend/Dockerfile -t claimledger-frontend .
# No pyproject.toml: there is no Python in this container. Not built yet unless docs/pipeline.md says so.
FROM nginx:1.27-alpine

COPY src/frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY src/frontend/index.html /usr/share/nginx/html/index.html
COPY --chmod=755 src/frontend/05-data-version.sh /docker-entrypoint.d/05-data-version.sh

EXPOSE 3000
