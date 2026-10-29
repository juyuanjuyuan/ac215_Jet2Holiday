import importlib.util
import random
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("d25_draw", REPO / "scripts" / "d25_draw.py")
d25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(d25)

# The format of Ken French's Siccodes12.txt (two industries, shortened).
SIC = """ 1 NoDur  Consumer Nondurables -- Food, Tobacco, Textiles, Apparel, Leather, Toys
          0100-0999
          2000-2399

11 Money  Finance
          6000-6999
"""


def test_ff12_map_and_lookup(tmp_path):
    p = tmp_path / "Siccodes12.txt"
    p.write_text(SIC)
    ranges, _ = d25.ff12_map(p)
    assert ranges == [(100, 999, 1, "NoDur"), (2000, 2399, 1, "NoDur"), (6000, 6999, 11, "Money")]
    assert d25.ff12(6022, ranges) == "Money"
    assert d25.ff12("2011", ranges) == "NoDur"
    assert d25.ff12(3571, ranges) == "Other"      # not listed: Other
    assert d25.ff12(None, ranges) == "Other"


def test_largest_remainder_sums_and_caps():
    a = d25.largest_remainder({"A": 5.0, "B": 3.0, "C": 2.0}, 7, {"A": 10, "B": 10, "C": 10})
    assert a == {"A": 4, "B": 2, "C": 1} and sum(a.values()) == 7
    capped = d25.largest_remainder({"A": 9.0, "B": 1.0}, 6, {"A": 3, "B": 10})
    assert capped == {"A": 3, "B": 3}


def test_es_draw_is_seeded_and_weighted():
    items, w = ["heavy", "x", "y", "z"], [24.0, 1.0, 1.0, 1.0]
    first = d25.es_draw(items, w, 2, random.Random("20261028:Money"))
    assert first == d25.es_draw(items, w, 2, random.Random("20261028:Money"))
    assert len(set(first)) == 2
    rng = random.Random(0)
    hits = sum("heavy" in d25.es_draw(items, w, 1, rng) for _ in range(20000))
    assert abs(hits / 20000 - 24 / 27) < 0.02
