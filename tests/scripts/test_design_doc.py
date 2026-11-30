"""scripts/design_doc.py (M4-08.2/.3/.6): the generated API and stack tables of docs/design/application-design.md, and the check that
every compose service, stage directory, repository path and relative link the document names exists. Offline; synthetic trees in
tmp_path, plus one run of `check` on the repository itself."""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("design_doc", REPO / "scripts" / "design_doc.py")
dd = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = dd
_spec.loader.exec_module(dd)

CONTRACT = {
    "paths": {
        "/v1/things": {"get": {"summary": "List | things", "parameters": [{"name": "limit", "in": "query"}],
                               "responses": {"200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/ThingList"}}}},
                                             "404": {"$ref": "#/components/responses/NotFound"}}}},
        "/v1/do": {"post": {"summary": "Do", "requestBody": {"content": {"application/json": {"schema": {
                                "oneOf": [{"$ref": "#/components/schemas/A"}, {"$ref": "#/components/schemas/B"}]}}}},
                            "responses": {"200": {"content": {"application/json": {"schema": {"type": "object"}}}}}}},
    },
    "components": {"responses": {"NotFound": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}}}},
}

DOC_TEMPLATE = """# Doc
Service compose:api and `src/api/` and [link](../../docs/x.md).
<!-- BEGIN GENERATED: stack-table -->
<!-- END GENERATED: stack-table -->
<!-- BEGIN GENERATED: api-table -->
<!-- END GENERATED: api-table -->
"""


def test_api_table_rows():
    table = dd.api_table(CONTRACT)
    lines = table.splitlines()
    assert lines[0].startswith("| Method | Path |")
    assert "| GET | `/v1/things` | List \\| things | query: limit | 200 ThingList; 404 Error |" in lines
    assert "| POST | `/v1/do` | Do | oneOf [A, B] | 200 object |" in lines


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    (tmp_path / "docs/api").mkdir(parents=True)
    (tmp_path / "docs/design").mkdir(parents=True)
    (tmp_path / "docs/x.md").write_text("x")
    (tmp_path / "docs/api/openapi.yaml").write_text(__import__("yaml").safe_dump(CONTRACT))
    (tmp_path / "docker-compose.yml").write_text("services:\n  api: {}\n  frontend: {}\n")
    api = tmp_path / "src/api"
    api.mkdir(parents=True)
    (api / "pyproject.toml").write_text('[project]\nname = "api"\nrequires-python = ">=3.12"\n')
    (api / "uv.lock").write_text('[[package]]\nname = "fastapi"\nversion = "1.2.3"\n\n[[package]]\nname = "other"\nversion = "9"\n')
    (api / "Dockerfile").write_text("FROM python:3.13-slim AS build\nRUN true\n")
    (tmp_path / dd.DOC).write_text(DOC_TEMPLATE)
    return tmp_path


def test_stack_table_reads_lock_and_dockerfile(tree: Path):
    table = dd.stack_table(tree)
    assert "| `src/api` | >=3.12 | python:3.13-slim | fastapi 1.2.3 |" in table
    assert "other" not in table


def test_stack_table_reads_frontend_package_json(tree: Path):
    front = tree / "src/frontend"
    front.mkdir(parents=True)
    (front / "Dockerfile").write_text("FROM node:22-alpine AS build\nFROM nginx:1.27-alpine\n")
    (front / "package.json").write_text(__import__("json").dumps({
        "engines": {"node": ">=22"},
        "dependencies": {"react": "18.3.1", "left-pad": "1.0.0"},
        "devDependencies": {"vite": "5.4.21", "typescript": "5.6.3"},
    }))
    row = dd.stack_table(tree).splitlines()[-1]
    assert row.startswith("| `src/frontend` (npm, no uv project) | - | node:22-alpine, nginx:1.27-alpine | node >=22, react 18.3.1, ")
    assert "vite 5.4.21, typescript 5.6.3" in row
    assert "left-pad" not in row


def test_write_then_check_is_clean_and_idempotent(tree: Path):
    assert dd.main(["check", "--root", str(tree)]) == 1      # tables empty: stale
    assert dd.main(["write", "--root", str(tree)]) == 0
    first = (tree / dd.DOC).read_text()
    assert dd.main(["write", "--root", str(tree)]) == 0
    assert (tree / dd.DOC).read_text() == first
    assert dd.main(["check", "--root", str(tree)]) == 0


@pytest.mark.parametrize("edit, expected", [
    (("compose:api", "compose:apix"), "compose service `apix`"),
    (("`src/api/`", "`src/nope/x.py`"), "`src/nope` does not exist"),
    (("`src/api/`", "`docs/missing/file.md`"), "`docs/missing/file.md` does not exist"),
    (("../../docs/x.md", "../../docs/y.md"), "link `../../docs/y.md` does not resolve"),
])
def test_check_reports_each_kind_of_problem(tree: Path, edit, expected):
    dd.main(["write", "--root", str(tree)])
    doc = tree / dd.DOC
    doc.write_text(doc.read_text().replace(*edit))
    found = dd.problems(doc.read_text(), tree)
    assert any(expected in p for p in found), found


def test_planned_stage_and_gcs_prefix_are_allowed(tree: Path):
    dd.main(["write", "--root", str(tree)])
    doc = tree / dd.DOC
    doc.write_text(doc.read_text() + "\n`src/explain` (planned) and the `raw/` prefix.\n")
    assert dd.problems(doc.read_text(), tree) == []


def test_stale_table_is_reported(tree: Path):
    dd.main(["write", "--root", str(tree)])
    (tree / "src/api/uv.lock").write_text('[[package]]\nname = "fastapi"\nversion = "2.0.0"\n')
    assert any("out of date" in p for p in dd.problems((tree / dd.DOC).read_text(), tree))


def test_repository_document_passes():
    assert dd.problems((REPO / dd.DOC).read_text(), REPO) == []
