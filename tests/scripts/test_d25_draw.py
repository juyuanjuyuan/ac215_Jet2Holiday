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


def test_cik_candidates_order_cusip_links_then_compustat():
    by_cusip = {"87227510": {"0000814184": False}, "69331C10": {"0001004980": True, "0000075488": False}}
    assert d25.cik_candidates("87227510", "0000019612", by_cusip) == [("0000814184", "cusip"), ("0000019612", "compustat")]
    assert d25.cik_candidates("69331C108", "0000075488", by_cusip) == [("0001004980", "cusip"), ("0000075488", "cusip")]
    assert d25.cik_candidates(None, "0000000001", by_cusip) == [("0000000001", "compustat")]
    assert d25.cik_candidates(None, None, by_cusip) == []


def test_sec_names_in_effect_in_2015_2016():
    sub = {"name": "TCF FINANCIAL CORP", "formerNames": [{"name": "CHEMICAL FINANCIAL CORP", "from": "1994-01-01T00:00:00.000Z",
                                                          "to": "2019-08-01T00:00:00.000Z"}]}
    assert d25.sec_names_2015_2016(sub) == ["CHEMICAL FINANCIAL CORP"]       # the current name came later
    sub["formerNames"][0]["to"] = "2016-03-01T00:00:00.000Z"
    assert d25.sec_names_2015_2016(sub) == ["CHEMICAL FINANCIAL CORP", "TCF FINANCIAL CORP"]
    assert d25.sec_names_2015_2016({"name": "X INC"}) == ["X INC"]
    late = {"name": "STRATEGY INC", "formerNames": [{"name": "MICROSTRATEGY INC", "from": "2017-01-01T00:00:00.000Z", "to": "2025-08-11T00:00:00.000Z"}]}
    assert d25.sec_names_2015_2016(late) == ["STRATEGY INC", "MICROSTRATEGY INC"]   # nothing dated covers 2015-2016: all names


def test_same_company_normalizes_names():
    assert d25.same_company("T C F FINANCIAL CORP", ["TCF FINANCIAL CORP"])
    assert d25.same_company("HERTZ GLOBAL HOLDINGS INC", ["Hertz Global Holdings, Inc"])
    assert d25.same_company("PROCTER & GAMBLE CO", ["PROCTER & GAMBLE Co"])
    assert d25.same_company("WORKDAY INC", ["Workday, Inc."])
    assert not d25.same_company("T C F FINANCIAL CORP", ["CHEMICAL FINANCIAL CORP"])
    assert not d25.same_company("DIME COMMUNITY BANCSHARES INC", ["BRIDGE BANCORP INC"])
    assert not d25.same_company("", ["X INC"])
    assert d25.same_company("ROBERT HALF INTERNATIONAL INC", ["HALF ROBERT INTERNATIONAL INC /DE/"])   # word order
    assert d25.same_company("LAM RESH CORP", ["LAM RESEARCH CORP"])                                    # CRSP abbreviations
    assert d25.same_company("SIMMONS 1ST NATIONAL CORP", ["SIMMONS FIRST NATIONAL CORP"])
    assert not d25.same_company("P G & E CORP", ["PACIFIC GAS & ELECTRIC Co"])                         # a subsidiary filer
    assert not d25.same_company("EXELON CORP", ["PECO ENERGY CO"])
