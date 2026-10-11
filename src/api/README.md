# api (skeleton)

**Status: skeleton from M2-01.** The service exists so that `docker-compose.yml` can run and health-check it; it serves **no claims, verdicts or predictions**. The endpoints (companies, claims, verdicts) are M2-07.2
(`docs/plans/milestone2/07-app-skeleton.md`, owner not assigned) and they read the cached outcome predictions of M2-09 and the XBRL actuals of M2-06, which do not exist yet.

What it does today (`main.py`, FastAPI):
- `GET /health` returns `{"status": "ok", "data_version": ...}`; it is the container's health check.
- `GET /version` returns the build's `code_commit`, the `data_version` line and, for each batch stage, whether it is implemented (read from `out/<stage>/stage_status.json`). It says in its `note` that the API is a skeleton.

Configuration is by environment variables only: `GIT_COMMIT` (a build argument), `DATA_VERSION_API` (the start-up line from `data_versions.yaml`, passed by compose), `STAGE_STATUS_DIR` (default `out`).

- Run: `uv run --project src/api uvicorn src.api.main:app --port 9000` from the repo root, or `make run` for the whole sample stack (api on `localhost:9000`).
- Test: `uv run --project src/api pytest tests/api -q` (offline; 2 tests, `/health` and `/version`).
- Container: `src/api/Dockerfile` (built and run in the sample stack on 2026-10-10, healthy; build state, sizes and the amd64 emulation run: `docs/pipeline.md`). No credentials and no data are baked into the image.
- Data versions: `docs/pipeline.md`. Wording that every page of the real service must carry (not investment advice; a miss is not an accusation of bad faith): AGENTS.md section 5.
