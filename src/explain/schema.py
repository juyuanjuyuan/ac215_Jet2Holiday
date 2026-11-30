"""The `Explanation` JSON schema (M4-10.1): contract 1.4.0's `Explanation` (`docs/api/openapi.yaml`, ADR-0048) with its references
inlined under `$defs`, so the explain stage validates what the API serves without importing the API.

`python -m src.explain.schema write` regenerates `src/explain/schema/explanation.schema.json`; `tests/explain/test_schema.py` fails when
the committed file and the contract differ.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
OPENAPI = REPO / "docs/api/openapi.yaml"
SCHEMA_FILE = Path(__file__).resolve().parent / "schema" / "explanation.schema.json"


def _refs(o, out: set[str]) -> None:
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "$ref":
                out.add(v.rsplit("/", 1)[-1])
            _refs(v, out)
    elif isinstance(o, list):
        for v in o:
            _refs(v, out)


def _rewrite(o):
    if isinstance(o, dict):
        return {k: (v.replace("#/components/schemas/", "#/$defs/") if k == "$ref" else _rewrite(v))
                for k, v in o.items() if not k.startswith("x-")}
    if isinstance(o, list):
        return [_rewrite(v) for v in o]
    return o


def from_openapi(path: Path = OPENAPI) -> dict:
    spec = yaml.safe_load(path.read_text())
    schemas = spec["components"]["schemas"]
    names: set[str] = set()
    _refs(schemas["Explanation"], names)
    while True:
        more = set(names)
        for n in names:
            _refs(schemas[n], more)
        if more == names:
            break
        names = more
    out = {"$schema": "https://json-schema.org/draft/2020-12/schema",
           "$id": "explanation.schema.json",
           "title": f"Explanation (contract {spec['info']['version']}, M4-10.1)",
           **_rewrite(schemas["Explanation"]),
           "$defs": {n: _rewrite(schemas[n]) for n in sorted(names)}}
    return out


def load() -> dict:
    return json.loads(SCHEMA_FILE.read_text())


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv != ["write"]:
        print("usage: python -m src.explain.schema write")
        return 2
    SCHEMA_FILE.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_FILE.write_text(json.dumps(from_openapi(), indent=2) + "\n")
    print(f"wrote {SCHEMA_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
