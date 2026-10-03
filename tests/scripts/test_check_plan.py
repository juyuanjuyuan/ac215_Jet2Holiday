import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_plan", REPO / "scripts" / "check_plan.py")
check_plan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_plan)

PLAN = "docs/plans/2026-10-03-alice-fix-t0.md"

GOOD = """---
title: Fix t0 for one CIK
owner: alice
agent: codex
stage: process
status: in-progress
created: 2026-10-03
related: []   # none
---

# Fix t0

## Goal
t0 correct for CIK X.

## Plan
1. Add override.

## Verification
`uv run --project src/process pytest tests/process -q`

## Outcome
_TBD_

## Handoff
_TBD_
"""


def evaluate(changed, plans=None):
    plans = plans or {}
    return check_plan.evaluate(changed, lambda p: plans[p])


def test_doc_only_change_needs_no_plan():
    assert evaluate(["docs/STATUS.md", "README.md", "src/process/README.md", "skills/2-data-stage.md"]) == []


def test_code_change_without_plan_fails_and_names_the_files():
    errs = evaluate(["src/process/t0.py", "docs/STATUS.md"])
    assert len(errs) == 1 and "src/process/t0.py" in errs[0] and "docs/plans/" in errs[0]


@pytest.mark.parametrize("path", ["tests/process/test_t0.py", "src/process/config/t0_overrides.yaml", ".github/workflows/x.yml", "data/universe/universe.csv", "scripts/x.py", "pyproject.toml"])
def test_any_non_doc_file_requires_a_plan(path):
    assert evaluate([path])


def test_template_does_not_count_as_a_plan():
    assert evaluate(["src/a.py", "docs/plans/TEMPLATE.md"], {"docs/plans/TEMPLATE.md": GOOD})


def test_valid_plan_with_code_change_passes():
    assert evaluate(["src/process/t0.py", PLAN], {PLAN: GOOD}) == []


def test_plan_only_change_is_validated_even_without_code():
    bad = GOOD.replace("## Verification\n`uv run --project src/process pytest tests/process -q`\n", "")
    errs = evaluate([PLAN], {PLAN: bad})
    assert any("Verification" in e for e in errs)


@pytest.mark.parametrize("name", ["docs/plans/fix-t0.md", "docs/plans/2026-10-03-Alice-Fix.md", "docs/plans/2026-10-3-alice-fix.md"])
def test_bad_file_names_rejected(name):
    assert any("file name" in e for e in evaluate([name], {name: GOOD}))


def test_missing_front_matter_rejected():
    errs = evaluate([PLAN], {PLAN: "# just a note\n\n## Goal\nx\n## Plan\ny\n## Verification\nz\n"})
    assert any("front-matter" in e for e in errs)


def test_placeholder_front_matter_values_rejected():
    text = GOOD.replace("owner: alice", "owner: <github-handle>")
    assert any("'owner'" in e for e in evaluate([PLAN], {PLAN: text}))


def test_invalid_status_rejected():
    text = GOOD.replace("status: in-progress", "status: finished")
    assert any("status 'finished'" in e for e in evaluate([PLAN], {PLAN: text}))


def test_empty_required_section_rejected():
    text = GOOD.replace("1. Add override.\n", "")
    assert any("'## Plan' is empty" in e for e in evaluate([PLAN], {PLAN: text}))


def test_done_requires_real_outcome_and_handoff():
    done = GOOD.replace("status: in-progress", "status: done")
    errs = evaluate([PLAN], {PLAN: done})
    assert any("Outcome" in e for e in errs) and any("Handoff" in e for e in errs)
    filled = done.replace("## Outcome\n_TBD_", "## Outcome\nChanged t0 for X; 68 passed.").replace("## Handoff\n_TBD_", "## Handoff\nNext: re-run process.")
    assert evaluate([PLAN], {PLAN: filled}) == []


def test_template_file_itself_has_the_required_structure():
    text = (REPO / "docs" / "plans" / "TEMPLATE.md").read_text()
    body = text[text.index("---\ntitle"):]  # skip the leading HTML comment
    fm = check_plan.split_front_matter(body)
    assert fm is not None
    keys, rest = fm
    assert set(check_plan.REQUIRED_KEYS) <= set(keys)
    for s in check_plan.REQUIRED_SECTIONS + ("Outcome", "Handoff"):
        assert check_plan.section(rest, s) is not None


def test_cli_files_mode_exit_codes(tmp_path):
    (tmp_path / "docs" / "plans").mkdir(parents=True)
    (tmp_path / PLAN).write_text(GOOD)
    assert check_plan.main(["--files", "src/a.py", PLAN, "--root", str(tmp_path)]) == 0
    assert check_plan.main(["--files", "src/a.py", "--root", str(tmp_path)]) == 1
    assert check_plan.main(["--files", "docs/STATUS.md", "--root", str(tmp_path)]) == 0
