"""scripts/pool_heldout.py on the committed evidence (offline; reads only tables tracked in git)."""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import pool_heldout  # noqa: E402


def test_pooled_record_reproduces_both_parts(tmp_path):
    out = tmp_path / "pooled.json"
    pool_heldout.main(["--out", str(out)])
    d = json.loads(out.read_text())
    assert d["reproduced"]["m4_02"] == {"a0_numbers_equal": 34, "b2_numbers_equal": 24}
    assert d["reproduced"]["ms5_prospective"] == {"a0_numbers_equal": 34, "b2_numbers_equal": 24}
    assert d["a0"]["parts_n"] == {"m4_02": 561, "ms5_prospective": 44}
    assert d["a0"]["pooled"]["n"] == 605
    assert d["b2"]["points"]["t0"]["n_claims"] == 559 + 44
    assert d["what"].startswith("POOLED")


def test_committed_pooled_record_is_current(tmp_path):
    out = tmp_path / "pooled.json"
    pool_heldout.main(["--out", str(out)])
    new, old = json.loads(out.read_text()), json.loads((REPO / "docs/evidence/ms5/pooled/pooled.json").read_text())
    for k in ("sources", "reproduced", "a0", "b2"):
        assert pool_heldout.close(new[k], old[k]), k     # floats to a relative 1e-9: another platform may differ in the last digits
