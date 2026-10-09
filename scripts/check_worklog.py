#!/usr/bin/env python3
"""PR gate for the work log: docs/worklog/<handle>/MMDD.md (one file per person per day).

    python scripts/check_worklog.py --base origin/main --branch "$HEAD_REF"     # files changed in HEAD relative to the merge base
    python scripts/check_worklog.py --files src/x.py docs/worklog/me/1009.md --branch me/fix --today 2026-10-09   # explicit list (tests)

Rules (docs/worklog/README.md, AGENTS.md section 2):
  * Doc-only changes (anything under docs/, or any *.md file) need no entry.
  * Otherwise the same change must add or update at least one entry file in the author's own directory.
  * Files under docs/worklog/ (except README.md and TEMPLATE.md) must be docs/worklog/<handle>/MMDD.md with a real month and day.
  * On a branch named <handle>/<something>, every changed entry file must be in docs/worklog/<handle>/ (write only in your own directory).
  * Entry files are never deleted (history).
  * Each changed entry file starts with "# MMDD ..." matching its name, has at least one "## <title>" entry, and every entry has the metadata
    lines "- stage:" and "- status:" (planned | in-progress | done | continued | abandoned) and non-empty "### Goal", "### Plan",
    "### Verification" sections; done needs a real Outcome and Handoff, abandoned an Outcome, continued a Handoff.
  * Warnings only: editing an existing file of an earlier day (days are closed), a future-dated file, refs: that point nowhere.
Standard library only, so it runs in CI without installing anything.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable

WORKLOG = "docs/worklog/"
NOT_ENTRIES = {"docs/worklog/README.md", "docs/worklog/TEMPLATE.md"}
PATH_RE = re.compile(r"^docs/worklog/(?P<handle>[a-z0-9][a-z0-9-]*)/(?P<mm>\d{2})(?P<dd>\d{2})\.md$")
HANDLE_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
STATUSES = ("planned", "in-progress", "done", "continued", "abandoned")
REQUIRED_META = ("stage", "status")
REQUIRED_SECTIONS = ("Goal", "Plan", "Verification")
FENCE = "`" * 3


def is_doc_only(path: str) -> bool:
    return path.startswith("docs/") or path.endswith(".md")


def is_worklog_path(path: str) -> bool:
    return path.startswith(WORKLOG) and path not in NOT_ENTRIES


def parse_path(path: str) -> tuple[str, int, int] | None:
    """(handle, month, day) for a valid entry path, else None. Feb 29 is accepted (the file name has no year)."""
    m = PATH_RE.match(path)
    if not m:
        return None
    mm, dd = int(m.group("mm")), int(m.group("dd"))
    try:
        dt.date(2024, mm, dd)
    except ValueError:
        return None
    return m.group("handle"), mm, dd


def branch_handle(branch: str | None) -> str | None:
    """'alice/process-fix' -> 'alice'. Branches without a '<handle>/' prefix (for example 'main' or 'patch-1') give None."""
    if not branch:
        return None
    b = branch.removeprefix("refs/heads/")
    if "/" not in b:
        return None
    h = b.split("/", 1)[0]
    return h if HANDLE_RE.match(h) else None


def _is_tbd(content: str) -> bool:
    return not content or content.strip("_ \n") == "TBD" or content.startswith("_TBD_")


def _is_placeholder(v: str) -> bool:
    return not v or (v.startswith("<") and v.endswith(">"))


def parse_day_file(text: str) -> tuple[str | None, list[dict]]:
    """Returns (h1 text, entries). Entry = {title, meta, sections}. Headings inside code fences are ignored."""
    h1: str | None = None
    entries: list[dict] = []
    cur: dict | None = None
    sec: str | None = None
    fence = False
    for ln in text.split("\n"):
        if ln.lstrip().startswith(FENCE):
            fence = not fence
        elif not fence:
            m1 = re.match(r"^# (.*\S)\s*$", ln)
            if m1 and h1 is None and cur is None:
                h1 = m1.group(1)
                continue
            m2 = re.match(r"^## (.*\S)\s*$", ln)
            if m2:
                cur = {"title": m2.group(1), "meta": {}, "sections": {}}
                entries.append(cur)
                sec = None
                continue
            m3 = re.match(r"^### (.*\S)\s*$", ln)
            if m3 and cur is not None:
                sec = m3.group(1)
                cur["sections"].setdefault(sec, [])
                continue
        if cur is None:
            continue
        if sec is None:
            mm = re.match(r"^- ([A-Za-z][A-Za-z0-9_-]*):[ \t]*(.*)$", ln)
            if mm and not fence:
                cur["meta"][mm.group(1).lower()] = re.sub(r"[ \t]{2,}#.*$", "", mm.group(2)).strip()
            continue
        cur["sections"][sec].append(ln)
    for e in entries:
        e["sections"] = {k: "\n".join(v).strip() for k, v in e["sections"].items()}
    return h1, entries


def validate_entry_file(path: str, text: str, ref_exists: Callable[[str], bool] | None = None) -> tuple[list[str], list[str]]:
    errs: list[str] = []
    warns: list[str] = []
    parsed = parse_path(path)
    mmdd = f"{parsed[1]:02d}{parsed[2]:02d}" if parsed else None
    h1, entries = parse_day_file(text)
    if h1 is None or (mmdd and h1.split()[0:1] != [mmdd]):
        errs.append(f"{path}: the first line must be '# {mmdd or 'MMDD'} · <handle>' (the day in the file name, then your handle)")
    if not entries:
        errs.append(f"{path}: no '## <title>' entry found (copy docs/worklog/TEMPLATE.md)")
    for e in entries:
        where = f"{path} [{e['title']}]"
        if _is_placeholder(e["title"]):
            errs.append(f"{where}: the entry title is still a placeholder")
        meta, sections = e["meta"], e["sections"]
        for k in REQUIRED_META:
            if _is_placeholder(meta.get(k, "")):
                errs.append(f"{where}: metadata line '- {k}:' is missing or still a placeholder")
        status = meta.get("status", "")
        if status and status not in STATUSES:
            errs.append(f"{where}: status '{status}' must be one of {list(STATUSES)}")
        needed = list(REQUIRED_SECTIONS)
        if status == "done":
            needed += ["Outcome", "Handoff"]
        elif status == "abandoned":
            needed += ["Outcome"]
        elif status == "continued":
            needed += ["Handoff"]
        for s in needed:
            content = sections.get(s)
            if content is None:
                errs.append(f"{where}: missing section '### {s}'")
            elif s in ("Outcome", "Handoff"):
                if _is_tbd(content):
                    errs.append(f"{where}: status is {status} but '### {s}' is empty or still _TBD_")
            elif not content:
                errs.append(f"{where}: section '### {s}' is empty")
        if ref_exists is not None:
            for tok in [t.strip() for t in meta.get("refs", "").split(",")]:
                if tok and tok != "none" and re.match(r"^(M\d-\d\d(\.\d+)?|docs/\S+)$", tok) and not ref_exists(tok):
                    warns.append(f"{where}: refs: '{tok}' does not exist")
    return errs, warns


def evaluate(
    changed: list[str],
    read: Callable[[str], str],
    *,
    deleted: list[str] | None = None,
    branch: str | None = None,
    today: dt.date | None = None,
    exists_on_base: Callable[[str], bool] | None = None,
    ref_exists: Callable[[str], bool] | None = None,
) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a set of changed (added or modified) files. No errors means the check passes."""
    errs: list[str] = []
    warns: list[str] = []
    bh = branch_handle(branch)
    code = sorted(p for p in changed if not is_doc_only(p))
    own: list[tuple[str, int, int]] = []
    for p in sorted(p for p in changed if is_worklog_path(p)):
        parsed = parse_path(p)
        if parsed is None:
            errs.append(f"{p}: work log files must be docs/worklog/<handle>/MMDD.md (lowercase handle, a real month and day); one file per person per day")
            continue
        handle, mm, dd = parsed
        if bh and handle != bh:
            errs.append(f"{p}: branch '{branch}' belongs to '{bh}' but this file is in '{handle}''s directory; write only in docs/worklog/{bh}/ (point to others' work with refs:)")
            continue
        own.append((p, mm, dd))
    for p in sorted(p for p in (deleted or []) if is_worklog_path(p)):
        errs.append(f"{p}: work log files are history and must not be deleted or moved away")
    if code and not own:
        shown = ", ".join(code[:5]) + (f" (+{len(code) - 5} more)" if len(code) > 5 else "")
        mine = f"docs/worklog/{bh}/MMDD.md" if bh else "docs/worklog/<your-handle>/MMDD.md"
        errs.append(
            "this change touches files outside docs/ and *.md but adds or updates no work log entry in your own directory.\n"
            f"  changed: {shown}\n"
            f"  fix: add an entry to {mine} (today's file, create it if needed; template: docs/worklog/TEMPLATE.md, rules: docs/worklog/README.md)"
        )
    for p, mm, dd in own:
        e, w = validate_entry_file(p, read(p), ref_exists)
        errs += e
        warns += w
        if today is not None:
            try:
                day = dt.date(today.year, mm, dd)
            except ValueError:  # Feb 29 in a non-leap year
                continue
            if day > today:
                warns.append(f"{p}: dated {mm:02d}{dd:02d}, which is after today ({today.isoformat()})")
            elif day < today and exists_on_base is not None and exists_on_base(p):
                warns.append(f"{p}: an earlier day's file is being edited; days are closed, so put new work in today's file and point back with refs: (typo fixes are fine)")
    return errs, warns


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def git_changed_files(base: str) -> list[str]:
    # --no-renames: otherwise "delete 1008.md + add a similar 1009.md" shows up as a rename and the deletion is hidden
    return [line for line in _git("diff", "--no-renames", "--name-only", "--diff-filter=d", f"{base}...HEAD").splitlines() if line]


def git_deleted_files(base: str) -> list[str]:
    return [line for line in _git("diff", "--no-renames", "--name-only", "--diff-filter=D", f"{base}...HEAD").splitlines() if line]


def make_ref_exists(root: Path) -> Callable[[str], bool]:
    def exists(tok: str) -> bool:
        m = re.match(r"^M(\d)-(\d\d)(?:\.(\d+))?$", tok)
        if m:
            files = sorted((root / "docs" / "plans" / f"milestone{m.group(1)}").glob(f"{m.group(2)}-*.md"))
            if not files:
                return False
            return m.group(3) is None or f"| {tok} |" in files[0].read_text(encoding="utf-8")
        return (root / tok.split("#", 1)[0]).exists()

    return exists


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--base", help="git ref to diff against, e.g. origin/main")
    g.add_argument("--files", nargs="*", help="explicit changed files (testing)")
    ap.add_argument("--branch", default=os.environ.get("HEAD_REF"), help="PR head branch, e.g. alice/process-fix (default: $HEAD_REF); its prefix is the author's handle")
    ap.add_argument("--today", help="YYYY-MM-DD; default is the date of the HEAD commit with --base, else the local date")
    ap.add_argument("--root", default=".", help="repo root used to read entry files")
    args = ap.parse_args(argv)

    root = Path(args.root)
    deleted: list[str] = []
    exists_on_base: Callable[[str], bool] | None = None
    if args.base:
        changed = git_changed_files(args.base)
        deleted = git_deleted_files(args.base)
        mb = _git("merge-base", args.base, "HEAD").strip()
        exists_on_base = lambda p: subprocess.run(["git", "cat-file", "-e", f"{mb}:{p}"], capture_output=True).returncode == 0  # noqa: E731
        head_day = _git("log", "-1", "--format=%cs", "HEAD").strip()
    else:
        changed = list(args.files)
        head_day = ""
    today = dt.date.fromisoformat(args.today) if args.today else (dt.date.fromisoformat(head_day) if head_day else dt.date.today())

    errs, warns = evaluate(
        changed,
        lambda p: (root / p).read_text(encoding="utf-8"),
        deleted=deleted,
        branch=args.branch,
        today=today,
        exists_on_base=exists_on_base,
        ref_exists=make_ref_exists(root),
    )
    on_github = os.environ.get("GITHUB_ACTIONS") == "true"
    for w in warns:
        print(f"::warning::{w}" if on_github else f"warning: {w}", file=sys.stderr)
    if errs:
        print("worklog-check FAILED", file=sys.stderr)
        for e in errs:
            print(f"::error::{e.replace(chr(10), '%0A')}" if on_github else f"- {e}", file=sys.stderr)
        return 1
    n_entries = sum(1 for p in changed if parse_path(p) and is_worklog_path(p))
    kind = f"{n_entries} work log file(s) valid" if n_entries else "doc-only change, no entry needed"
    print(f"worklog-check ok ({kind}; {len(changed)} changed files; {len(warns)} warning(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
