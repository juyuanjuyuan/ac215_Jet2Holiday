"""Count the words of a blog post written in Markdown (M5-07.4: the blog must be 600-800 words).

    python3 scripts/count_words.py docs/blog/draft.md [--min 600 --max 800]

What counts: the words a reader reads in the post, title and headings included. Removed before counting: HTML comments, image lines
(`![alt](path)`: the alt text is for screen readers and is not part of the 600-800), the target of every link (its text counts),
Markdown markup (`#`, `*`, `_`, backticks, table bars, list markers), a Quarto page's YAML front matter and the `{fig-alt="..."}`
block after an image, and everything from a line `<!-- review notes -->` to the end of
the file (notes for the team that are not published). A word is a run of letters or digits, joined by an apostrophe or a hyphen, so
"don't", "first-reported" and "2.1" count once. Exit 1 if the count is outside --min/--max. Standard library only.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REVIEW_NOTES = re.compile(r"^<!--\s*review notes\s*-->\s*$", re.M | re.I)
COMMENT = re.compile(r"<!--.*?-->", re.S)
FRONT_MATTER = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*\n", re.S)  # Quarto page: title, authors, links
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)(?:\{[^}]*\})?")  # with a Quarto {fig-alt="..."} block
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
URL = re.compile(r"https?://\S+")
WORD = re.compile(r"[^\W_]+(?:['’.\-][^\W_]+)*")


def body(text: str) -> str:
    text = FRONT_MATTER.sub("", text)
    m = REVIEW_NOTES.search(text)
    if m:
        text = text[: m.start()]
    text = COMMENT.sub(" ", text)
    text = IMAGE.sub(" ", text)
    text = LINK.sub(r"\1", text)
    return URL.sub(" ", text)


def count(text: str) -> int:
    return len(WORD.findall(body(text)))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("--min", type=int, default=None)
    ap.add_argument("--max", type=int, default=None)
    args = ap.parse_args(argv)
    n = count(args.file.read_text(encoding="utf-8"))
    ok = (args.min is None or n >= args.min) and (args.max is None or n <= args.max)
    bounds = f" (allowed {args.min if args.min is not None else '-'}..{args.max if args.max is not None else '-'})"
    print(f"{args.file}: {n} words{bounds if args.min is not None or args.max is not None else ''}{'' if ok else ' OUT OF RANGE'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
