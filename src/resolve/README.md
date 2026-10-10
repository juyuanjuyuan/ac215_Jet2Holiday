# resolve (skeleton)

**Status: skeleton from M2-01.** The stage exists so that `docker-compose.yml` can run it; it does **not** resolve claims. The resolver is M2-06
(`docs/plans/milestone2/06-resolver-v0-revenue.md`, owner not assigned). `run.py` reads the sample processed layer, counts rows and writes `stage_status.json` with `"implemented": false`.

- Run: `uv run --project src/resolve python -m src.resolve.run --sample-dir data/sample/processed --out-dir out/resolve`
- Test: `uv run --project src/resolve pytest tests/resolve -q`
- Container: `src/resolve/Dockerfile` (built and run in the sample stack on 2026-10-10; see `docs/pipeline.md` for the build state).
- Data versions: `docs/pipeline.md`. Contract of the real stage: the proposition schema (M2-05) in, `resolved_v0.parquet` out (M2-06.2).
