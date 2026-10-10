# frontend (skeleton)

**Status: skeleton from M2-01.** One static page behind nginx that shows the container can reach the API container. It shows **no claims, verdicts or predictions**; the pages (company x metric family x horizon, next to the peer base rate, with the source text) are M2-07
(`docs/plans/milestone2/07-app-skeleton.md`, owner not assigned) and React comes in M4-06. There is no Python here, so no `pyproject.toml`, no `uv.lock` and no unit test.

Files:
- `index.html` calls `/api/health` and `/api/version` and prints the answers (or the error). Its footer already carries the required wording: not investment advice, a miss is not an accusation of bad faith, sample data only.
- `nginx.conf` listens on port 3000, serves the page and proxies `/api/` to `http://api:9000/` (same origin, so no CORS).
- `05-data-version.sh` prints the container's `DATA_VERSION` line at start-up, like the other containers.

- Run: `make run` (frontend on `localhost:3000`; it waits for the API to be healthy).
- Container: `src/frontend/Dockerfile` (`nginx:1.27-alpine`; built and run in the sample stack on 2026-10-10, healthy, `/` and `/api/health` answer 200; build state and sizes: `docs/pipeline.md`).
- Check by hand: `curl -s localhost:3000/api/health` returns the API's `{"status": "ok", ...}` through nginx.
