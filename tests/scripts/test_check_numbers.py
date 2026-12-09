"""scripts/check_numbers.py (M5-05.7): a draft's statistics must appear in numbers.md."""
import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_numbers", REPO / "scripts" / "check_numbers.py")
cn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cn)

TABLE = """# Numbers

| Id | Number | Value | 95% interval | n | Source | Commit | Note |
|---|---|---|---|---|---|---|---|
| H3 | A0 MAE minus B3 | -0.34 | [-0.58, -0.14] | 561 | `x.json` | abc | |
| H5 | coverage | 0.7818 | [0.73, 0.84] | 561 | `x.json` | abc | |
| G1 | requests | 24,265 | | | `y.md` | def | |
"""


def _files(tmp_path, draft):
    t = tmp_path / "numbers.md"
    t.write_text(TABLE)
    d = tmp_path / "draft.md"
    d.write_text(draft)
    return t, d


def test_numbers_in_the_table_pass_with_rounding_percent_and_sign(tmp_path):
    t, d = _files(tmp_path, "A0's error is 0.34 points lower (interval -0.58 to -0.14) on 561 claims; the interval covers 78% "
                            "or 0.78 of outcomes. We served 24,265 requests.\n")
    assert cn.check([d], t) == []


def test_a_number_not_in_the_table_is_reported_with_its_line(tmp_path):
    t, d = _files(tmp_path, "intro\nThe model is right 91% of the time on 600 claims.\n")
    bad = cn.check([d], t)
    assert bad == [f"{d}:2: 91% is not in numbers.md", f"{d}:2: 600 is not in numbers.md"]


def test_years_dates_identifiers_and_small_counts_are_not_statistics(tmp_path):
    t, d = _files(tmp_path, "Since 2015-12-31 and in 2026, ADR-0041 and M5-05 on labels_20261207_r1 cover four or 4 families.\n")
    assert cn.check([d], t) == []


def test_allow_lists_numbers_that_are_not_statistics(tmp_path):
    t, d = _files(tmp_path, "A 6-minute video at 720p.\n")
    assert cn.check([d], t) == [f"{d}:1: 720 is not in numbers.md"]
    assert cn.check([d], t, allow=["720"]) == []


def test_the_repository_table_parses():
    assert len(cn.table_numbers()) > 20
