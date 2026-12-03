"""M4-04.8: the report of the trading test (`docs/experiments/ms4-trading.md`) is held to the committed result files.

The report's tables are printed by `docs/evidence/ms4/trading/tests/tables.py` from `results_heldout.json`,
`results_development.json` and `results_heldout_families.json` (V5 and V6 on held-out rows, M4-04.9 (c)). These tests read committed files only: no price row, no label row, no network."""
import hashlib
import importlib.util
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "docs" / "evidence" / "ms4" / "trading" / "tests"
REPORT = REPO / "docs" / "experiments" / "ms4-trading.md"


def _printed(name, capsys):
    spec = importlib.util.spec_from_file_location("trading_tables", RESULTS / "tables.py")
    tables = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tables)
    capsys.readouterr()
    tables.main(str(RESULTS / name))
    return capsys.readouterr().out.splitlines()


def test_every_heldout_table_row_is_in_the_report_as_the_result_file_gives_it(capsys):
    report = REPORT.read_text().splitlines()
    rows = [line for line in _printed("results_heldout.json", capsys) if line.startswith("|")]
    assert len(rows) == 42          # 7 tables: claims 3, Test 1 4, Test 2 7, portfolios 3, coefficients 9, loadings 12, precision 4
    assert [line for line in rows if line not in report] == []
    r2 = [line for line in _printed("results_heldout.json", capsys) if line.startswith("R2:")]
    assert len(r2) == 1 and r2[0] in report


def test_every_development_row_of_v1_to_v6_is_in_the_report_as_the_result_file_gives_it(capsys):
    report = REPORT.read_text().splitlines()
    rows = [line for line in _printed("results_development.json", capsys) if line.startswith(("| registered", "| V5 ", "| V6"))]
    assert len(rows) == 49          # 9 sets of rows: claims 9, Test 1 10, Test 2 21 (5 registered, 2 per family or form), portfolios 9
    assert [line for line in rows if line not in report] == []


def test_every_heldout_row_of_v5_and_v6_is_in_the_report_as_the_result_file_gives_it(capsys):
    report = REPORT.read_text().splitlines()
    printed = _printed("results_heldout_families.json", capsys)
    rows = [line for line in printed if line.startswith("|")]
    assert len(rows) == 38          # 4 tables (claims 6, Test 1 6, Test 2 12, portfolios 6) and their two header lines each
    assert [line for line in rows if line not in report] == []
    assert not any(line.startswith("| registered") for line in rows) and not any(line.startswith("R2:") for line in printed)
    section = REPORT.read_text().split("## 9. Variants V5 and V6 on held-out rows (M4-04.9 (c))")[1].split("\n## ")[0]
    assert all(line in section for line in rows if line.startswith(("| V5", "| V6")))
    assert "None of the twelve intervals excludes zero" in section


def test_the_report_names_the_result_files_by_their_sha256():
    text = REPORT.read_text()
    for name in ("results_heldout.json", "results_development.json", "results_heldout_families.json"):
        assert hashlib.sha256((RESULTS / name).read_bytes()).hexdigest() in text


def test_the_report_opens_with_the_disclaimer_and_never_calls_development_rows_evidence():
    text = REPORT.read_text()
    head, summary = text.split("## Summary")[0], text.split("## Summary")[1].split("\n## ")[0]
    assert "Not investment advice" in head and "not an accusation of bad faith" in head
    assert "no interval excludes zero" in summary and "null result" in summary
    dev = text.split("## 8. Variants V5 and V6 on development rows (not evidence)")[1].split("\n## ")[0]
    assert "The rows below are development rows" in dev and "never supports a claim" in dev


def test_the_figures_and_files_the_report_links_exist():
    text = REPORT.read_text()
    images = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
    assert sorted(Path(i).name for i in images) == ["fig_families_development.svg", "fig_families_heldout.svg", "fig_heldout.svg"]
    for image in images:
        assert (REPORT.parent / image).resolve().is_file()
    for path in re.findall(r"`((?:docs|src|tests)/[^`*<> ]+\.(?:md|py|json|txt|svg|parquet))`", text):
        assert (REPO / path).is_file(), path
