"""M5-02.1: every container has a unit-test job in CI (course requirement C5.2, "unit tests across every container").

Finds every Dockerfile in the repository (`Dockerfile`, `Dockerfile.<name>`, `<name>.Dockerfile`) and every `docker-compose.yml`
service that builds one, and checks each against CONTAINERS below: the CI job that tests the code the image runs, and the tests it runs.
It fails (exit 1, the gap named) when
  - a Dockerfile is not in CONTAINERS (a new image needs a line here, and a test job),
  - CONTAINERS names a Dockerfile that no longer exists,
  - a compose service builds a Dockerfile that is not in CONTAINERS,
  - the job is not in `.github/workflows/ci.yml` (a `test` matrix stage, or the job id of another job),
  - the tests are missing (a test file, or a directory with no `test_*.py` / `*.test.ts[x]`).
`tests/scripts/test_containers_tested.py` runs it on the repository, so the `test (scripts)` job fails on any gap. With `--markdown` it
prints the table that `docs/testing.md` section 1 holds between the `containers:start` / `containers:end` markers (the same test checks
that the two agree).

Run (repo root): python3 scripts/check_containers_tested.py [--markdown]      (needs pyyaml, as the `scripts` job has)
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

# Dockerfile -> (CI job, tests, what the image is). Job: "test:<stage>" = a row of the `test` matrix; "job:<id>" = another job of ci.yml.
CONTAINERS: dict[str, tuple[str, str, str]] = {
    "src/api/Dockerfile": ("test:api", "tests/api", "API (compose `api`); also built in CI and run by the `system` job"),
    "deploy/cloudrun/Dockerfile": ("test:api", "tests/api", "API with the serving bundle baked in, for Cloud Run; same code as `src/api`"),
    "deploy/gke/bundle.Dockerfile": ("test:api", "tests/api/test_bundle.py",
                                     "serving bundle only (no code), copied by the GKE api pod's init container (M5-01); "
                                     "the GKE api image is `deploy/cloudrun/Dockerfile --target code`"),
    "src/frontend/Dockerfile": ("job:eslint", "src/frontend/src", "React frontend (compose `frontend`); also built in CI and run by `system`"),
    "src/extract/Dockerfile": ("test:extract", "tests/extract", "extraction sample replay (compose `extract`)"),
    "src/extract/Dockerfile.run": ("test:extract", "tests/extract", "LLM extraction run with the Claude Code CLI"),
    "src/resolve/Dockerfile": ("test:resolve", "tests/resolve", "resolver (compose `resolve`)"),
    "src/predict/Dockerfile": ("test:predict", "tests/predict", "predictor (compose `predict`)"),
    "src/predict/Dockerfile.train": ("test:predict", "tests/predict", "training image of the Vertex AI pipeline (`steps.py`)"),
    "src/ingest/Dockerfile": ("test:ingest", "tests/ingest", "ingest (compose `ingest-edgar`, `ingest-market`)"),
    "src/process/Dockerfile": ("test:process", "tests/process", "processed layer (compose `process`)"),
    "src/audit/Dockerfile": ("test:audit", "tests/audit", "raw-layer audit"),
    "deploy/versions.Dockerfile": ("test:scripts", "tests/scripts/test_data_versions.py",
                                   "`make versions` helper: runs `scripts/data_version_line.py` (compose `versions`)"),
    "deploy/refresh/Dockerfile": ("test:scripts", "tests/scripts/test_weekly_refresh.py",
                                  "weekly refresh (M5-04.9): the decisions of `scripts/weekly_refresh.py`; it runs the stages, whose jobs test "
                                  "their code; `refresh.sh` and `label_gate.py` themselves have no test"),
}

SKIP_DIRS = {".git", "node_modules", ".venv", "out", "ingest_outputs"}


def find_dockerfiles(root: Path) -> list[str]:
    found = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]   # prune: local data and environments are large
        for name in files:
            if name.endswith(".dockerignore"):
                continue
            if name == "Dockerfile" or name.startswith("Dockerfile.") or name.endswith(".Dockerfile"):
                found.append((Path(d) / name).relative_to(root).as_posix())
    return sorted(found)


def compose_dockerfiles(root: Path) -> dict[str, str]:
    """compose service -> the Dockerfile it builds (repo-relative), for services with a build section."""
    path = root / "docker-compose.yml"
    if not path.is_file():
        return {}
    services = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("services", {}) or {}
    out = {}
    for name, svc in services.items():
        build = (svc or {}).get("build")
        if isinstance(build, str):
            out[name] = (Path(build) / "Dockerfile").as_posix().removeprefix("./")
        elif isinstance(build, dict):
            ctx = Path(build.get("context", "."))
            out[name] = (ctx / build.get("dockerfile", "Dockerfile")).as_posix().removeprefix("./")
    return out


def ci_jobs(root: Path) -> tuple[set[str], dict[str, str]]:
    """The `test` matrix stages and {job id: job name} of ci.yml."""
    wf = yaml.safe_load((root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    jobs = wf.get("jobs", {})
    stages = {row["stage"] for row in jobs.get("test", {}).get("strategy", {}).get("matrix", {}).get("include", [])}
    return stages, {jid: (j or {}).get("name", jid) for jid, j in jobs.items()}


def has_tests(path: Path) -> bool:
    if path.is_file():
        return True
    if not path.is_dir():
        return False
    return any(path.rglob("test_*.py")) or any(p for p in path.rglob("*.test.*") if "node_modules" not in p.parts)


def job_label(job: str, names: dict[str, str]) -> str:
    kind, _, key = job.partition(":")
    return f"test ({key})" if kind == "test" else names.get(key, key)


@dataclass
class Result:
    gaps: list[str]
    rows: list[tuple[str, str, str, str]]   # dockerfile, job label, tests, note


def check(root: Path, containers: dict[str, tuple[str, str, str]] = CONTAINERS) -> Result:
    gaps: list[str] = []
    found = find_dockerfiles(root)
    stages, names = ci_jobs(root)
    for d in found:
        if d not in containers:
            gaps.append(f"{d}: no CI test job is mapped to this Dockerfile (add it to CONTAINERS in scripts/check_containers_tested.py)")
    for d in sorted(set(containers) - set(found)):
        gaps.append(f"{d}: in CONTAINERS but the file does not exist")
    for svc, d in sorted(compose_dockerfiles(root).items()):
        if d not in containers:
            gaps.append(f"compose service {svc}: builds {d}, which has no CI test job")
    rows = []
    for d in sorted(containers):
        job, tests, note = containers[d]
        kind, _, key = job.partition(":")
        if kind == "test" and key not in stages:
            gaps.append(f"{d}: job test ({key}) is not in the test matrix of ci.yml")
        elif kind == "job" and key not in names:
            gaps.append(f"{d}: job {key} is not in ci.yml")
        elif kind not in ("test", "job"):
            gaps.append(f"{d}: job {job!r} is neither test:<stage> nor job:<id>")
        if not has_tests(root / tests):
            gaps.append(f"{d}: {tests} has no tests")
        rows.append((d, job_label(job, names), tests, note))
    return Result(gaps, rows)


def markdown(rows: list[tuple[str, str, str, str]]) -> str:
    lines = ["| Container (Dockerfile) | CI job that tests it | Tests | What it is |", "|---|---|---|---|"]
    lines += [f"| `{d}` | `{job}` | `{tests}` | {note} |" for d, job, tests, note in rows]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--markdown", action="store_true", help="print the table for docs/testing.md section 1")
    args = ap.parse_args(argv)
    res = check(args.root)
    if args.markdown:
        sys.stdout.write(markdown(res.rows))
    for g in res.gaps:
        print(f"GAP {g}", file=sys.stderr)
    if res.gaps:
        return 1
    if not args.markdown:
        print(f"containers ok: {len(res.rows)} Dockerfiles, each with a CI test job and tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
