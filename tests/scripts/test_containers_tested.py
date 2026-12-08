"""scripts/check_containers_tested.py (M5-02.1): every Dockerfile and every compose service that builds one maps to a CI job that exists
in ci.yml and to tests that exist. The repository itself must pass (so `test (scripts)` fails on a new, unmapped image), and the table in
docs/testing.md section 1 must equal the script's output. Synthetic repositories in tmp_path for each kind of gap."""
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_containers_tested", REPO / "scripts" / "check_containers_tested.py")
cc = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = cc  # dataclasses resolve annotations through sys.modules
_spec.loader.exec_module(cc)

CI = """name: ci
on: [pull_request]
jobs:
  eslint:
    name: frontend (eslint, vitest)
    runs-on: ubuntu-latest
    steps: []
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        include:
          - { stage: api, project: src/api, cov: src/api, gate: 70 }
    steps: []
"""
COMPOSE = """services:
  api:
    build:
      context: .
      dockerfile: src/api/Dockerfile
  tool:
    image: busybox
"""
MAP = {
    "src/api/Dockerfile": ("test:api", "tests/api", "API"),
    "src/frontend/Dockerfile": ("job:eslint", "src/frontend/src", "frontend"),
}


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for f, text in {
        ".github/workflows/ci.yml": CI,
        "docker-compose.yml": COMPOSE,
        "src/api/Dockerfile": "FROM python:3.13-slim\n",
        "src/api/Dockerfile.dockerignore": "*\n",
        "src/frontend/Dockerfile": "FROM node:22\n",
        "src/frontend/src/App.test.tsx": "test('x', () => {})\n",
        "src/frontend/node_modules/pkg/Dockerfile": "FROM scratch\n",   # pruned
        "tests/api/test_main.py": "def test_x():\n    pass\n",
    }.items():
        p = root / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def test_a_complete_synthetic_repo_has_no_gap(tmp_path):
    res = cc.check(_repo(tmp_path), MAP)
    assert res.gaps == []
    assert [r[1] for r in res.rows] == ["test (api)", "frontend (eslint, vitest)"]


def test_a_new_dockerfile_without_a_job_is_a_gap(tmp_path):
    root = _repo(tmp_path)
    (root / "deploy").mkdir()
    (root / "deploy" / "gke.Dockerfile").write_text("FROM x\n", encoding="utf-8")
    (root / "src" / "api" / "Dockerfile.worker").write_text("FROM x\n", encoding="utf-8")
    gaps = cc.check(root, MAP).gaps
    assert any(g.startswith("deploy/gke.Dockerfile: no CI test job") for g in gaps)
    assert any(g.startswith("src/api/Dockerfile.worker: no CI test job") for g in gaps)


def test_a_compose_service_with_an_unmapped_dockerfile_is_a_gap(tmp_path):
    root = _repo(tmp_path)
    (root / "docker-compose.yml").write_text(COMPOSE + "  worker:\n    build: src/worker\n", encoding="utf-8")
    gaps = cc.check(root, MAP).gaps
    assert "compose service worker: builds src/worker/Dockerfile, which has no CI test job" in gaps


def test_a_job_missing_from_ci_or_missing_tests_is_a_gap(tmp_path):
    root = _repo(tmp_path)
    bad = {**MAP, "src/api/Dockerfile": ("test:apix", "tests/none", "API"), "src/frontend/Dockerfile": ("job:web", "src/frontend/src", "")}
    gaps = cc.check(root, bad).gaps
    assert "src/api/Dockerfile: job test (apix) is not in the test matrix of ci.yml" in gaps
    assert "src/api/Dockerfile: tests/none has no tests" in gaps
    assert "src/frontend/Dockerfile: job web is not in ci.yml" in gaps


def test_a_mapped_dockerfile_that_is_gone_is_a_gap(tmp_path):
    root = _repo(tmp_path)
    gaps = cc.check(root, {**MAP, "src/old/Dockerfile": ("test:api", "tests/api", "")}).gaps
    assert "src/old/Dockerfile: in CONTAINERS but the file does not exist" in gaps


def test_the_repository_has_a_test_job_for_every_container(capsys):
    assert cc.main(["--root", str(REPO)]) == 0, capsys.readouterr().err
    assert "containers ok:" in capsys.readouterr().out


def test_docs_testing_md_holds_the_current_table():
    text = (REPO / "docs" / "testing.md").read_text(encoding="utf-8")
    start, end = "<!-- containers:start -->\n", "<!-- containers:end -->"
    assert start in text and end in text, "docs/testing.md section 1 needs the containers markers"
    table = text.split(start, 1)[1].split(end, 1)[0]
    assert table == cc.markdown(cc.check(REPO).rows), (
        "docs/testing.md is stale: replace the table with `python3 scripts/check_containers_tested.py --markdown`")
