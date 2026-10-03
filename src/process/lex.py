"""Versioned lexicon loader (src/process/lexicons/*.yaml) and the shared matching-text normalisation.

All matching runs on `match_text(s)`: lower-case with curly quotes and dashes mapped to ASCII, 1:1 by
character so a match offset in the normalised copy is the same offset in the original string.
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path

import yaml

LEX_DIR = Path(__file__).parent / "lexicons"

_MAP = {
    ord("‘"): "'", ord("’"): "'", ord("‛"): "'", ord("′"): "'", ord("ʼ"): "'",
    ord("“"): '"', ord("”"): '"', ord("‟"): '"', ord("″"): '"',
    ord("–"): "-", ord("—"): "-", ord("―"): "-", ord("−"): "-", ord("‐"): "-",
    ord("‑"): "-", ord(" "): " ", ord("…"): ".",
}


def match_text(s: str) -> str:
    t = s.translate(_MAP).lower()
    if len(t) != len(s):  # a character whose lower() changes the length (e.g. dotted capital I)
        t = "".join((c.lower() if len(c.lower()) == 1 else c) for c in s.translate(_MAP))
    return t


@lru_cache(maxsize=None)
def _load(name: str) -> dict:
    return yaml.safe_load((LEX_DIR / f"{name}.yaml").read_text())


def lexicon_versions() -> dict[str, dict]:
    """{file stem: {version, sha256}} for the manifest."""
    out = {}
    for p in sorted(LEX_DIR.glob("*.yaml")):
        raw = p.read_bytes()
        out[p.stem] = {"version": yaml.safe_load(raw).get("version"), "sha256": hashlib.sha256(raw).hexdigest()}
    return out


class NamedLex:
    """A set of named regexes; `hits` returns (start, end, key, matched_text) left to right, non-overlapping."""

    def __init__(self, patterns: dict[str, str]):
        self.keys = list(patterns)
        self.rx = re.compile("|".join(f"(?P<{k}>{v})" for k, v in patterns.items()))

    def hits(self, s: str) -> list[tuple[int, int, str, str]]:
        return [(m.start(), m.end(), m.lastgroup, m.group(0)) for m in self.rx.finditer(s)]


class GroupLex:
    """Categories of regex lists: `categories['increase'] = compiled alternation`."""

    def __init__(self, groups: dict[str, list[str]]):
        self.rx = {k: re.compile("|".join(f"(?:{p})" for p in v)) for k, v in groups.items()}

    def hits(self, s: str, cat: str) -> list[tuple[int, int, str]]:
        return [(m.start(), m.end(), m.group(0)) for m in self.rx[cat].finditer(s)]


@lru_cache(maxsize=None)
def fls_cues() -> NamedLex:
    return NamedLex(_load("fls_cues")["patterns"])


@lru_cache(maxsize=None)
def future_time() -> NamedLex:
    return NamedLex(_load("future_time")["patterns"])


@lru_cache(maxsize=None)
def conditional() -> NamedLex:
    return NamedLex(_load("conditional")["patterns"])


@lru_cache(maxsize=None)
def metric_families() -> dict[str, re.Pattern]:
    return {k: re.compile(v) for k, v in _load("metrics")["families"].items()}


@lru_cache(maxsize=None)
def direction() -> GroupLex:
    d = _load("direction")
    return GroupLex({k: d[k] for k in ("increase", "decrease", "flat")})


@lru_cache(maxsize=None)
def tone() -> GroupLex:
    d = _load("tone")
    return GroupLex({k: d[k] for k in ("hedge", "booster")})


@lru_cache(maxsize=None)
def boilerplate() -> tuple[NamedLex, re.Pattern]:
    d = _load("boilerplate")
    return NamedLex(d["markers"]), re.compile(d["headings"], re.I)


@lru_cache(maxsize=None)
def horizon_cfg() -> dict:
    d = _load("horizon")
    return {
        "vague": re.compile("|".join(f"(?:{p})" for p in d["vague"])),
        "relative": {k: (re.compile(v[0]), v[1]) for k, v in d["relative"].items()},
    }


@lru_cache(maxsize=None)
def abbreviations() -> dict[str, frozenset]:
    d = _load("abbreviations")
    return {k: frozenset(d[k]) for k in ("always", "corporate", "ampm", "months", "starters", "timezones")}
