"""B1 logic with a fake classifier: no torch, no download (M2-05.3)."""
import pytest

from src.extract import schema
from src.extract.baselines import finbert_fls, rules


class FakeFls:
    model_id = "fake/finbert-fls"
    revision = "0" * 40

    def __init__(self, probs):
        self.probs = probs

    def predict(self, texts):
        return [self.probs[i % len(self.probs)] for i in range(len(texts))]


P_NOT = {"not_fls": 0.7, "non_specific": 0.2, "specific": 0.1}
P_SPEC = {"not_fls": 0.1, "non_specific": 0.2, "specific": 0.7}
P_NONSPEC = {"not_fls": 0.2, "non_specific": 0.5, "specific": 0.3}


@pytest.mark.parametrize("p,label", [(P_NOT, "not_fls"), (P_SPEC, "specific"), (P_NONSPEC, "non_specific"),
                                     ({"not_fls": 0.4, "non_specific": 0.4, "specific": 0.2}, "not_fls"),
                                     ({"not_fls": 0.2, "non_specific": 0.4, "specific": 0.4}, "non_specific")])
def test_decide_argmax_with_fixed_tie_break(p, label):
    assert finbert_fls.decide(p) == label


def test_parse_batch_only_changes_the_forward_looking_decision(seed_rows):
    recs = finbert_fls.parse_batch(seed_rows, FakeFls([P_NOT, P_SPEC, P_NONSPEC]))
    assert len(recs) == len(seed_rows)
    for i, (r, rec) in enumerate(zip(seed_rows, recs)):
        assert schema.errors(rec) == []
        label = ("not_fls", "specific", "non_specific")[i % 3]
        assert rec["fls_specificity"] == label and rec["is_forward_looking"] == (label != "not_fls")
        b0 = rules.parse(r, is_forward_looking=rec["is_forward_looking"])
        for k in ("metric", "direction", "target_period", "comparison", "magnitude", "conditionality", "hedge_strength", "resolvability_tier"):
            assert rec[k] == b0[k], k
        assert rec["extractor"]["name"] == "b1_finbert_fls" and rec["extractor"]["model_revision"] == "0" * 40
        assert set(rec["extractor"]["scores"]) == {"not_fls", "non_specific", "specific"}


def test_finbert_class_needs_torch_only_when_used():
    import importlib.util
    if importlib.util.find_spec("torch") is not None:
        pytest.skip("torch is installed (the finbert extra): the lazy-import guarantee is only observable without it")
    with pytest.raises(ImportError):
        finbert_fls.FinbertFls("x", "y", {}, 1, 8)
