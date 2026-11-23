"""CI scope (M4-07.10): which jobs of `.github/workflows/ci.yml` run for an event, and the one result check that branch protection requires.

`scope` decides from the event and the files the change touches:
  lint  ruff. Runs unless the change is Markdown only; drafts included.
  full  every other job (ESLint, the stage tests with coverage, the image builds, the report). Runs as `lint`, except for a draft pull
        request; marking the PR ready for review (`ready_for_review`) starts the full run.
"Markdown only" means every changed path ends in `.md`. That is narrower than the work log's doc-only rule (docs/ or *.md,
scripts/check_worklog.py) on purpose: files under docs/ that are not Markdown are read by tests or built into images
(docs/api/openapi.yaml by tests/api and both API images; docs/evidence/m4/... by tests/resolve). When the changed files cannot be known
(no base: workflow_dispatch, a new branch; an empty diff; git fails) everything runs.

`result` judges the jobs from `toJSON(needs)` of the `ci result` job. It fails when a job failed or was cancelled, or when a job that
scope ran did not succeed. A job that scope skipped is fine. Branch protection (M4-07.7) requires this check and `worklog-check` only:
a skipped matrix job never reports its per-entry check names, so requiring `test (api)` would block every Markdown-only PR.

Standard library only (the worklog-check job runs the tests of scripts/ with pytest and pyyaml only).
Run (repo root):
  python3 scripts/ci_scope.py scope --event pull_request --draft false --base origin/main --head HEAD
  NEEDS_JSON='{"scope": {...}, ...}' python3 scripts/ci_scope.py result
Both write `key=value` lines to $GITHUB_OUTPUT and Markdown to $GITHUB_STEP_SUMMARY when those are set, and print to stdout otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass

LINT_JOBS = ("lint",)  # every other job except scope itself is a full job


@dataclass(frozen=True)
class Scope:
    lint: bool
    full: bool
    reason: str


def markdown_only(files: list[str]) -> bool:
    return bool(files) and all(f.endswith(".md") for f in files)


def changed_files(base: str, head: str = "HEAD") -> list[str] | None:
    """Paths changed between the merge base of `base` and `head`, deletions included; None when that cannot be known."""
    if not base or set(base) == {"0"}:  # workflow_dispatch has no base; a new branch's `before` is all zeros
        return None
    try:
        out = subprocess.run(["git", "diff", "--name-only", "--no-renames", f"{base}...{head}"],
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [line for line in out.splitlines() if line] or None


def decide(event: str, draft: bool, files: list[str] | None) -> Scope:
    draft = draft and event == "pull_request"
    if files is None:
        why = "changed files unknown (no base, empty diff or git failed)"
        if draft:
            return Scope(True, False, f"draft pull request, {why}: ruff only; mark the PR ready for review to run the tests and builds")
        return Scope(True, True, f"{why}: everything runs")
    n = len(files)
    if markdown_only(files):
        return Scope(False, False, f"Markdown only ({n} file{'s' if n != 1 else ''}): no job runs; worklog-check is its own workflow")
    code = sum(not f.endswith(".md") for f in files)
    if draft:
        return Scope(True, False, f"draft pull request, {code} of {n} changed files not Markdown: ruff only; "
                                  "mark the PR ready for review to run the tests and builds")
    return Scope(True, True, f"{code} of {n} changed files not Markdown: everything runs")


def judge(needs: dict) -> list[str]:
    """Problems with the jobs in `needs` (the `ci result` job's toJSON(needs)); empty when the run is green."""
    scope = needs.get("scope") or {}
    if scope.get("result") != "success":
        return [f"scope: {scope.get('result', 'missing')}"]
    out = scope.get("outputs") or {}
    problems = []
    for job, j in sorted(needs.items()):
        if job == "scope":
            continue
        ran = out.get("lint" if job in LINT_JOBS else "full") == "true"
        r = (j or {}).get("result", "missing")
        if r in ("failure", "cancelled") or (ran and r != "success"):
            problems.append(f"{job}: {r}" + (" (scope ran it)" if ran and r == "skipped" else ""))
    return problems


def _emit(outputs: dict[str, str], summary: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    lines = "".join(f"{k}={v}\n" for k, v in outputs.items())
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(lines)
    else:
        sys.stdout.write(lines)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(summary + "\n")
    print(summary)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scope", help="decide which jobs run")
    s.add_argument("--event", required=True, help="github.event_name")
    s.add_argument("--draft", default="", help="github.event.pull_request.draft ('true' for a draft; empty for a push)")
    s.add_argument("--base", default="", help="origin/<base branch> for a PR, github.event.before for a push, empty otherwise")
    s.add_argument("--head", default="HEAD")
    sub.add_parser("result", help="judge the jobs from the NEEDS_JSON environment variable (toJSON(needs))")
    args = ap.parse_args(argv)

    if args.cmd == "scope":
        sc = decide(args.event, args.draft.strip().lower() == "true", changed_files(args.base, args.head))
        _emit({"lint": str(sc.lint).lower(), "full": str(sc.full).lower()}, f"**CI scope:** {sc.reason}.")
        return 0

    needs = json.loads(os.environ.get("NEEDS_JSON") or "{}")
    problems = judge(needs)
    rows = "\n".join(f"| {job} | {(j or {}).get('result', 'missing')} |" for job, j in sorted(needs.items()))
    verdict = "**CI result: green.**" if not problems else "**CI result: red:** " + "; ".join(problems) + "."
    _emit({}, f"{verdict}\n\n| job | result |\n|---|---|\n{rows}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
