"""scripts/count_words.py (M5-07.4): the word count of a Markdown blog post, without image lines, link targets, comments and the
review notes for the team."""
import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("count_words", REPO / "scripts" / "count_words.py")
cw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cw)


def test_words_markup_links_and_images():
    text = """# A title here

Revenue of USD 2.1 billion, don't forget **first-reported** facts.
See [the repository](https://github.com/x/y) or https://example.org/page.

![A long alt text that must not count at all](figures/a.png)
<!-- a comment that does not count -->
- a list item
| a | table |
"""
    # title 3; sentence: Revenue of USD 2.1 billion don't forget first-reported facts = 9; See the repository or = 4;
    # list: a list item = 3; table: a table = 2
    assert cw.count(text) == 3 + 9 + 4 + 3 + 2


def test_review_notes_are_not_counted():
    text = "One two three.\n\n<!-- review notes -->\nThese notes have many many words in them.\n"
    assert cw.count(text) == 3


def test_bounds_and_exit_code(tmp_path, capsys):
    f = tmp_path / "post.md"
    f.write_text("word " * 10, encoding="utf-8")
    assert cw.main([str(f), "--min", "5", "--max", "20"]) == 0
    assert "10 words" in capsys.readouterr().out
    assert cw.main([str(f), "--min", "600", "--max", "800"]) == 1
    assert "OUT OF RANGE" in capsys.readouterr().out


def test_quarto_front_matter_and_fig_alt_are_not_counted():
    text = """---
title: "A project name"
author:
  - name: Someone Here
---

One two three.

![Short caption here.](app.png){fig-alt="A long description for screen readers that must not count."}
"""
    assert cw.count(text) == 3
