import csv
import datetime as dt

import pytest

from src.process import t0

NINE = {"0000899866", "0000718877", "0000816284", "0000804753", "0001001082", "0001532063", "0001308161", "0000908937", "0001618921"}


def test_override_ciks_are_the_nine_from_the_audit():
    assert set(t0.load_overrides()) == NINE


def test_utc_rule_converts_to_eastern_date():
    ov = t0.load_overrides()
    assert t0.compute_t0("2018-01-25T12:30:24.000Z", "0000320193", ov) == (dt.date(2018, 1, 25), "utc")
    # 20:30 ET (EST, UTC-5) is already the next UTC day: the ET date is the 25th
    assert t0.compute_t0("2018-01-26T01:30:00.000Z", "0000320193", ov) == (dt.date(2018, 1, 25), "utc")
    # same in summer (EDT, UTC-4): 23:30 EDT on the 9th is 03:30Z on the 10th
    assert t0.compute_t0("2018-07-10T03:30:00.000Z", "0000320193", ov) == (dt.date(2018, 7, 9), "utc")
    # 00:30Z is 19:30/20:30 ET the day before
    assert t0.compute_t0("2018-07-10T00:30:00.000Z", "0000320193", ov)[0] == dt.date(2018, 7, 9)


def test_et_labeled_z_rule_takes_the_date_as_written():
    ov = t0.load_overrides()
    cik = "0001001082"  # DISH
    assert t0.compute_t0("2024-08-13T17:13:57.000Z", cik, ov) == (dt.date(2024, 8, 13), "et_labeled_z")
    # a late evening ET stamp must NOT be shifted by a UTC conversion
    assert t0.compute_t0("2024-08-13T22:30:00.000Z", cik, ov) == (dt.date(2024, 8, 13), "et_labeled_z")
    assert t0.compute_t0("2024-08-13T22:30:00.000Z", "0000320193", ov)[0] == dt.date(2024, 8, 13)  # utc rule: 18:30 EDT same day
    assert t0.compute_t0("2024-08-13T02:30:00.000Z", "0000320193", ov)[0] == dt.date(2024, 8, 12)  # utc rule: 22:30 EDT previous day


def test_header_acceptance_is_eastern_wall_clock():
    assert t0.header_acceptance_date("20180125073024") == dt.date(2018, 1, 25)
    assert t0.header_acceptance_et("20180125073024") == dt.datetime(2018, 1, 25, 7, 30, 24)


def test_check_overrides_detects_disagreement(tmp_path):
    uni = tmp_path / "u.csv"
    rows = [{"ticker_2015": tk, "cik": c, "included": "true"} for c, tk in t0.load_overrides().items()]
    with open(uni, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ticker_2015", "cik", "included"])
        w.writeheader()
        w.writerows(rows)
    aud = tmp_path / "a.csv"
    acc_to_cik = {f"acc-{i}": c for i, c in enumerate(sorted(NINE))}
    with open(aud, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["accession", "class"])
        w.writeheader()
        w.writerows({"accession": a, "class": "(b) ET wall-clock labelled Z"} for a in acc_to_cik)
    ev = t0.check_overrides(uni, aud, acc_to_cik)
    assert ev["audit_class_b_rows"] == 9
    # an extra (b) company in the audit that the yaml does not know -> must fail loudly
    acc_to_cik["acc-x"] = "0000320193"
    with open(aud, "a", newline="") as f:
        csv.writer(f).writerow(["acc-x", "(b) ET wall-clock labelled Z"])
    with pytest.raises(AssertionError):
        t0.check_overrides(uni, aud, acc_to_cik)
