"""B3 numbers: quantified magnitudes in a sentence.

Each entry: {text, value, unit, is_range, low, high, is_band}
  unit   pct | usd | bps | x | count
  value  pct as a percent number (5.0 for 5%), usd in dollars (1.2 billion -> 1.2e9), bps in basis points,
         x as a multiple, count with its scale word applied. For a range, the midpoint; `low`/`high` hold the ends.
  is_band  qualitative growth bands ("mid-single-digit", "low double-digit", "high teens") converted to a
           conventional percent range (single digit 1-9, low 1-3, mid 4-6, high 7-9; low teens 10-13 ...).
           They are conventions, not measurements, hence flagged.

Years, dates, times, quarter labels, form names and 1-2 digit footnote markers are not numbers here. A sign is
only captured for `(2.0)%`-style negatives; `($1,234)` is returned unsigned (documented limitation).
`has_quantified_magnitude(entries)` is true for any pct / usd / bps / x / band entry, or a count with a scale word.
"""
from __future__ import annotations

import re

_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+"
_SCALE_WORD = r"(?:trillion|billion|million|thousand|bn|mm|mn)\b"
_SCALE = rf"(?:\s?{_SCALE_WORD}|[bmk]\b)"
_CUR = r"(?:us\$|usd\s?|\$|€|£)\s?"
_PCT_UNIT = r"(?:%|\s?percent(?:age\s+points?)?\b|\s?per\s?cent\b|\s?percentage\s+points?\b)"
_BPS_UNIT = r"\s?(?:basis\s+points?|bps|bp)\b"
_BAND = (
    r"(?:(?:low|mid|high)(?:[- ]to[- ](?:low|mid|high))?[- ]?(?:single|double)[- ]digits?"
    r"|(?:low|mid|high)[- ]teens|double[- ]digits?|single[- ]digits?)"
)

_RX = re.compile(
    rf"(?P<mr>(?:(?P<mr_b>between\s+)|from\s+)?{_CUR}(?P<mr1>{_NUM})(?P<mr1s>{_SCALE})?\s?(?P<mr_sep>to|through|-|and)\s?(?:{_CUR})?(?P<mr2>{_NUM})(?P<mr2s>{_SCALE})?(?![\d%]))"
    rf"|(?P<pr>(?:(?P<pr_b>between\s+)|from\s+)?(?P<pr1>{_NUM})\s?(?:%|percent)?\s?(?P<pr_sep>to|through|-|and)\s?(?P<pr2>{_NUM}){_PCT_UNIT})"
    rf"|(?P<br>(?P<br1>{_NUM})\s?(?P<br_sep>to|through|-)\s?(?P<br2>{_NUM}){_BPS_UNIT})"
    rf"|(?P<mo>{_CUR}(?P<mo1>{_NUM})(?P<mo1s>{_SCALE})?(?!\d))"
    rf"|(?P<mw>(?P<mw1>{_NUM})\s?(?P<mw1s>{_SCALE_WORD})\s+(?:u\.?s\.?\s+)?dollars?)"
    rf"|(?P<ng>\((?P<ng1>{_NUM})\)\s?%)"
    rf"|(?P<pc>(?P<pc1>{_NUM}){_PCT_UNIT})"
    rf"|(?P<bp>(?P<bp1>{_NUM}){_BPS_UNIT})"
    rf"|(?P<xm>(?P<xm1>{_NUM})(?:\s?x\b|[- ]times\b))"
    rf"|(?P<bd>{_BAND})"
    rf"|(?P<cs>(?P<cs1>{_NUM})(?P<cs1s>{_SCALE}))"
    rf"|(?P<pl>(?<![\w.,$])(?P<pl1>{_NUM})(?!\w))"
)

_BAND_RANGE = {
    "low single": (1.0, 3.0), "mid single": (4.0, 6.0), "high single": (7.0, 9.0),
    "low double": (10.0, 14.0), "mid double": (15.0, 24.0), "high double": (25.0, 49.0),
    "single": (1.0, 9.0), "double": (10.0, 49.0),
    "low teens": (10.0, 13.0), "mid teens": (14.0, 16.0), "high teens": (17.0, 19.0),
}
_SCALES = {"trillion": 1e12, "billion": 1e9, "million": 1e6, "thousand": 1e3, "bn": 1e9, "mm": 1e6, "mn": 1e6, "b": 1e9, "m": 1e6, "k": 1e3}
_BEFORE_SKIP = re.compile(
    r"(?:\b(?:q|fy|h|item|note|notes|section|sections|page|pages|exhibit|rule|form|no|nos|part|chapter|fig|figure|table|ex|asc|topic|ifrs|sfas|fas|ias|asu)\s?\.?\s?-?\s?$"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s$|#\s?$|\d:$)",
    re.I,
)
_AFTER_SKIP = re.compile(r"^(?:\s?-\s?[kq]\b|:\d\d|\s?(?:st|nd|rd|th)\b|,\s20\d\d\b|\.\d)")
_YEAR = re.compile(r"(?:19|20)\d\d")


def _val(s: str) -> float:
    return float(s.replace(",", ""))


def _scale(token: str | None) -> float:
    return _SCALES.get(token.strip().lower(), 1.0) if token else 1.0


def _entry(text, value, unit, lo=None, hi=None, band=False) -> dict:
    return dict(text=text, value=value, unit=unit, is_range=lo is not None, low=lo, high=hi, is_band=band)


def _band(t: str) -> tuple[float, float] | None:
    toks = [x[:-1] if x == "digits" else x for x in re.split(r"[- ]+", t) if x and x != "to"]
    levels = [x for x in toks if x in ("low", "mid", "high")]
    if "teens" in toks:
        rs = [_BAND_RANGE[f"{lv} teens"] for lv in levels] or [(13.0, 19.0)]
    elif "single" in toks or "double" in toks:
        kind = "single" if "single" in toks else "double"
        rs = [_BAND_RANGE[f"{lv} {kind}"] for lv in levels] or [_BAND_RANGE[kind]]
    else:
        return None
    return min(r[0] for r in rs), max(r[1] for r in rs)


def extract_numbers(orig: str, norm: str) -> list[dict]:
    """`norm` is lex.match_text(orig) (same length); entries carry the original text."""
    out: list[dict] = []
    for m in _RX.finditer(norm):
        g = m.groupdict()
        text = orig[m.start():m.end()]
        if g["mr"]:
            if g["mr_sep"] == "and" and not g["mr_b"]:  # "$1 and $2": two numbers, not a range
                for sub in re.finditer(rf"{_CUR}({_NUM})({_SCALE})?", norm[m.start():m.end()]):
                    out.append(_entry(orig[m.start() + sub.start():m.start() + sub.end()], _val(sub.group(1)) * _scale(sub.group(2)), "usd"))
                continue
            s2 = g["mr2s"] or g["mr1s"]
            lo, hi = _val(g["mr1"]) * _scale(g["mr1s"] or s2), _val(g["mr2"]) * _scale(s2)
            out.append(_entry(text, (lo + hi) / 2, "usd", lo, hi))
        elif g["pr"]:
            if g["pr_sep"] == "and" and not g["pr_b"]:
                for sub in re.finditer(rf"({_NUM}){_PCT_UNIT}", norm[m.start():m.end()]):
                    out.append(_entry(orig[m.start() + sub.start():m.start() + sub.end()], _val(sub.group(1)), "pct"))
                continue
            lo, hi = _val(g["pr1"]), _val(g["pr2"])
            out.append(_entry(text, (lo + hi) / 2, "pct", lo, hi))
        elif g["br"]:
            lo, hi = _val(g["br1"]), _val(g["br2"])
            out.append(_entry(text, (lo + hi) / 2, "bps", lo, hi))
        elif g["mo"] or g["mw"]:
            out.append(_entry(text, _val(g["mo1"] or g["mw1"]) * _scale(g["mo1s"] or g["mw1s"]), "usd"))
        elif g["ng"]:
            out.append(_entry(text, -_val(g["ng1"]), "pct"))
        elif g["pc"]:
            out.append(_entry(text, _val(g["pc1"]), "pct"))
        elif g["bp"]:
            out.append(_entry(text, _val(g["bp1"]), "bps"))
        elif g["xm"]:
            out.append(_entry(text, _val(g["xm1"]), "x"))
        elif g["bd"]:
            b = _band(g["bd"])
            if b:
                out.append(_entry(text, (b[0] + b[1]) / 2, "pct", b[0], b[1], band=True))
        elif g["cs"]:
            out.append(_entry(text, _val(g["cs1"]) * _scale(g["cs1s"]), "count"))
        elif g["pl"]:
            raw = g["pl1"]
            before, after = norm[max(0, m.start() - 12):m.start()], norm[m.end():m.end() + 8]
            if _BEFORE_SKIP.search(before) or _AFTER_SKIP.match(after) or _YEAR.fullmatch(raw):
                continue
            if before.endswith("(") and after.startswith(")") and re.fullmatch(r"\d{1,2}", raw):  # footnote marker (1)
                continue
            if before.endswith("'") and re.fullmatch(r"\d\d", raw):  # Q1'21, FY'18
                continue
            if re.search(r"covid[- ]?$", before):
                continue
            out.append(_entry(text, _val(raw), "count"))
    return out


def has_quantified_magnitude(entries: list[dict]) -> bool:
    for e in entries:
        if e["unit"] in ("pct", "usd", "bps", "x"):
            return True
        if e["unit"] == "count" and re.search(_SCALE_WORD, e["text"], re.I):
            return True
    return False
