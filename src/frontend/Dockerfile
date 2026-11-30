# Claim Ledger frontend (M4-06.7): the React app built with Vite, served by nginx on port 3000; /api/ is proxied to API_UPSTREAM
# (the compose api service by default, or the Cloud Run URL: M3-05.6, nginx.conf.template), so the page calls the API on its own origin.
# Build from the REPO ROOT: docker build -f src/frontend/Dockerfile -t claimledger-frontend .

FROM node:22-alpine AS build
WORKDIR /app
COPY src/frontend/package.json src/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY src/frontend/index.html src/frontend/tsconfig.json src/frontend/vite.config.ts ./
COPY src/frontend/src ./src
RUN npm run build

FROM nginx:1.27-alpine
ENV API_UPSTREAM=http://api:9000
COPY src/frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
COPY --chmod=755 src/frontend/05-data-version.sh /docker-entrypoint.d/05-data-version.sh
EXPOSE 3000
