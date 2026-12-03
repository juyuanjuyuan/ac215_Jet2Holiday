"""Offline fixtures for src/selection: synthetic populations with a known selection mechanism and a small synthetic label store.
No GCS, no network, no gitignored input."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def _sigmoid(z):
    return 1 / (1 + np.exp(-z))


def synthetic(n: int = 12000, companies: int = 150, mechanism: str = "mar", seed: int = 7) -> tuple[pd.DataFrame, float]:
    """A population with tier, quarters ahead, form and year; Y for every row (the truth) and R from the mechanism:
    `mar`: R depends on tier and quarters ahead only (missing at random given X);
    `mnar`: R depends on Y itself (fulfilled claims are scored more often), which no X can explain.
    Returns the frame (Y set to NaN where R = 0, as in the label store) and the true population rate."""
    rng = np.random.default_rng(seed)
    tier = rng.choice([1, 2, 3], size=n, p=[0.45, 0.30, 0.25])
    qa = rng.integers(0, 5, size=n)
    y = rng.random(n) < _sigmoid(-0.6 + 0.7 * tier - 0.15 * qa)
    if mechanism == "mar":
        r = rng.random(n) < _sigmoid(-3.0 + 1.2 * tier - 0.3 * qa)
    elif mechanism == "mnar":
        r = rng.random(n) < _sigmoid(-2.5 + 1.8 * y + 0.4 * tier)
    else:
        raise ValueError(mechanism)
    df = pd.DataFrame({
        "cik": rng.integers(0, companies, size=n).astype(str), "tier": tier, "quarters_ahead": qa, "family": "revenue",
        "doc_type": rng.choice(["8-K", "10-Q", "10-K"], size=n), "section": rng.choice(["press_release", "mdna"], size=n),
        "year": rng.integers(2016, 2025, size=n), "R": r.astype(int), "Y": np.where(r, y.astype(float), np.nan),
    })
    df["kind"] = np.where(df["R"] == 1, "scored", "data_missing")
    return df, float(y.mean())


@pytest.fixture
def mar():
    return synthetic(mechanism="mar")


@pytest.fixture
def mnar():
    return synthetic(mechanism="mnar")
