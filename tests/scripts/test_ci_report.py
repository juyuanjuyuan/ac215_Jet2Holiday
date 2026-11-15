"""scripts/ci_report.py (M4-07.4, M4-07.6): the per-stage CI summary counts passed / failed / errors / skipped from pytest JUnit XML,
reads line coverage from Cobertura XML, lists skip reasons, and shows a stage whose report is missing. Offline, synthetic XML only."""
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("ci_report", REPO / "scripts" / "ci_report.py")
cr = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = cr  # dataclasses resolve annotations through sys.modules
_spec.loader.exec_module(cr)

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests"><testsuite name="pytest" errors="1" failures="1" skipped="3" tests="10" time="1.0">
<testcase classname="t" name="a"/>
<testcase classname="t" name="b"><failure message="assert 1 == 2"/></testcase>
<testcase classname="t" name="c"><error message="fixture boom"/></testcase>
<testcase classname="t" name="d"><skipped type="pytest.skip" message="no local processed run">tests/x.py:3: no local processed run</skipped></testcase>
<testcase classname="t" name="e"><skipped type="pytest.skip" message="no local processed run">tests/x.py:3: no local processed run</skipped></testcase>
<testcase classname="t" name="f"><skipped type="pytest.skip" message="needs | a pipe"/></testcase>
</testsuite></testsuites>"""

COVERAGE = """<?xml version="1.0" ?>
<coverage version="7.17.1" lines-valid="200" lines-covered="150" line-rate="0.75" branches-covered="0" branches-valid="0"></coverage>"""


def _write(d: Path, name: str, text: str) -> None:
    (d / name).write_text(text, encoding="utf-8")


def test_counts_skips_and_coverage(tmp_path):
    _write(tmp_path, "junit-api.xml", JUNIT)
    _write(tmp_path, "coverage-api.xml", COVERAGE)
    (r,) = cr.collect(tmp_path, ["api"])
    assert (r.tests, r.failures, r.errors, r.skipped, r.passed) == (10, 1, 1, 3, 5)
    assert (r.lines_covered, r.lines_valid) == (150, 200)
    assert r.skip_reasons == {"no local processed run": 2, "needs | a pipe": 1}
    out = cr.render([r])
    assert "| api | 5 | 1 | 1 | 3 | 75.0% (150/200) |" in out
    assert "| api | 2 | no local processed run |" in out
    assert "needs / a pipe" in out  # a pipe in a reason must not break the table


def test_a_root_testsuite_element_is_read_too(tmp_path):
    _write(tmp_path, "junit-x.xml", '<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase name="a"/><testcase name="b"/></testsuite>')
    (r,) = cr.collect(tmp_path, [])
    assert r.stage == "x" and r.passed == 2 and r.lines_valid is None
    assert "| x | 2 | 0 | 0 | 0 | no report |" in cr.render([r])


def test_an_expected_stage_without_a_report_is_shown_missing(tmp_path):
    _write(tmp_path, "junit-api.xml", JUNIT)
    results = cr.collect(tmp_path, ["api", "ingest"])
    assert [r.stage for r in results] == ["api", "ingest"]
    out = cr.render(results)
    assert "| ingest | **no JUnit report**" in out
    assert "Missing reports: ingest." in out
    assert "| **total** | **5** | **1** | **1** | **3** | |" in out


def test_missing_report_directory_lists_every_expected_stage(tmp_path):
    results = cr.collect(tmp_path / "absent", ["api", "resolve"])
    assert [r.has_junit for r in results] == [False, False]
    assert "Missing reports: api, resolve." in cr.render(results)


def test_main_writes_markdown_and_exits_zero(tmp_path, capsys):
    _write(tmp_path, "junit-api.xml", JUNIT)
    assert cr.main([str(tmp_path), "--expect", "api"]) == 0
    assert capsys.readouterr().out.startswith("## Tests and coverage per stage")
