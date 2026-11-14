"""CI summary (M4-07.4, M4-07.6): one Markdown table with the tests and the line coverage of every stage, built from the XML files the
`test` jobs of `.github/workflows/ci.yml` write: `reports/junit-<stage>.xml` (pytest `--junitxml`) and `reports/coverage-<stage>.xml`
(pytest-cov, Cobertura format). Skipped tests are counted and their reasons listed, never hidden. Coverage is reported here, not gated:
the gated set and the 50% gate are M4-07.2. A stage in `--expect` with no JUnit file is shown as missing, so a job that died before
pytest ran cannot disappear from the table. Standard library only (the `worklog-check` job runs its tests with pytest and pyyaml only).

Run (repo root): python3 scripts/ci_report.py reports --expect api,audit,extract >> "$GITHUB_STEP_SUMMARY"
"""
from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class StageResult:
    stage: str
    has_junit: bool = False
    tests: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0
    lines_covered: int | None = None
    lines_valid: int | None = None
    skip_reasons: Counter = field(default_factory=Counter)

    @property
    def passed(self) -> int:
        # pytest's JUnit `tests` = passed + failed + skipped + errors
        return self.tests - self.failures - self.errors - self.skipped


def read_junit(path: Path, result: StageResult) -> None:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    for s in suites:
        result.tests += int(s.get("tests", 0))
        result.failures += int(s.get("failures", 0))
        result.errors += int(s.get("errors", 0))
        result.skipped += int(s.get("skipped", 0))
    for case in root.iter("testcase"):
        sk = case.find("skipped")
        if sk is not None:
            reason = (sk.get("message") or (sk.text or "").strip() or "no reason given").strip()
            result.skip_reasons[" ".join(reason.split())] += 1
    result.has_junit = True


def read_coverage(path: Path, result: StageResult) -> None:
    root = ET.parse(path).getroot()
    result.lines_covered = int(root.get("lines-covered", 0))
    result.lines_valid = int(root.get("lines-valid", 0))


def collect(report_dir: Path, expect: list[str]) -> list[StageResult]:
    found = sorted(p.name[len("junit-"):-len(".xml")] for p in report_dir.glob("junit-*.xml")) if report_dir.is_dir() else []
    stages = list(dict.fromkeys([*expect, *found]))
    results = []
    for stage in stages:
        r = StageResult(stage)
        junit, cov = report_dir / f"junit-{stage}.xml", report_dir / f"coverage-{stage}.xml"
        if junit.is_file():
            read_junit(junit, r)
        if cov.is_file():
            read_coverage(cov, r)
        results.append(r)
    return results


def _pct(covered: int | None, valid: int | None) -> str:
    if covered is None or valid is None:
        return "no report"
    if valid == 0:
        return "no lines"
    return f"{100 * covered / valid:.1f}% ({covered}/{valid})"


def render(results: list[StageResult]) -> str:
    lines = ["## Tests and coverage per stage", "",
             "Coverage is reported, not gated (the gate is M4-07.2). Skipped tests did not run: they are not evidence.", "",
             "| Stage | Passed | Failed | Errors | Skipped | Line coverage |", "|---|---:|---:|---:|---:|---:|"]
    tot = StageResult("total", has_junit=True)
    for r in results:
        if not r.has_junit:
            lines.append(f"| {r.stage} | **no JUnit report** (the job failed before pytest wrote it) | | | | "
                         f"{_pct(r.lines_covered, r.lines_valid)} |")
            continue
        lines.append(f"| {r.stage} | {r.passed} | {r.failures} | {r.errors} | {r.skipped} | {_pct(r.lines_covered, r.lines_valid)} |")
        tot.tests += r.tests
        tot.failures += r.failures
        tot.errors += r.errors
        tot.skipped += r.skipped
    lines.append(f"| **total** | **{tot.passed}** | **{tot.failures}** | **{tot.errors}** | **{tot.skipped}** | |")
    missing = [r.stage for r in results if not r.has_junit]
    if missing:
        lines += ["", f"Missing reports: {', '.join(missing)}."]
    reasons = [(r.stage, n, why) for r in results for why, n in sorted(r.skip_reasons.items(), key=lambda kv: (-kv[1], kv[0]))]
    if reasons:
        lines += ["", f"<details><summary>Skipped tests by reason ({tot.skipped})</summary>", "",
                  "| Stage | Count | Reason |", "|---|---:|---|"]
        lines += [f"| {stage} | {n} | {why.replace('|', '/')} |" for stage, n, why in reasons]
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("report_dir", type=Path, help="directory with junit-<stage>.xml and coverage-<stage>.xml")
    ap.add_argument("--expect", default="", help="comma-separated stages that must have a report (shown as missing otherwise)")
    args = ap.parse_args(argv)
    expect = [s.strip() for s in args.expect.split(",") if s.strip()]
    sys.stdout.write(render(collect(args.report_dir, expect)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
