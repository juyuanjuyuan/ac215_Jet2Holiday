"""scripts/testing_gaps.py (M5-02.3): from Cobertura coverage XML and the sources it points to, list the modules with no covered line,
the modules under the threshold and the functions with statements but none run, each with the first matching reason; an item without a
reason is shown and counted (and fails --strict). Offline, synthetic sources and XML in tmp_path only."""
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("testing_gaps", REPO / "scripts" / "testing_gaps.py")
tg = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = tg  # dataclasses resolve annotations through sys.modules
_spec.loader.exec_module(tg)

SOURCE = '''"""doc"""
import os


def used(x):
    return x + 1


def unused(x):
    y = x * 2
    return y


class K:
    def method(self):
        return 1

    def other(self):
        def inner():
            return 2
        return inner()
'''
# statement lines of SOURCE as coverage.py would record them: 2 import, 5 def used, 6, 9 def unused, 10, 11, 14 class, 15 def, 16,
# 18 def other, 19 def inner, 20, 21
HITS = {2: 1, 5: 1, 6: 1, 9: 1, 10: 0, 11: 0, 14: 1, 15: 1, 16: 1, 18: 1, 19: 0, 20: 0, 21: 0}


def _cobertura(source_dir: Path, files: dict[str, dict[int, int]]) -> str:
    classes = []
    for name, hits in files.items():
        lines = "".join(f'<line number="{n}" hits="{h}"/>' for n, h in sorted(hits.items()))
        classes.append(f'<class name="{name}" filename="{name}"><methods/><lines>{lines}</lines></class>')
    return (f'<?xml version="1.0" ?><coverage version="7.17.1"><sources><source>{source_dir}</source></sources>'
            f'<packages><package name="."><classes>{"".join(classes)}</classes></package></packages></coverage>')


def _setup(tmp_path: Path, stage: str = "demo", files: dict[str, dict[int, int]] | None = None) -> tuple[Path, Path]:
    root = tmp_path / "repo"
    src = root / "src" / stage
    src.mkdir(parents=True)
    files = files if files is not None else {"mod.py": HITS, "dead.py": {1: 0, 2: 0}, "empty.py": {}}
    (src / "mod.py").write_text(SOURCE, encoding="utf-8")
    (src / "dead.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (src / "empty.py").write_text("", encoding="utf-8")
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / f"coverage-{stage}.xml").write_text(_cobertura(src, files), encoding="utf-8")
    return root, reports


def test_functions_lists_methods_and_nested_functions():
    names = [n for n, _, _ in tg.functions(SOURCE)]
    assert names == ["used", "unused", "K.method", "K.other", "K.other.inner"]


def test_untested_functions_ignore_the_def_line(tmp_path):
    root, reports = _setup(tmp_path)
    stage = tg.read_coverage(reports / "coverage-demo.xml", root)
    mod = next(m for m in stage.modules if m.path == "src/demo/mod.py")
    # `inner`'s def line (19) is in other's body, so `other` counts as run only through its own lines 19-21: all 0 here
    assert tg.untested_functions(mod, root) == ["unused", "K.other", "K.other.inner"]


def test_paths_are_repo_relative_even_from_another_machine(tmp_path):
    root, _ = _setup(tmp_path)
    assert tg.repo_relative("/home/runner/work/x/x/src/demo", "mod.py", root) == "src/demo/mod.py"
    assert tg.repo_relative(str(root / "src" / "demo"), "mod.py", root) == "src/demo/mod.py"


def test_render_lists_items_with_their_first_matching_reason(tmp_path):
    root, reports = _setup(tmp_path)
    reasons_file = tmp_path / "reasons.toml"
    reasons_file.write_text('''
[stages]
demo = "Reported only."

[[reason]]
match = "src/demo/mod.py::unused"
reason = "Specific."

[[reason]]
match = "src/demo/*"
reason = "General."

[[not_measured]]
what = "Frontend"
reason = "Vitest."
''', encoding="utf-8")
    stage = tg.read_coverage(reports / "coverage-demo.xml", root)
    text, missing = tg.render([stage], tg.load_reasons(reasons_file), root, gated=set(), gate=70, threshold=70.0,
                              source_note="test run")
    assert missing == 0
    assert "| demo | no | 53.3% (8/15) | 2 | 1 | 1 | 3 | Reported only. |" in text   # empty.py (no statements) is not counted
    assert "| `src/demo/dead.py` | 2 | General. |" in text
    assert "| `src/demo/mod.py` | 61.5% (8/13) | General. |" in text
    assert "| `src/demo/mod.py` | `unused` | Specific. |" in text
    assert "| `src/demo/mod.py` | `K.other`, `K.other.inner` | General. |" in text
    assert "| Frontend | Vitest. |" in text
    assert "Coverage data: test run." in text


def test_missing_reasons_are_counted_and_fail_strict(tmp_path, capsys):
    root, reports = _setup(tmp_path)
    assert tg.main([str(reports), "--root", str(root), "--reasons", str(tmp_path / "none.toml")]) == 0
    out = capsys.readouterr().out
    assert tg.NO_REASON in out and "Items without a recorded reason: 6." in out   # stage, dead.py, mod.py under 70%, 3 functions
    assert tg.main([str(reports), "--root", str(root), "--reasons", str(tmp_path / "none.toml"), "--strict"]) == 1


def test_gated_stage_needs_no_stage_reason_and_a_clean_stage_has_no_section(tmp_path):
    root, reports = _setup(tmp_path, files={"mod.py": {ln: 1 for ln in HITS}})
    stage = tg.read_coverage(reports / "coverage-demo.xml", root)
    text, missing = tg.render([stage], tg.Reasons({}, [], []), root, gated={"demo"}, gate=70, threshold=70.0, source_note="")
    assert missing == 0
    assert "| demo | yes | 100.0% (13/13) | 1 | 0 | 0 | 0 |  |" in text
    assert "## demo" not in text


def test_out_writes_the_file_and_no_reports_is_an_error(tmp_path):
    root, reports = _setup(tmp_path)
    out = tmp_path / "gaps.md"
    assert tg.main([str(reports), "--root", str(root), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("# Testing gaps")
    empty = tmp_path / "empty"
    empty.mkdir()
    assert tg.main([str(empty)]) == 2
