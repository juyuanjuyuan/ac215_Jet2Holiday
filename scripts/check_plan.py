#!/usr/bin/env python3
"""PR gate: a change outside docs/ and *.md must come with a valid plan file in docs/plans/.

    python scripts/check_plan.py --base origin/main          # files changed in HEAD relative to the merge base
    python scripts/check_plan.py --files src/x.py docs/plans/2026-10-03-me-fix.md   # explicit list (for tests)

Rules (see skills/1-plan-first.md):
  * Doc-only changes (anything under docs/, or any *.md file) need no plan.
  * Otherwise at least one added or modified docs/plans/<file>.md (not TEMPLATE.md) must be in the same change.
  * Every plan file in the change must be named YYYY-MM-DD-<handle>-<slug>.md, have a front-matter block with
    title/owner/stage/status/created, a valid status, and the sections Goal, Plan, Verification.
  * A plan with status `done` must have a real Outcome and Handoff (not left as _TBD_).
Standard library only, so it runs in CI without installing anything.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable

PLANS_DIR = "docs/plans/"
NOT_PLANS = {"docs/plans/TEMPLATE.md", "docs/plans/README.md"}
STATUSES = {"draft", "in-progress", "done", "abandoned"}
REQUIRED_KEYS = ("title", "owner", "stage", "status", "created")
REQUIRED_SECTIONS = ("Goal", "Plan", "Verification")
FILENAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*\.md$")


def is_doc_only(path: str) -> bool:
    return path.startswith("docs/") or path.endswith(".md")


def is_plan(path: str) -> bool:
    return path.startswith(PLANS_DIR) and path.endswith(".md") and path not in NOT_PLANS and "/" not in path[len(PLANS_DIR):]


def split_front_matter(text: str) -> tuple[dict[str, str], str] | None:
    """Returns (keys, body) or None if the file does not start with a `---` block. Values are kept as written, comments stripped."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None
    keys: dict[str, str] = {}
    for line in lines[1:end]:
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            keys[k.strip()] = re.sub(r"\s+#.*$", "", v).strip()
    return keys, "\n".join(lines[end + 1:])


def section(body: str, name: str) -> str | None:
    """Text under `## <name>` up to the next `## ` heading, or None if the heading is missing."""
    m = re.search(rf"^##[ \t]+{re.escape(name)}[ \t]*$", body, flags=re.MULTILINE)
    if not m:
        return None
    rest = body[m.end():]
    nxt = re.search(r"^##[ \t]+\S", rest, flags=re.MULTILINE)
    return (rest[:nxt.start()] if nxt else rest).strip()


def validate_plan(path: str, text: str) -> list[str]:
    errs: list[str] = []
    name = path.rsplit("/", 1)[-1]
    if not FILENAME_RE.match(name):
        errs.append(f"{path}: file name must be YYYY-MM-DD-<handle>-<slug>.md (lowercase, hyphens)")
    fm = split_front_matter(text)
    if fm is None:
        return errs + [f"{path}: must start with a '---' front-matter block (copy docs/plans/TEMPLATE.md)"]
    keys, body = fm
    for k in REQUIRED_KEYS:
        v = keys.get(k, "")
        if not v or (v.startswith("<") and v.endswith(">")):
            errs.append(f"{path}: front matter key '{k}' is missing or still a placeholder")
    if keys.get("status") and keys["status"] not in STATUSES:
        errs.append(f"{path}: status '{keys['status']}' must be one of {sorted(STATUSES)}")
    for s in REQUIRED_SECTIONS:
        content = section(body, s)
        if content is None:
            errs.append(f"{path}: missing section '## {s}'")
        elif not content:
            errs.append(f"{path}: section '## {s}' is empty")
    if keys.get("status") == "done":
        for s in ("Outcome", "Handoff"):
            content = section(body, s)
            if not content or content.strip("_ \n") == "TBD" or content.startswith("_TBD_"):
                errs.append(f"{path}: status is done but '## {s}' is empty or still _TBD_")
    return errs


def evaluate(changed: list[str], read: Callable[[str], str]) -> list[str]:
    """All problems for a set of changed (added or modified) files. Empty list means the check passes."""
    work = sorted(p for p in changed if not is_doc_only(p))
    plans = sorted(p for p in changed if is_plan(p))
    errs: list[str] = []
    if work and not plans:
        shown = ", ".join(work[:5]) + (f" (+{len(work) - 5} more)" if len(work) > 5 else "")
        errs.append(
            "this change touches files outside docs/ and *.md but adds or updates no plan in docs/plans/.\n"
            f"  changed: {shown}\n"
            "  fix: copy docs/plans/TEMPLATE.md to docs/plans/YYYY-MM-DD-<handle>-<slug>.md and fill it in (see skills/1-plan-first.md)"
        )
    for p in plans:
        errs.extend(validate_plan(p, read(p)))
    return errs


def git_changed_files(base: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=d", f"{base}...HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--base", help="git ref to diff against, e.g. origin/main")
    g.add_argument("--files", nargs="*", help="explicit changed files (testing)")
    ap.add_argument("--root", default=".", help="repo root used to read plan files")
    args = ap.parse_args(argv)

    root = Path(args.root)
    changed = git_changed_files(args.base) if args.base else list(args.files)
    errs = evaluate(changed, lambda p: (root / p).read_text(encoding="utf-8"))
    if errs:
        on_github = os.environ.get("GITHUB_ACTIONS") == "true"
        print("plan-check FAILED", file=sys.stderr)
        for e in errs:
            print(f"::error::{e.replace(chr(10), '%0A')}" if on_github else f"- {e}", file=sys.stderr)
        return 1
    kind = "plan present" if any(is_plan(p) for p in changed) else "doc-only change, no plan needed"
    print(f"plan-check ok ({kind}; {len(changed)} changed files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
