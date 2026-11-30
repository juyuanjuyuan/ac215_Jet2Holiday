"""scripts/ci_scope.py (M4-07.10): drafts run ruff only, Markdown-only changes run no ci job, files under docs/ that are not Markdown run
everything, an unknown change runs everything, and the `ci result` check fails on a failed, cancelled or wrongly skipped job and on a
draft that held the full run back. The PR's draft state read when scope runs wins over the event payload (PR #235).
Offline: the git tests use a temporary repository."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("ci_scope", REPO / "scripts" / "ci_scope.py")
cs = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = cs  # dataclasses resolve annotations through sys.modules
_spec.loader.exec_module(cs)

CODE = ["src/api/main.py", "docs/worklog/alice/1120.md"]
MD = ["docs/worklog/alice/1120.md", "docs/STATUS.md", "src/process/README.md", "AGENTS.md"]


def test_markdown_only_is_every_path_ending_in_md():
    assert cs.markdown_only(MD)
    assert not cs.markdown_only([])
    assert not cs.markdown_only(CODE)
    # docs/ is not exempt: tests read these, and the API images copy the contract
    assert not cs.markdown_only(["docs/api/openapi.yaml"])
    assert not cs.markdown_only(["docs/evidence/m4/nongaap_full/v1/summary.json", "docs/STATUS.md"])
    assert not cs.markdown_only(["docs/design/logo.png"])


@pytest.mark.parametrize("event,draft,files,lint,full", [
    ("pull_request", False, CODE, True, True),
    ("pull_request", True, CODE, True, False),                     # a draft: ruff only
    ("pull_request", True, MD, False, False),
    ("pull_request", False, MD, False, False),
    ("push", False, MD, False, False),                             # a Markdown-only merge to main
    ("push", True, CODE, True, True),                              # the draft flag means nothing outside a pull request
    ("pull_request", False, ["docs/api/openapi.yaml"], True, True),
    ("pull_request", False, None, True, True),                     # unknown change: everything
    ("workflow_dispatch", False, None, True, True),
    ("pull_request", True, None, True, False),                     # a draft stays ruff only
])
def test_decide(event, draft, files, lint, full):
    sc = cs.decide(event, draft, files)
    assert (sc.lint, sc.full) == (lint, full)
    # held: a draft kept the full run back although there was code to test (never for Markdown only, never outside a PR)
    assert sc.held == (draft and event == "pull_request" and lint)
    if sc.held:
        assert "ready for review" in sc.reason


@pytest.mark.parametrize("event,payload,live,draft,source", [
    ("pull_request", "true", "false", False, "state when scope ran"),   # PR #235: payload stale, the PR was already ready
    ("pull_request", "false", "true", True, "state when scope ran"),    # converted back to draft after the event
    ("pull_request", "true", "true", True, "state when scope ran"),
    ("pull_request", "true", "", True, "could not be read"),            # the API read failed: the payload decides
    ("pull_request", "false", "null", False, "could not be read"),
    ("pull_request", "true", " FALSE\n", False, "state when scope ran"),
    ("push", "", "", False, "event payload"),
])
def test_draft_state_prefers_the_live_read(event, payload, live, draft, source):
    got, src = cs.draft_state(event, payload, live)
    assert got is draft and source in src
    if event != "pull_request":
        assert "could not be read" not in src


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "b.py").write_text("y = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_changed_files_counts_deletions_and_splits_renames(repo):
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "switch", "-q", "-c", "feature")
    _git(repo, "rm", "-q", "a.py")
    _git(repo, "mv", "b.py", "b.md")                        # a rename to Markdown still removes code
    (repo / "notes.md").write_text("# n\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "change")
    files = cs.changed_files(base, "HEAD")
    assert sorted(files) == ["a.py", "b.md", "b.py", "notes.md"]
    assert cs.decide("pull_request", False, files).full


def test_changed_files_is_the_branch_side_of_the_merge_base(repo):
    _git(repo, "switch", "-q", "-c", "feature")
    (repo / "notes.md").write_text("# n\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "docs")
    _git(repo, "switch", "-q", "main")
    (repo / "a.py").write_text("x = 2\n")                  # main moves on with code; the PR is still Markdown only
    _git(repo, "commit", "-q", "-am", "main")
    assert cs.changed_files("main", "feature") == ["notes.md"]


@pytest.mark.parametrize("base", ["", "0" * 40, "no-such-ref", "HEAD"])  # no base, a new branch, git fails, empty diff
def test_changed_files_unknown_is_none(repo, base):
    assert cs.changed_files(base, "HEAD") is None


def _needs(lint_on: str, full_on: str, held: str = "false", /, **results: str) -> dict:
    n = {"scope": {"result": "success", "outputs": {"lint": lint_on, "full": full_on, "held": held}}}
    n.update({job: {"result": r, "outputs": {}} for job, r in results.items()})
    return n


JOBS_SKIPPED = dict(lint="skipped", eslint="skipped", test="skipped", build="skipped", report="skipped")
JOBS_GREEN = dict(lint="success", eslint="success", test="success", build="success", report="success")


def test_judge_green_runs():
    assert cs.judge(_needs("true", "true", **JOBS_GREEN)) == []
    assert cs.judge(_needs("false", "false", **JOBS_SKIPPED)) == []                       # Markdown only (a draft too)


def test_judge_red_for_a_draft_that_held_the_full_run_back():
    # PR #235: a run that only linted must not satisfy branch protection, even when ruff passed
    assert cs.judge(_needs("true", "false", "true", **{**JOBS_SKIPPED, "lint": "success"})) == [cs.HELD]
    assert cs.judge(_needs("true", "false", "true", **{**JOBS_SKIPPED, "lint": "failure"})) == [cs.HELD, "lint: failure"]
    assert "ready for review" in cs.HELD and "re-run" in cs.HELD


def test_judge_red_runs():
    assert cs.judge(_needs("true", "true", **{**JOBS_GREEN, "test": "failure"})) == ["test: failure"]
    assert cs.judge(_needs("true", "true", **{**JOBS_GREEN, "lint": "cancelled"})) == ["lint: cancelled"]
    assert cs.judge(_needs("true", "true", **{**JOBS_GREEN, "build": "skipped"})) == ["build: skipped (scope ran it)"]
    n = _needs("", "", **JOBS_SKIPPED)
    n["scope"] = {"result": "failure", "outputs": {}}
    assert cs.judge(n) == ["scope: failure"]
    assert cs.judge({}) == ["scope: missing"]


def test_judge_treats_a_new_job_as_a_full_job():
    # a job added later (e.g. the M4-07.3 system test) needs no change here: it must succeed whenever the full run is on
    assert cs.judge(_needs("true", "true", **JOBS_GREEN, system="skipped")) == ["system: skipped (scope ran it)"]
    assert cs.judge(_needs("false", "false", **JOBS_SKIPPED, system="skipped")) == []


def test_cli_scope_writes_outputs_and_summary(repo, tmp_path_factory, monkeypatch):
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "notes.md").write_text("# n\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "docs")
    d = tmp_path_factory.mktemp("gh")
    monkeypatch.setenv("GITHUB_OUTPUT", str(d / "out"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(d / "summary"))
    assert cs.main(["scope", "--event", "push", "--base", base, "--head", "HEAD"]) == 0
    assert (d / "out").read_text() == "lint=false\nfull=false\nheld=false\n"
    assert "Markdown only (1 file)" in (d / "summary").read_text()
    assert "Draft state" not in (d / "summary").read_text()  # a push has no draft state


def _code_change(repo: Path) -> str:
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "a.py").write_text("x = 3\n")
    _git(repo, "commit", "-q", "-am", "code")
    return base


@pytest.mark.parametrize("payload,live,out,source", [
    ("true", "false", "lint=true\nfull=true\nheld=false\n", "the pull request's state when scope ran"),  # PR #235
    ("false", "true", "lint=true\nfull=false\nheld=true\n", "the pull request's state when scope ran"),
    ("true", "", "lint=true\nfull=false\nheld=true\n", "the event payload (the live state could not be read)"),
])
def test_cli_scope_uses_the_live_draft_state(repo, tmp_path_factory, monkeypatch, payload, live, out, source):
    base = _code_change(repo)
    d = tmp_path_factory.mktemp("gh")
    monkeypatch.setenv("GITHUB_OUTPUT", str(d / "out"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(d / "summary"))
    argv = ["scope", "--event", "pull_request", "--draft", payload, "--live-draft", live, "--base", base, "--head", "HEAD"]
    assert cs.main(argv) == 0
    assert (d / "out").read_text() == out
    assert f"Draft state from {source}." in (d / "summary").read_text()


def test_cli_result_exit_code(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setenv("NEEDS_JSON", json.dumps(_needs("true", "true", **JOBS_GREEN)))
    assert cs.main(["result"]) == 0
    monkeypatch.setenv("NEEDS_JSON", json.dumps(_needs("true", "true", **{**JOBS_GREEN, "test": "failure"})))
    assert cs.main(["result"]) == 1
    held = _needs("true", "false", "true", **{**JOBS_SKIPPED, "lint": "success"})
    monkeypatch.setenv("NEEDS_JSON", json.dumps(held))
    assert cs.main(["result"]) == 1
    text = (tmp_path / "summary").read_text()
    assert "CI result: green" in text and "CI result: red:** test: failure" in text and "| test | failure |" in text
    assert "CI result: red:** draft pull request: only ruff ran" in text
