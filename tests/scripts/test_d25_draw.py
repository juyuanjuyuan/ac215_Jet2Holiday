import importlib.util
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


def test_draw_is_seeded_equal_probability_and_order_free():
    ind = {"Money": [{"cik": f"{i:010d}", "cap": 1e9 * (i + 1)} for i in range(8)], "Telcm": [{"cik": "0000000099", "cap": 1e12}]}
    alloc = {"Money": 3, "Telcm": 0}
    picked, prob = d25.draw(ind, alloc)
    assert len(picked) == 3 and len({e["cik"] for e in picked}) == 3
    assert prob["0000000000"] == prob["0000000007"] == 3 / 8 and prob["0000000099"] == 0
    shuffled = {"Money": list(reversed(ind["Money"])), "Telcm": ind["Telcm"]}
    assert d25.draw(shuffled, alloc)[0] == picked      # input order does not matter


def test_correct_ciks_by_permno_after_the_draw():
    rows = [{"cik": "0000019612", "permno": 10375, "prob": 0.105}, {"cik": "0000000001", "permno": 1, "prob": 0.2}]
    fix = [{"permno": "10375", "cik_drawn": "0000019612", "cik": "0000814184"}]
    out = d25.correct_ciks(rows, fix)
    assert out == [{"cik": "0000814184", "permno": 10375, "prob": 0.105}, rows[1]]   # probability and order unchanged
    assert d25.correct_ciks(rows, []) == rows
    for bad in ([{"permno": "10375", "cik_drawn": "0000000009", "cik": "0000814184"}],   # drawn with another CIK
                [{"permno": "77", "cik_drawn": "0000000077", "cik": "0000000078"}],     # not drawn
                [{"permno": "10375", "cik_drawn": "0000019612", "cik": "0000000001"}]): # CIK already in the list
        try:
            d25.correct_ciks(rows, bad)
        except SystemExit:
            continue
        raise AssertionError(bad)
