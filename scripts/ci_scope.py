"""CI scope (M4-07.10): which jobs of `.github/workflows/ci.yml` run for an event, and the one result check that branch protection requires.

`scope` decides from the event and the files the change touches:
  lint  ruff. Runs unless the change is Markdown only; drafts included.
  full  every other job (ESLint, the stage tests with coverage, the image builds, the report). Runs as `lint`, except for a draft pull
        request; marking the PR ready for review (`ready_for_review`) starts the full run.
  held  `true` when a draft held the full run back (there was code to test). `result` is then red, so a run that only linted can
        never satisfy branch protection.
Whether the PR is a draft comes from `--live-draft`, the PR's `draft` field read through the API when the scope job runs; the event
payload's flag (`--draft`) is used only when that read fails. The payload is the state when the event fired: PR #235 (2026-11-27)
was pushed and marked ready seconds apart; GitHub created one run, whose payload said `draft: true`, and no `ready_for_review` run,
and that run's green `ci result` let it merge with ruff only. A re-run of the workflow reads the live state again.
"Markdown only" means every changed path ends in `.md`. That is narrower than the work log's doc-only rule (docs/ or *.md,
scripts/check_worklog.py) on purpose: files under docs/ that are not Markdown are read by tests or built into images
(docs/api/openapi.yaml by tests/api and both API images; docs/evidence/m4/... by tests/resolve). When the changed files cannot be known
(no base: workflow_dispatch, a new branch; an empty diff; git fails) everything runs.

`result` judges the jobs from `toJSON(needs)` of the `ci result` job. It fails when a job failed or was cancelled, when a job that
scope ran did not succeed, or when a draft held the full run back. A job that scope skipped for a Markdown-only change is fine.
Branch protection (M4-07.7) requires this check and `worklog-check` only: a skipped matrix job never reports its per-entry check
names, so requiring `test (api)` would block every Markdown-only PR.

Standard library only (the worklog-check job runs the tests of scripts/ with pytest and pyyaml only).
Run (repo root):
  python3 scripts/ci_scope.py scope --event pull_request --draft false --live-draft false --base origin/main --head HEAD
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
    held: bool = False  # a draft held the full run back although there was code to test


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
            return Scope(True, False, f"draft pull request, {why}: ruff only; mark the PR ready for review to run the tests and builds",
                         held=True)
        return Scope(True, True, f"{why}: everything runs")
    n = len(files)
    if markdown_only(files):
        return Scope(False, False, f"Markdown only ({n} file{'s' if n != 1 else ''}): no job runs; worklog-check is its own workflow")
    code = sum(not f.endswith(".md") for f in files)
    if draft:
        return Scope(True, False, f"draft pull request, {code} of {n} changed files not Markdown: ruff only; "
                                  "mark the PR ready for review to run the tests and builds", held=True)
    return Scope(True, True, f"{code} of {n} changed files not Markdown: everything runs")


def draft_state(event: str, payload: str, live: str) -> tuple[bool, str]:
    """(is the PR a draft, where that came from). The live read wins; the payload is the fallback."""
    live = live.strip().lower()
    if live in ("true", "false"):
        return live == "true", "the pull request's state when scope ran"
    src = "the event payload" + (" (the live state could not be read)" if event == "pull_request" else "")
    return payload.strip().lower() == "true", src


HELD = ("draft pull request: only ruff ran, the tests and builds were held back; mark it ready for review, "
        "or re-run this workflow once it is ready")


def judge(needs: dict) -> list[str]:
    """Problems with the jobs in `needs` (the `ci result` job's toJSON(needs)); empty when the run is green."""
    scope = needs.get("scope") or {}
    if scope.get("result") != "success":
        return [f"scope: {scope.get('result', 'missing')}"]
    out = scope.get("outputs") or {}
    problems = [HELD] if out.get("held") == "true" else []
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
    s.add_argument("--live-draft", default="", help="the PR's draft field read through the API when the job runs; wins over --draft "
                                                   "when it is 'true' or 'false'")
    s.add_argument("--base", default="", help="origin/<base branch> for a PR, github.event.before for a push, empty otherwise")
    s.add_argument("--head", default="HEAD")
    sub.add_parser("result", help="judge the jobs from the NEEDS_JSON environment variable (toJSON(needs))")
    args = ap.parse_args(argv)

    if args.cmd == "scope":
        draft, src = draft_state(args.event, args.draft, args.live_draft)
        sc = decide(args.event, draft, changed_files(args.base, args.head))
        note = f" Draft state from {src}." if args.event == "pull_request" else ""
        _emit({"lint": str(sc.lint).lower(), "full": str(sc.full).lower(), "held": str(sc.held).lower()},
              f"**CI scope:** {sc.reason}.{note}")
        return 0

    needs = json.loads(os.environ.get("NEEDS_JSON") or "{}")
    problems = judge(needs)
    rows = "\n".join(f"| {job} | {(j or {}).get('result', 'missing')} |" for job, j in sorted(needs.items()))
    verdict = "**CI result: green.**" if not problems else "**CI result: red:** " + "; ".join(problems) + "."
    _emit({}, f"{verdict}\n\n| job | result |\n|---|---|\n{rows}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
