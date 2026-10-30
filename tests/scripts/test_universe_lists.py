import csv
import importlib.util
import io
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("universe_lists", REPO / "scripts" / "universe_lists.py")
ul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ul)


def rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def test_committed_files_match_the_code():
    for path, text in ul.build().items():
        assert path.read_text() == text, f"{path} differs: run scripts/universe_lists.py"


def test_ingest_all_is_the_50_then_the_300():
    current, added = ul.read_csv(ul.CURRENT), ul.read_csv(ul.ADDED)
    out = rows(ul.ingest_all(current, added))
    assert len(current) == 50 and len(added) == 300 and len(out) == 350
    assert [r["cik"] for r in out[:50]] == [r["cik"].zfill(10) for r in current]
    assert [r["cik"] for r in out[50:]] == [r["cik"] for r in added]
    assert len({r["cik"] for r in out}) == 350 and len({r["ticker"] for r in out}) == 350
    assert all(len(r["cik"]) == 10 and r["cik"].isdigit() for r in out)


def test_claims_split_evenly_within_every_industry():
    added = ul.read_csv(ul.ADDED)
    out = rows(ul.claims(added))
    assert sorted(r["cik"] for r in out) == sorted(r["cik"] for r in added)
    assert Counter(r["handle"] for r in out) == {h: 75 for h in ul.HANDLES}
    by_ind = defaultdict(Counter)
    for r in out:
        by_ind[r["ff12"]][r["handle"]] += 1
    for ind, c in by_ind.items():
        counts = [c.get(h, 0) for h in ul.HANDLES]
        assert max(counts) - min(counts) <= 1, (ind, counts)


def test_claims_are_deterministic_and_follow_the_seed():
    added = ul.read_csv(ul.ADDED)
    assert ul.claims(added) == ul.claims(added)
    assert ul.claims(added, seed=1) != ul.claims(added)
