"""B1: FinBERT-FLS (yiyanghkust/finbert-fls) decides forward-looking vs not; the B0 rule parser fills every other field.

This is the detailed proposal's baseline "FinBERT-FLS plus rule-based proposition parsing". The model is a 3-class sentence
classifier (Not FLS / Non-specific FLS / Specific FLS) fine-tuned on 10-K MD&A sentences. A sentence counts as forward-looking
when the arg-max class is not "Not FLS". torch/transformers are imported lazily (optional extra `finbert`), so B0 and the unit
tests run without them; tests pass a fake classifier with the same interface.
"""
from __future__ import annotations

from typing import Protocol, Sequence

from . import rules

NAME = "b1_finbert_fls"
VERSION = "0.1.0"


class FlsClassifier(Protocol):
    model_id: str
    revision: str

    def predict(self, texts: Sequence[str]) -> list[dict[str, float]]:
        """One {schema label: probability} dict per text; schema labels are not_fls / non_specific / specific."""


class FinbertFls:
    """CPU inference with a pinned model revision. Deterministic: eval mode, no sampling, fixed thread count."""

    def __init__(self, model_id: str, revision: str, labels: dict[str, str], batch_size: int = 32, max_length: int = 256, seed: int = 0):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        torch.manual_seed(seed)
        torch.set_num_threads(1)  # same reduction order on every run
        self.torch = torch
        self.model_id, self.revision = model_id, revision
        self.tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_id, revision=revision).eval()
        id2label = self.model.config.id2label
        if set(id2label.values()) != set(labels):
            raise ValueError(f"model labels {sorted(id2label.values())} != configured {sorted(labels)}")
        self.index_to_label = {int(i): labels[name] for i, name in id2label.items()}
        self.batch_size, self.max_length = batch_size, max_length
        self.n_truncated = 0

    def predict(self, texts: Sequence[str]) -> list[dict[str, float]]:
        out = []
        for i in range(0, len(texts), self.batch_size):
            batch = list(texts[i:i + self.batch_size])
            lengths = self.tokenizer(batch, truncation=False)["input_ids"]
            self.n_truncated += sum(len(x) > self.max_length for x in lengths)
            enc = self.tokenizer(batch, padding=True, truncation=True, max_length=self.max_length, return_tensors="pt")
            with self.torch.no_grad():
                probs = self.torch.softmax(self.model(**enc).logits, dim=-1).tolist()
            out += [{self.index_to_label[j]: p for j, p in enumerate(row)} for row in probs]
        return out


def decide(probs: dict[str, float]) -> str:
    """Arg-max class; ties broken by the fixed order not_fls < non_specific < specific (deterministic)."""
    order = ("not_fls", "non_specific", "specific")
    return max(order, key=lambda k: (probs[k], -order.index(k)))


def parse_batch(rows: Sequence[dict], clf: FlsClassifier) -> list[dict]:
    probs = clf.predict([r["text"] for r in rows])
    out = []
    for row, p in zip(rows, probs):
        label = decide(p)
        extractor = {"name": NAME, "version": VERSION, "model_id": clf.model_id, "model_revision": clf.revision,
                     "scores": {k: round(float(v), 6) for k, v in sorted(p.items())}}
        out.append(rules.parse(row, is_forward_looking=label != "not_fls", fls_specificity=label, extractor=extractor))
    return out
