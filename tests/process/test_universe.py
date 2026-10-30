"""The companies `process` knows (ADR-0020): the 50 of universe.csv and the 300 of d25/added.csv. Reads tracked files only."""
from src.process import filings


def test_universe_is_the_50_and_the_300_keyed_by_cik():
    uni = filings.load_universe()
    src = [u["universe_source"] for u in uni.values()]
    assert len(uni) == 350 and src.count("top50_2015") == 50 and src.count("d25") == 300
    assert all(len(cik) == 10 and cik.isdigit() for cik in uni)
    top = [u for u in uni.values() if u["universe_source"] == "top50_2015"]
    add = [u for u in uni.values() if u["universe_source"] == "d25"]
    ranks = [int(u["rank"]) for u in top]
    assert len(set(ranks)) == 50 and min(ranks) == 1  # ranks among the 135 examined, with gaps where companies were excluded
    assert all(u["ff12"] is None and u["inclusion_prob"] is None for u in top)
    assert all(u["ff12"] and 0 < u["inclusion_prob"] <= 1 and u["rank"] == "NA" for u in add)
    orders = [u["order"] for u in sorted(uni.values(), key=lambda u: u["order"])]
    assert len(set(orders)) == 350 and [u["universe_source"] for u in sorted(uni.values(), key=lambda u: u["order"])][:50] == ["top50_2015"] * 50


def test_na_and_bool_helpers():
    assert filings._na("NA") is None and filings._na("") is None and filings._na("x") == "x"
    assert filings._bool("true") is True and filings._bool("false") is False and filings._bool("NA") is None


def test_universe_facts_record_the_d25_list():
    f = filings.universe_facts()
    assert f["included"] == 50 and f["d25"]["companies"] == 300 and f["d25"]["decision"] == "ADR-0020"
    assert f["d25"]["sha256"] == "2c1071a6eb9cf5c5fbbbf3bca81ef2489c5b9a5f6680f59556d215c4d0000021"  # ADR-0020 amendment (2 CIKs corrected); before: 4fc3d93b...baf6
