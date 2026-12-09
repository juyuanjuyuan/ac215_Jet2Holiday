"""Check that every statistic in a draft (blog, video script, booth card) appears in docs/report/numbers.md (M5-05.7).

    python3 scripts/check_numbers.py docs/blog/draft.md [more files] [--numbers docs/report/numbers.md] [--allow 6 --allow 720]

A number in the draft matches when some value, interval end or n of the table, rounded to the draft's number of decimals, equals it;
a percentage matches the table's share times 100 (0.78 -> 78%). Not checked: years (1990-2039), dates, identifiers such as ADR-0041,
M5-05 or labels_20261207_r1, and whole numbers from 0 to 10. Exit 1 lists every unmatched number with its line. Standard library only.
"""
from __future__ import annotations

import argparse
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NUMBERS = REPO / "docs" / "report" / "numbers.md"
NUM = re.compile(r"(?<![\w.\-/])([-+\u2212]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(%?)(?![\d_\-/]|\.\d|,\d)")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
IDENT = re.compile(r"\b[A-Za-z][A-Za-z_]*[-_]\d[\w.\-]*")


def _dec(tok: str) -> Decimal | None:
    t = tok.replace("−", "-").replace(",", "").lstrip("+")
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def table_numbers(path: Path = NUMBERS) -> list[Decimal]:
    """Every value, interval end and n in the table rows of numbers.md."""
    out = []
    for line in path.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5 or not re.fullmatch(r"[A-Z]\d+[a-z]?", cells[0]):
            continue
        for cell in cells[2:5]:  # value, interval, n
            for tok, _ in NUM.findall(cell):
                d = _dec(tok)
                if d is not None:
                    out.append(d)
    return out


def _places(d: Decimal) -> int:
    return max(0, -d.as_tuple().exponent)


def matches(draft: Decimal, pct: bool, table: list[Decimal]) -> bool:
    nd = _places(draft)
    q = Decimal(1).scaleb(-nd)
    for t in table:
        cand = t * 100 if pct else t  # a percentage is a share times 100
        # a draft may drop the sign ("lower by 0.34 points"), so the absolute values are compared too
        if abs(cand).quantize(q, rounding=ROUND_HALF_UP) == abs(draft):
            return True
    return False


def draft_numbers(text: str):
    """(line number, token, Decimal, is_percent) of every statistic-like number in the text."""
    for i, line in enumerate(text.splitlines(), 1):
        clean = IDENT.sub(" ", DATE.sub(" ", line))
        for m in NUM.finditer(clean):
            tok, pct = m.group(1), m.group(2) == "%"
            d = _dec(tok)
            if d is None:
                continue
            if not pct and d == d.to_integral_value() and (0 <= abs(d) <= 10 or 1990 <= d <= 2039) and "," not in tok:
                continue
            yield i, tok + m.group(2), d, pct


def check(files: list[Path], numbers: Path = NUMBERS, allow: list[str] | None = None) -> list[str]:
    table = table_numbers(numbers)
    allowed = {_dec(a) for a in (allow or [])}
    bad = []
    for f in files:
        for i, tok, d, pct in draft_numbers(f.read_text()):
            if d in allowed or matches(d, pct, table):
                continue
            bad.append(f"{f}:{i}: {tok} is not in {numbers.name}")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--numbers", type=Path, default=NUMBERS)
    ap.add_argument("--allow", action="append", default=[], help="a number that is not a statistic (e.g. 6 minutes, 720p)")
    a = ap.parse_args(argv)
    bad = check(a.files, a.numbers, a.allow)
    for b in bad:
        print(b)
    print(f"{len(bad)} number(s) not in {a.numbers}" if bad else "every number is in the table")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
