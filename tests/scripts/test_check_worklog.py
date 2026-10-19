import datetime as dt
import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_worklog", REPO / "scripts" / "check_worklog.py")
cw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cw)

LOG = "docs/worklog/alice/1009.md"
TODAY = dt.date(2026, 10, 9)

GOOD = """# 1009 · alice

## Fix t0 for one CIK
- stage: process
- status: in-progress
- agent: codex
- branch: alice/process-t0-fix
- pr: none
- refs: none

### Goal
t0 correct for CIK X.

### Plan
1. Add override.

### Verification
`uv run --project src/process pytest tests/process -q`
"""

DONE_TAIL = """
### Outcome
Changed t0 for X; 68 passed, 0 skipped.

### Handoff
Next: re-run process.
"""


def ev(changed, files=None, **kw):
    files = files or {}
    kw.setdefault("today", TODAY)
    return cw.evaluate(changed, lambda p: files[p], **kw)


def errs(changed, files=None, **kw):
    return ev(changed, files, **kw)[0]


def warns(changed, files=None, **kw):
    return ev(changed, files, **kw)[1]


# ---- when an entry is required -------------------------------------------------------------------------------------

def test_doc_only_change_needs_no_entry():
    assert errs(["docs/STATUS.md", "README.md", "src/process/README.md", "skills/2-data-stage.md", "docs/plans/milestone2/README.md"]) == []


def test_code_change_without_entry_fails_and_names_the_files():
    e = errs(["src/process/t0.py", "docs/STATUS.md"], branch="alice/process-fix")
    assert len(e) == 1 and "src/process/t0.py" in e[0] and "docs/worklog/alice/MMDD.md" in e[0]


@pytest.mark.parametrize("path", ["tests/process/test_t0.py", "src/process/config/t0_overrides.yaml", ".github/workflows/x.yml", "data/universe/universe.csv", "scripts/x.py", "pyproject.toml"])
def test_any_non_doc_file_requires_an_entry(path):
    assert errs([path])


def test_template_and_readme_do_not_count_as_entries():
    assert errs(["src/a.py", "docs/worklog/TEMPLATE.md", "docs/worklog/README.md"])


def test_valid_entry_with_code_change_passes():
    assert ev(["src/process/t0.py", LOG], {LOG: GOOD}, branch="alice/process-t0-fix") == ([], [])


def test_entry_only_change_is_validated_even_without_code():
    bad = GOOD.replace("### Verification\n`uv run --project src/process pytest tests/process -q`\n", "")
    assert any("Verification" in e for e in errs([LOG], {LOG: bad}))


# ---- paths: own directory, one file per day --------------------------------------------------------------------------

@pytest.mark.parametrize("name", [
    "docs/worklog/alice/2026-10-09.md",   # not MMDD
    "docs/worklog/alice/1009-fix.md",     # a second file for the day / a slug
    "docs/worklog/Alice/1009.md",         # handle must be lowercase
    "docs/worklog/alice/1309.md",         # month 13
    "docs/worklog/alice/0230.md",         # no 30th of February
    "docs/worklog/1009.md",               # no handle directory
    "docs/worklog/alice/sub/1009.md",     # nested
    "docs/worklog/alice/notes.txt",       # not a log file
])
def test_bad_paths_rejected(name):
    assert any("MMDD.md" in e for e in errs([name], {name: GOOD}))


def test_leap_day_file_name_is_accepted():
    p = "docs/worklog/alice/0229.md"
    assert errs([p], {p: GOOD.replace("1009", "0229")}) == []


def test_branch_may_only_write_in_its_own_directory():
    other = "docs/worklog/bob/1009.md"
    e = errs(["src/a.py", other], {other: GOOD.replace("alice", "bob")}, branch="alice/process-fix")
    assert any("write only in docs/worklog/alice/" in x for x in e)
    assert any("no work log entry in your own directory" in x for x in e)  # bob's file does not satisfy alice's requirement


def test_branch_without_handle_prefix_skips_the_ownership_rule():
    assert errs(["src/a.py", LOG], {LOG: GOOD}, branch="brianfan") == []
    assert errs(["src/a.py", LOG], {LOG: GOOD}, branch=None) == []


@pytest.mark.parametrize("branch,handle", [("alice/process-fix", "alice"), ("refs/heads/alice/x", "alice"), ("main", None), ("patch-1", None), ("Alice/x", None), (None, None)])
def test_branch_handle(branch, handle):
    assert cw.branch_handle(branch) == handle


def test_deleting_log_files_is_an_error():
    e = errs([], deleted=["docs/worklog/alice/1008.md", "docs/plans/old.md"])
    assert len(e) == 1 and "must not be deleted" in e[0]


# ---- entry structure -------------------------------------------------------------------------------------------------

def test_first_line_must_match_the_file_day():
    e = errs([LOG], {LOG: GOOD.replace("# 1009 · alice", "# 1010 · alice")})
    assert any("first line" in x for x in e)
    assert any("first line" in x for x in errs([LOG], {LOG: GOOD.replace("# 1009 · alice\n", "")}))


def test_file_without_entries_rejected():
    assert any("no '## <title>' entry" in e for e in errs([LOG], {LOG: "# 1009 · alice\n\nnotes\n"}))


def test_missing_or_placeholder_metadata_rejected():
    assert any("'- stage:'" in e for e in errs([LOG], {LOG: GOOD.replace("- stage: process\n", "")}))
    assert any("'- stage:'" in e for e in errs([LOG], {LOG: GOOD.replace("stage: process", "stage: <stage>")}))


def test_invalid_status_rejected():
    assert any("status 'finished'" in e for e in errs([LOG], {LOG: GOOD.replace("in-progress", "finished")}))


def test_empty_required_section_rejected():
    assert any("'### Plan' is empty" in e for e in errs([LOG], {LOG: GOOD.replace("1. Add override.\n", "")}))


def test_done_requires_real_outcome_and_handoff():
    done = GOOD.replace("in-progress", "done")
    e = errs([LOG], {LOG: done})
    assert any("Outcome" in x for x in e) and any("Handoff" in x for x in e)
    tbd = done + "\n### Outcome\n_TBD_\n\n### Handoff\n_TBD_ - later\n"
    assert any("_TBD_" in x for x in errs([LOG], {LOG: tbd}))
    assert errs([LOG], {LOG: done + DONE_TAIL}) == []


def test_abandoned_needs_outcome_and_continued_needs_handoff():
    ab = GOOD.replace("in-progress", "abandoned")
    assert any("Outcome" in x for x in errs([LOG], {LOG: ab}))
    assert errs([LOG], {LOG: ab + "\n### Outcome\nDropped: the SEC field is not reliable.\n"}) == []
    co = GOOD.replace("in-progress", "continued")
    assert any("Handoff" in x for x in errs([LOG], {LOG: co}))
    assert errs([LOG], {LOG: co + "\n### Handoff\nContinue in 1010.md.\n"}) == []


def test_every_entry_of_a_day_is_validated_and_named_in_the_error():
    second = "\n## Second task\n- stage: api\n- status: in-progress\n\n### Goal\ng\n\n### Plan\np\n"
    e = errs([LOG], {LOG: GOOD + second})
    assert e and all("[Second task]" in x for x in e) and any("Verification" in x for x in e)
    ok = second + "\n### Verification\nv\n"
    assert errs([LOG], {LOG: GOOD + ok}) == []


def test_headings_inside_code_fences_are_not_structure():
    fenced = GOOD.replace("`uv run --project src/process pytest tests/process -q`", "```\n### Outcome\n## Not an entry\n```")
    h1, entries = cw.parse_day_file(fenced)
    assert len(entries) == 1 and "Outcome" not in entries[0]["sections"]


def test_pr_number_in_a_metadata_line_is_not_a_comment():
    _, entries = cw.parse_day_file(GOOD.replace("branch: alice/process-t0-fix", "branch: alice/x (PR #2)").replace("refs: none", "refs: M2-01.3   # comment"))
    assert entries[0]["meta"]["branch"] == "alice/x (PR #2)" and entries[0]["meta"]["refs"] == "M2-01.3"


# ---- warnings --------------------------------------------------------------------------------------------------------

def test_editing_an_earlier_day_warns_only_if_it_already_exists_on_base():
    old = "docs/worklog/alice/1008.md"
    files = {old: GOOD.replace("1009", "1008")}
    assert any("days are closed" in w for w in warns([old], files, exists_on_base=lambda p: True))
    assert warns([old], files, exists_on_base=lambda p: False) == []          # adding a missing past day (backfill) is fine
    assert warns([LOG], {LOG: GOOD}, exists_on_base=lambda p: True) == []     # today's file may always be edited
    assert errs([old], files, exists_on_base=lambda p: True) == []             # it is a warning, not an error


def test_future_dated_file_warns():
    p = "docs/worklog/alice/1231.md"
    assert any("after today" in w for w in warns([p], {p: GOOD.replace("1009", "1231")}))


def test_refs_that_point_nowhere_warn():
    text = GOOD.replace("refs: none", "refs: M9-99.1, docs/worklog/alice/0101.md, ADR-0001")
    w = warns([LOG], {LOG: text}, ref_exists=lambda tok: False)
    assert any("M9-99.1" in x for x in w) and any("0101.md" in x for x in w) and not any("ADR-0001" in x for x in w)
    assert warns([LOG], {LOG: text}, ref_exists=lambda tok: True) == []


def test_make_ref_exists_reads_the_milestone_plans(tmp_path):
    d = tmp_path / "docs" / "plans" / "milestone3"
    d.mkdir(parents=True)
    (d / "02-extractor-lora.md").write_text("| M3-02.4 | task | out | none | todo |\n")
    (tmp_path / "docs" / "STATUS.md").write_text("x")
    ex = cw.make_ref_exists(tmp_path)
    assert ex("M3-02") and ex("M3-02.4") and not ex("M3-02.5") and not ex("M3-03") and ex("docs/STATUS.md#anchor") and not ex("docs/NOPE.md")


# ---- the repository itself ---------------------------------------------------------------------------------------------

def test_template_has_the_structure_the_checker_requires():
    text = (REPO / "docs" / "worklog" / "TEMPLATE.md").read_text()
    body = text[text.index("# MMDD"):]
    h1, entries = cw.parse_day_file(body)
    assert h1 and len(entries) == 1
    e = entries[0]
    assert set(cw.REQUIRED_META) <= set(e["meta"])
    for s in cw.REQUIRED_SECTIONS + ("Outcome", "Handoff"):
        assert s in e["sections"]
    for status in cw.STATUSES:
        assert status in text


def test_every_committed_work_log_file_passes_the_real_rules():
    files = sorted(p for p in (REPO / "docs" / "worklog").glob("*/*.md"))
    assert files, "expected the imported history under docs/worklog/"
    ref_exists = cw.make_ref_exists(REPO)
    for f in files:
        rel = f.relative_to(REPO).as_posix()
        assert cw.parse_path(rel) is not None, rel
        e, w = cw.validate_entry_file(rel, f.read_text(encoding="utf-8"), ref_exists)
        assert e == [] and w == [], (rel, e, w)


def _git_ignored_under(rel_dir: str) -> set[Path]:
    """Files git ignores under rel_dir (e.g. a macOS .DS_Store): they can never be committed. Empty set outside a git checkout."""
    try:
        out = subprocess.run(["git", "-C", str(REPO), "ls-files", "--others", "--ignored", "--exclude-standard", "--", rel_dir],
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return set()
    return {REPO / line for line in out.splitlines() if line}


def test_only_log_files_live_under_a_handle_directory():
    ignored = _git_ignored_under("docs/worklog")
    for p in (REPO / "docs" / "worklog").rglob("*"):
        if p.is_file() and p not in ignored and p.name not in ("README.md", "TEMPLATE.md"):
            assert cw.parse_path(p.relative_to(REPO).as_posix()), p


# ---- command line ----------------------------------------------------------------------------------------------------

def test_cli_files_mode_exit_codes(tmp_path):
    (tmp_path / "docs" / "worklog" / "alice").mkdir(parents=True)
    (tmp_path / LOG).write_text(GOOD)
    base = ["--root", str(tmp_path), "--today", "2026-10-09", "--branch", "alice/process-t0-fix"]
    assert cw.main(["--files", "src/a.py", LOG, *base]) == 0
    assert cw.main(["--files", "src/a.py", *base]) == 1
    assert cw.main(["--files", "docs/STATUS.md", *base]) == 0
    assert cw.main(["--files", "src/a.py", LOG, "--root", str(tmp_path), "--today", "2026-10-09", "--branch", "bob/other"]) == 1


# ---- real git (the diff, merge-base and rename handling that unit tests with a file list cannot see) -------------------

@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_base_mode_with_real_git_including_a_deletion_that_looks_like_a_rename(tmp_path, monkeypatch):
    def git(*a, date="2026-10-09T10:00:00"):
        env = {"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "PATH": __import__("os").environ["PATH"], "HOME": str(tmp_path)}
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True, env=env)

    def write(rel, text):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)

    git("init", "-q", "-b", "main")
    write("docs/worklog/alice/1008.md", GOOD.replace("1009", "1008").replace("in-progress", "continued") + "\n### Handoff\ncontinue tomorrow\n")
    write("src/a.py", "x = 1\n")
    git("add", "-A")
    git("commit", "-qm", "base", date="2026-10-08T12:00:00")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("checkout", "-qb", "alice/process-t0-fix")
    monkeypatch.chdir(tmp_path)
    argv = ["--base", "origin/main", "--branch", "alice/process-t0-fix", "--root", "."]

    write("src/a.py", "x = 2\n")
    git("commit", "-qam", "code")
    assert cw.main(argv) == 1                                          # code without an entry

    write("docs/worklog/alice/1009.md", GOOD)
    git("add", "-A")
    git("commit", "-qm", "log")
    assert cw.main(argv) == 0                                          # entry in the author's own directory

    git("rm", "-q", "docs/worklog/alice/1008.md")                      # 1009.md is similar to 1008.md, so git would call this a rename
    git("commit", "-qm", "delete a closed day")
    assert cw.main(argv) == 1
    assert cw.main(["--base", "origin/main", "--branch", "bob/other", "--root", "."]) == 1   # and the wrong owner fails regardless
