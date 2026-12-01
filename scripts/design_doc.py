"""Keep docs/design/application-design.md (M4-08, course item C4.1) true to the repository.

Two tables in the document are generated, between `<!-- BEGIN GENERATED: <name> -->` and `<!-- END GENERATED: <name> -->`:
- `api-table` (part 6, M4-08.6): every operation of docs/api/openapi.yaml with its request body and responses;
- `stack-table` (part 3, M4-08.3): per uv project, the Python requirement, the Docker base image and the locked versions of the main
  libraries, read from pyproject.toml, uv.lock and the Dockerfile; for the frontend, from package.json and its Dockerfile.

`check` (the acceptance of plan M4-08) fails when
- a generated table differs from what `write` would produce;
- a compose service named in the document as `compose:<service>` is not a service of docker-compose.yml;
- a stage directory `src/<name>` named in the document does not exist, unless the same line says `planned`;
- a repository path in backticks (a file with an extension, or a directory of two or more segments ending with `/`; a
  single `raw/` is read as a GCS prefix) does not exist;
- a relative Markdown link does not resolve.

Usage, from the repository root:
    python3 scripts/design_doc.py write      # regenerate the tables in place
    python3 scripts/design_doc.py check      # exit 1 and list the problems
Needs only the standard library and pyyaml (the CI scripts job).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
DOC = Path("docs/design/application-design.md")
CONTRACT = Path("docs/api/openapi.yaml")
COMPOSE = Path("docker-compose.yml")

# uv projects shown in the stack table, in pipeline order
PROJECTS = ["src/ingest", "src/audit", "src/process", "src/extract", "src/resolve", "src/predict", "src/eval", "src/api",
            "deploy/vertex/pipeline"]
# the libraries the stack table names when a project locks them
KEY_PACKAGES = ["fastapi", "uvicorn", "pydantic", "pandas", "pyarrow", "numpy", "lightgbm", "tabpfn", "torch", "scikit-learn", "jsonschema",
                "lxml", "google-cloud-storage", "wandb", "kfp", "google-cloud-aiplatform"]
# the frontend packages the stack table names when package.json declares them
FRONTEND_PACKAGES = ["react", "react-router-dom", "vite", "typescript", "vitest", "eslint"]
METHODS = ("get", "post", "put", "patch", "delete")


def _ref_name(schema: dict | None) -> str:
    """A short name for a schema: the $ref's last part, `oneOf [A, B]`, or the type."""
    if not schema:
        return "-"
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[1]
    if "oneOf" in schema:
        return "oneOf [" + ", ".join(_ref_name(s) for s in schema["oneOf"]) + "]"
    return str(schema.get("type", "object"))


def api_table(contract: dict) -> str:
    """Markdown table of every operation in an OpenAPI document."""
    shared = contract.get("components", {}).get("responses", {})
    rows = ["| Method | Path | Summary | Request (body or query) | Responses |", "|---|---|---|---|---|"]
    for path, ops in contract["paths"].items():
        for method in METHODS:
            if method not in ops:
                continue
            op = ops[method]
            body = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
            query = [p["name"] for p in op.get("parameters", []) if p.get("in") == "query"]
            req = _ref_name(body) if body else ("query: " + ", ".join(query) if query else "-")
            resp = []
            for status, r in op.get("responses", {}).items():
                if "$ref" in r:
                    r = shared[r["$ref"].rsplit("/", 1)[1]]
                schema = r.get("content", {}).get("application/json", {}).get("schema")
                resp.append(f"{status} {_ref_name(schema)}")
            summary = op.get("summary", "").replace("|", "\\|")
            rows.append(f"| {method.upper()} | `{path}` | {summary} | {req} | {'; '.join(resp)} |")
    return "\n".join(rows)


def _docker_base(project_dir: Path) -> str:
    """The image names in the FROM lines of the project's Dockerfile, or `-` without one."""
    f = project_dir / "Dockerfile"
    if not f.exists():
        return "-"
    froms = [ln.split()[1] for ln in f.read_text().splitlines() if ln.startswith("FROM ")]
    return ", ".join(froms) if froms else "-"


def stack_table(root: Path) -> str:
    """Markdown table: per uv project, Python requirement, Docker base and locked versions of the key libraries."""
    rows = ["| uv project | Python | Docker base image | Main libraries (locked in `uv.lock`) |", "|---|---|---|---|"]
    for p in PROJECTS:
        d = root / p
        if not (d / "pyproject.toml").exists():
            continue
        project = tomllib.loads((d / "pyproject.toml").read_text())["project"]
        locked = {}
        if (d / "uv.lock").exists():
            locked = {x["name"]: x.get("version", "?") for x in tomllib.loads((d / "uv.lock").read_text()).get("package", [])}
        libs = ", ".join(f"{k} {locked[k]}" for k in KEY_PACKAGES if k in locked) or "-"
        rows.append(f"| `{p}` | {project.get('requires-python', '-')} | {_docker_base(d)} | {libs} |")
    front = root / "src/frontend"
    if (front / "Dockerfile").exists():
        rows.append(f"| `src/frontend` (npm, no uv project) | - | {_docker_base(front)} | {_frontend_libs(front)} |")
    return "\n".join(rows)


def _frontend_libs(front: Path) -> str:
    """The Node requirement and the pinned versions of the main frontend packages, read from package.json."""
    f = front / "package.json"
    if not f.exists():
        return "React app built with Vite, served by nginx (no `package.json`)"
    pkg = json.loads(f.read_text())
    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    parts = [f"node {pkg['engines']['node']}"] if pkg.get("engines", {}).get("node") else []
    parts += [f"{k} {deps[k]}" for k in FRONTEND_PACKAGES if k in deps]
    return ", ".join(parts) + " (`package.json`; locked in `package-lock.json`)"


def _block(name: str) -> re.Pattern:
    return re.compile(rf"(<!-- BEGIN GENERATED: {name} -->\n)(.*?)(<!-- END GENERATED: {name} -->)", re.S)


def render(text: str, root: Path) -> str:
    """The document with both generated blocks rewritten from the repository."""
    tables = {"api-table": api_table(yaml.safe_load((root / CONTRACT).read_text())), "stack-table": stack_table(root)}
    for name, table in tables.items():
        pattern = _block(name)
        if not pattern.search(text):
            raise SystemExit(f"{DOC}: no generated block `{name}`")
        text = pattern.sub(lambda m, t=table: m.group(1) + t + "\n" + m.group(3), text)
    return text


PATH_RX = re.compile(r"`([A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-{}<>]*)+)`")


def problems(text: str, root: Path) -> list[str]:
    out = []
    if render(text, root) != text:
        out.append("a generated table is out of date: run `python3 scripts/design_doc.py write`")
    services = set(yaml.safe_load((root / COMPOSE).read_text())["services"])
    for name in sorted(set(re.findall(r"compose:([a-z0-9_-]+)", text))):
        if name not in services:
            out.append(f"compose service `{name}` is not in {COMPOSE}")
    for n, line in enumerate(text.splitlines(), 1):
        for stage in re.findall(r"\bsrc/([a-z_]+)\b", line):
            if not (root / "src" / stage).is_dir() and "planned" not in line:
                out.append(f"line {n}: `src/{stage}` does not exist and the line does not say planned")
        for path in PATH_RX.findall(line):
            if any(c in path for c in "{}<>") or path.startswith(("gs", "http")) or "*" in path:
                continue
            # a file has an extension; a directory needs two segments (`deploy/cloudrun/`): a single `raw/` is a GCS prefix
            looks_like_file = re.search(r"\.[a-z]{1,5}$", path) or (path.endswith("/") and path.count("/") >= 2)
            if looks_like_file and not (root / path).exists() and "planned" not in line:
                out.append(f"line {n}: `{path}` does not exist")
        for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", line):
            if not link.startswith(("http://", "https://", "mailto:")) and not (root / DOC.parent / link).exists():
                out.append(f"line {n}: link `{link}` does not resolve")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["write", "check"])
    ap.add_argument("--root", type=Path, default=REPO)
    args = ap.parse_args(argv)
    doc = args.root / DOC
    text = doc.read_text()
    if args.command == "write":
        new = render(text, args.root)
        if new != text:
            doc.write_text(new)
        print(f"{DOC}: {'updated' if new != text else 'unchanged'}")
        return 0
    found = problems(text, args.root)
    for p in found:
        print(f"PROBLEM {p}")
    print("ok" if not found else f"{len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
