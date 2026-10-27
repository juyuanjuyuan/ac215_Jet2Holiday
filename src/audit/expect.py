"""expectations.yaml for src/process: the template (src/process/config/expectations.yaml) with the derived keys replaced by the
counts this run measured. Only the value of a derived key's own line changes, and only when the value differs, so a run on the
state the template was written for reproduces the template byte for byte. Comments and every other key are kept.
"""
from __future__ import annotations

import re

import yaml


def _key(k: str) -> str:
    return k if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) else f'"{k}"'


def render_value(v) -> str:
    """Flow style, as the template writes it: ints bare, dicts as {a: 1, "10-K": 2}."""
    if isinstance(v, dict):
        return "{" + ", ".join(f"{_key(k)}: {render_value(x)}" for k, x in v.items()) + "}"
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        raise TypeError(f"unsupported value {v!r}")
    return str(v)


def render(template: str, derived: dict) -> tuple[str, dict]:
    """Returns the new text and {key: (template value, derived value)} for every key whose value changed."""
    old = yaml.safe_load(template)
    lines = template.splitlines(keepends=True)
    changed = {}
    for k, v in derived.items():
        if k not in old:
            raise KeyError(f"derived key {k!r} is not in the expectations template")
        if old[k] == v:
            continue
        pat = re.compile(rf"^{re.escape(k)}:[ \t]*(.*?)([ \t]+#.*)?(\r?\n)?$")
        idx = [i for i, ln in enumerate(lines) if pat.match(ln)]
        if len(idx) != 1:
            raise ValueError(f"key {k!r} must be on exactly one top-level line of the template (found {len(idx)})")
        m = pat.match(lines[idx[0]])
        lines[idx[0]] = f"{k}: {render_value(v)}{m.group(2) or ''}{m.group(3) or ''}"
        changed[k] = (old[k], v)
    text = "".join(lines)
    new = yaml.safe_load(text)
    assert {k: new[k] for k in derived} == derived and {k: v for k, v in new.items() if k not in derived} == {
        k: v for k, v in old.items() if k not in derived}, "rendered expectations do not round-trip"
    return text, changed
