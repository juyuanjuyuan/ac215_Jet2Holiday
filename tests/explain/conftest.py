"""Offline fixtures for src/explain (M4-10.9): synthetic facts, passages and sentences, and a fake LLM client. No GCS, no network,
no `claude` CLI, no gitignored input."""
import copy
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

RATE_C = {"n": 10, "k": 7, "rate": 0.7, "interval": {"low": 0.3968, "high": 0.8922, "level": 0.95, "method": "wilson"}}
RATE_P = {"n": 400, "k": 300, "rate": 0.75, "interval": {"low": 0.7056, "high": 0.79, "level": 0.95, "method": "wilson"}}
FACTS = {
    "claim_id": "abc#1", "cik": "0000000001", "company": "ACME", "metric_family": "revenue", "horizon": "full_year",
    "target_period": "FY2023", "claim_text": "We expect full year revenue of $1.2 billion to $1.3 billion.", "accession": "0000000001-23-000010",
    "sent_id": "s_claim", "filing_url": "https://www.sec.gov/Archives/edgar/data/1/000000000123000010/", "t0": "2023-02-01",
    "split": "development", "threshold": {"op": "between", "value": None, "low": 1.2e9, "high": 1.3e9, "unit": "USD"},
    "probability": {"p_fulfilled": 0.8123, "interval": {"low": 0.79, "high": 0.83, "level": 0.95, "method": "wilson"},
                    "source": "base_rate", "as_of": "2023-02-01"},
    "base_n": 3562, "model_version": None, "dynamic": None, "first_issue_id": None,
    "track_record": {"before": "2023-02-01", "company": RATE_C, "peer": RATE_P},
    "notice": "Data notice. Not investment advice. A miss is not an accusation of bad faith.",
    "passages": [
        {"sent_id": "p1", "accession": "0000000001-22-000050", "form": "8-K", "accepted_on": "2022-10-20",
         "text": "Revenue grew 9% in the third quarter.", "score": 3.1, "filing_url": "https://x/1"},
        {"sent_id": "p2", "accession": "0000000001-22-000040", "form": "10-Q", "accepted_on": "2022-08-01",
         "text": "Backlog reached $2.4 billion at quarter end.", "score": 2.0, "filing_url": "https://x/2"},
    ],
    "drivers": [],
}
DRIVERS = [{"group": "reported_so_far", "label": "what the company had already reported for the period", "sign": "raises",
            "effect": 0.12, "listed": True},
           {"group": "time", "label": "how much of the target period had passed", "sign": "lowers", "effect": -0.01, "listed": False}]


@pytest.fixture
def facts():
    return copy.deepcopy(FACTS)


@pytest.fixture
def dyn_facts():
    f = copy.deepcopy(FACTS)
    f["probability"] = {"p_fulfilled": 0.6421, "interval": None, "source": "dynamic", "as_of": "2025-11-24"}
    f["t0"], f["target_period"], f["split"], f["base_n"] = "2025-08-01", "FY2025", "live", None
    f["track_record"]["before"] = "2025-11-24"
    f["model_version"] = "m4-11-b2p:bundle"
    f["drivers"] = copy.deepcopy(DRIVERS)
    return f


@pytest.fixture
def cfg():
    import yaml
    return yaml.safe_load((REPO / "src/explain/config/explain_v1.yaml").read_text())


class FakeLLM:
    """Answers in order from `texts` (one per call) and records the calls."""

    def __init__(self, texts):
        self.texts, self.calls = list(texts), []

    def __call__(self, model, system, user, schema):
        self.calls.append((model, system, user))
        t = self.texts.pop(0)
        return {"answer": {"text": t}, "error": None, "seconds": 1.0, "tokens": 100, "model_used": model}


@pytest.fixture
def fake():
    return FakeLLM


def sentences(rows):
    base = {"form": "8-K", "n_words": 10, "is_heading": False, "is_safe_harbor": False, "boilerplate_score": 0.0}
    return pd.DataFrame([{**base, **r} for r in rows])
