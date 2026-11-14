"""Deliberate failure (M4-07 acceptance): an unused import for ruff and a failing test for pytest. Reverted in the next commit."""
import os


def test_ci_must_turn_red():
    assert 1 == 2, "deliberate failure to show that CI turns red"
