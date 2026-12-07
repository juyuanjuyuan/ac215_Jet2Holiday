"""M5-02.3: write `docs/testing-gaps.md`, the list of modules and functions that no test covers, from the coverage XML of the CI `test` jobs.

Course requirement C5.2 asks to "document which functions and modules lack tests". This script reads `coverage-<stage>.xml` (pytest-cov,
Cobertura format, one per stage, as `.github/workflows/ci.yml` writes them into `reports/`) and the Python sources they point to, and lists:
- per stage: line coverage, whether the stage is in the gated "API and backend" set, and why an ungated stage is not gated;
- modules with no covered line (no test reaches them at all);
- modules under the module threshold (default 70%, the gate), with their line coverage;
- functions and methods with statements but no covered statement, in modules that are otherwise tested.
Every listed item gets the reason from the reasons file (`docs/testing-gaps-reasons.toml`, first matching glob wins); an item with no
matching reason is shown as such and counted, never hidden. The file is generated: do not edit it by hand, edit the reasons file and rerun.

Standard library only (tomllib, Python 3.11+), so it runs in the CI `report` job with plain `python3`.

Run (repo root), after the stage tests have written their coverage XML into reports/:
    python3 scripts/testing_gaps.py reports --out docs/testing-gaps.md --source-note "CI run <id>, main at <sha>"
    python3 scripts/testing_gaps.py reports --strict     # exit 1 if any listed item has no reason (prints to stdout without --out)
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import sys
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_GATED = "api,eval,predict,resolve,selection"
NO_REASON = "**no reason recorded**"


@dataclass
class Module:
    path: str                      # repo-relative, e.g. src/api/main.py
    statements: dict[int, int]     # line number -> hits

    @property
    def valid(self) -> int:
        return len(self.statements)

    @property
    def covered(self) -> int:
        return sum(1 for h in self.statements.values() if h > 0)

    @property
    def percent(self) -> float:
        return 100.0 * self.covered / self.valid if self.valid else 100.0


@dataclass
class Stage:
    name: str
    modules: list[Module] = field(default_factory=list)

    @property
    def valid(self) -> int:
        return sum(m.valid for m in self.modules)

    @property
    def covered(self) -> int:
        return sum(m.covered for m in self.modules)

    @property
    def percent(self) -> float:
        return 100.0 * self.covered / self.valid if self.valid else 100.0


def repo_relative(source: str, filename: str, root: Path) -> str:
    """Path of a measured file relative to the repo root. The XML holds the absolute source directory of the machine that ran the tests
    (a CI runner or a laptop); when it is not under `root`, take the longest tail of it that exists under `root`."""
    full = Path(source) / filename
    try:
        return full.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        pass
    parts = full.parts
    for i in range(1, len(parts)):
        tail = Path(*parts[i:])
        if (root / tail).exists():
            return tail.as_posix()
    return full.as_posix()


def read_coverage(path: Path, root: Path) -> Stage:
    stage = Stage(path.stem.removeprefix("coverage-"))
    tree = ET.parse(path).getroot()
    sources = [s.text or "" for s in tree.iter("source")]
    source = sources[0] if sources else ""
    for cls in tree.iter("class"):
        lines = {int(ln.get("number")): int(ln.get("hits", "0")) for ln in cls.iter("line")}
        stage.modules.append(Module(repo_relative(source, cls.get("filename", ""), root), lines))
    stage.modules.sort(key=lambda m: m.path)
    return stage


def functions(source_text: str) -> list[tuple[str, int, int]]:
    """(qualified name, first body line, last line) of every function and method, nested ones included."""
    out: list[tuple[str, int, int]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = f"{prefix}{child.name}"
                out.append((name, child.body[0].lineno, child.end_lineno or child.body[-1].lineno))
                visit(child, f"{name}.")
            elif isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")
            else:
                visit(child, prefix)

    visit(ast.parse(source_text), "")
    return out


def untested_functions(module: Module, root: Path) -> list[str]:
    """Functions with at least one statement and none of them run. The `def` line itself runs at import, so only body lines count."""
    file = root / module.path
    if not file.is_file():
        return []
    names = []
    for name, first, last in functions(file.read_text(encoding="utf-8")):
        body = [h for ln, h in module.statements.items() if first <= ln <= last]
        if body and not any(body):
            names.append(name)
    return names


@dataclass
class Reasons:
    stages: dict[str, str]
    items: list[tuple[str, str]]          # (glob, reason), first match wins
    not_measured: list[tuple[str, str]]   # (what, reason)

    def why(self, key: str) -> str:
        for pattern, reason in self.items:
            if fnmatch.fnmatchcase(key, pattern):
                return reason
        return NO_REASON


def load_reasons(path: Path | None) -> Reasons:
    if path is None or not path.is_file():
        return Reasons({}, [], [])
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return Reasons(
        stages={k: v.strip() for k, v in data.get("stages", {}).items()},
        items=[(r["match"], r["reason"].strip()) for r in data.get("reason", [])],
        not_measured=[(r["what"], r["reason"].strip()) for r in data.get("not_measured", [])],
    )


def pct(x: float) -> str:
    return f"{x:.1f}%"


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def render(stages: list[Stage], reasons: Reasons, root: Path, gated: set[str], gate: int, threshold: float,
           source_note: str) -> tuple[str, int]:
    missing = 0
    out = [
        "# Testing gaps: modules and functions without tests",
        "",
        "<!-- Generated by scripts/testing_gaps.py from the coverage XML of the CI test jobs. Do not edit by hand: edit",
        "     docs/testing-gaps-reasons.toml and rerun. -->",
        "",
        "Course requirement C5.2: document which functions and modules lack tests (M5-02.3). Strategy and the gate: "
        "[`testing.md`](testing.md).",
        f"Coverage data: {source_note}." if source_note else "Coverage data: not stated.",
        "Regenerate (repo root, after the stage tests wrote `reports/coverage-<stage>.xml` as in `ci.yml`): "
        "`python3 scripts/testing_gaps.py reports --out docs/testing-gaps.md --source-note \"...\"`. "
        "The CI `report` job writes the same file for every full run (artifact `testing-gaps`).",
        "",
        f"Line coverage counts statements (pytest-cov). A module is listed when no statement of it runs, or when it is under {threshold:g}%; "
        "a function is listed when it has statements and none of them runs (its `def` line runs at import and does not count). "
        "Partly covered functions are not listed: their lines are in the stage's term report.",
        "",
        "## Summary",
        "",
        f"| Stage | Gated ({gate}%) | Line coverage | Modules | Modules with no test | Modules under {threshold:g}% | "
        "Functions with no test | Why not gated |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    details: list[str] = []
    for st in stages:
        measured = [m for m in st.modules if m.valid]
        no_test = [m for m in measured if m.covered == 0]
        low = [m for m in measured if 0 < m.percent < threshold]
        fn_rows: list[tuple[str, list[str], str]] = []
        for m in measured:
            if m.covered == 0:
                continue
            by_reason: dict[str, list[str]] = {}
            for fn in untested_functions(m, root):
                by_reason.setdefault(reasons.why(f"{m.path}::{fn}"), []).append(fn)
            for reason, fns in by_reason.items():
                fn_rows.append((m.path, fns, reason))
        is_gated = st.name in gated
        why_not = "" if is_gated else reasons.stages.get(st.name, NO_REASON)
        missing += why_not == NO_REASON
        n_fns = sum(len(f) for _, f, _ in fn_rows)
        out.append(f"| {st.name} | {'yes' if is_gated else 'no'} | {pct(st.percent)} ({st.covered}/{st.valid}) | {len(measured)} | "
                   f"{len(no_test)} | {len(low)} | {n_fns} | {cell(why_not)} |")

        if not (no_test or low or fn_rows):
            continue
        details += ["", f"## {st.name}", ""]
        if no_test:
            details += ["**Modules with no test** (no statement runs):", "", "| Module | Statements | Reason |", "|---|---:|---|"]
            for m in no_test:
                r = reasons.why(m.path)
                missing += r == NO_REASON
                details.append(f"| `{m.path}` | {m.valid} | {cell(r)} |")
            details.append("")
        if low:
            details += [f"**Modules under {threshold:g}%:**", "", "| Module | Line coverage | Reason |", "|---|---:|---|"]
            for m in low:
                r = reasons.why(m.path)
                missing += r == NO_REASON
                details.append(f"| `{m.path}` | {pct(m.percent)} ({m.covered}/{m.valid}) | {cell(r)} |")
            details.append("")
        if fn_rows:
            details += ["**Functions with no test** (in modules that are otherwise tested):", "", "| Module | Functions | Reason |",
                        "|---|---|---|"]
            for path, fns, r in fn_rows:
                missing += (r == NO_REASON) * len(fns)
                details.append(f"| `{path}` | {', '.join(f'`{f}`' for f in fns)} | {cell(r)} |")
            details.append("")

    out += details
    if reasons.not_measured:
        out += ["", "## Not measured by line coverage", "", "| What | Reason and what tests it instead |", "|---|---|"]
        out += [f"| {cell(w)} | {cell(r)} |" for w, r in reasons.not_measured]
    out += ["", f"Items without a recorded reason: {missing}.", ""]
    return "\n".join(out).replace("\n\n\n", "\n\n"), missing


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("reports", type=Path, help="directory with coverage-<stage>.xml files")
    ap.add_argument("--reasons", type=Path, default=Path("docs/testing-gaps-reasons.toml"))
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    ap.add_argument("--gated", default=DEFAULT_GATED, help="comma-separated gated stages")
    ap.add_argument("--gate", type=int, default=70, help="the gate in percent, shown in the header")
    ap.add_argument("--threshold", type=float, default=70.0, help="list modules under this line coverage")
    ap.add_argument("--source-note", default="", help="where the coverage data comes from (run id, commit, date)")
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root (default: current directory)")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any listed item has no recorded reason")
    args = ap.parse_args(argv)

    files = sorted(args.reports.glob("coverage-*.xml"))
    if not files:
        print(f"no coverage-*.xml in {args.reports}", file=sys.stderr)
        return 2
    stages = [read_coverage(f, args.root) for f in files]
    text, missing = render(stages, load_reasons(args.reasons), args.root, set(filter(None, args.gated.split(","))),
                           args.gate, args.threshold, args.source_note)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}: {len(stages)} stages, {missing} item(s) without a reason", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 1 if args.strict and missing else 0


if __name__ == "__main__":
    sys.exit(main())
