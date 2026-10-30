import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("d25_shards", REPO / "scripts" / "d25_shards.py")
d25s = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(d25s)

SHARD_OF = {"longtimenos": 1, "juyuanjuyuan": 2, "ewu18": 3, "paranxia919": 4, "emilyyyliuu": 5}


def test_assign_by_claim_and_the_50s_new_filings():
    meta = {"a1": {"cik": "0000000001"}, "a2": {"cik": "0000000001"}, "b1": {"cik": "0000000002"},
            "f_old": {"cik": "0000000050"}, "f_new": {"cik": "0000000050"}}
    claims = {"0000000001": "ewu18", "0000000002": "longtimenos", "0000000003": "paranxia919"}
    shards, unknown = d25s.assign(meta, claims, {"0000000050"}, {"f_old"}, SHARD_OF)
    assert shards == {1: ["b1"], 2: [], 3: ["a1", "a2"], 4: [], 5: ["f_new"]}   # f_old was extracted by ext_doc_v1
    assert unknown == []
    every = [a for v in shards.values() for a in v]
    assert len(every) == len(set(every))                                        # no filing in two shards


def test_assign_reports_ciks_in_neither_list():
    shards, unknown = d25s.assign({"x": {"cik": "0000000099"}}, {}, set(), set(), SHARD_OF)
    assert unknown == ["x"] and all(v == [] for v in shards.values())
