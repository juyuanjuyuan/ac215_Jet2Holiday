"""Offline tests of the seed rule of upload.py (owner's decision 2026-10-30, docs/worklog/juyuanjuyuan/1030.md): seed_v0 is the seed
of the 50 and is written only for a run whose companies are exactly the 50. No GCS."""
from src.process import upload


def test_fifty_are_the_50_of_universe_ingest():
    f = upload._fifty()
    assert len(f) == 50 and all(len(c) == 10 and c.isdigit() for c in f)


def test_seed_v0_only_for_a_run_over_the_50():
    f = upload._fifty()
    assert upload.seed_applies(set(f), f)
    assert not upload.seed_applies(f | {"0000008868"}, f)  # more companies, e.g. the 350 of ADR-0020
    assert not upload.seed_applies(f - {min(f)}, f)        # the 50 with one company held
