import datetime as dt

from src.process import fiscal

d = dt.date


def fp(end, m):
    r = fiscal.fiscal_period(end, m)
    return None if r is None else (r["fiscal_year"], r["fiscal_quarter"])


def test_fye_month_maps_nominal_dates_to_nearest_month_end():
    assert fiscal.fye_month("0926") == 9      # AAPL
    assert fiscal.fye_month("0201") == 1      # ROST: Saturday nearest Jan 31
    assert fiscal.fye_month("0103") == 12     # ILMN: Sunday nearest Dec 31
    assert fiscal.fye_month("1227") == 12     # INTC
    assert fiscal.fye_month("0731") == 7


def test_standard_and_52_53_week_calendars():
    assert fp(d(2016, 9, 24), 9) == (2016, 4)       # AAPL FY end, 6 days before month end
    assert fp(d(2016, 12, 31), 9) == (2017, 1)
    assert fp(d(2017, 4, 1), 9) == (2017, 2)
    assert fp(d(2021, 1, 3), 12) == (2020, 4)       # ILMN 53-week year ending Jan 3
    assert fp(d(2018, 2, 3), 1) == (2018, 4)        # ROST
    assert fp(d(2017, 12, 31), 3) == (2018, 3)      # EA, FY ends March
    assert fp(d(2018, 3, 31), 3) == (2018, 4)


def test_costco_12_12_12_16_week_quarters():
    assert fp(d(2015, 11, 22), 8) == (2016, 1)
    assert fp(d(2016, 2, 14), 8) == (2016, 2)
    assert fp(d(2016, 5, 8), 8) == (2016, 3)
    assert fp(d(2016, 8, 28), 8) == (2016, 4)


def test_stub_periods_are_ambiguous_not_guessed():
    assert fp(d(2018, 2, 28), 12) is None
    assert fp(d(2018, 5, 15), 12) is None
