import pytest


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """Keep each phase's report on the test item (`item.rep_call`), so a fixture can tell after `yield` whether the test failed
    (test_browser.py saves a screenshot of the page then)."""
    rep = yield
    setattr(item, f"rep_{rep.when}", rep)
    return rep
