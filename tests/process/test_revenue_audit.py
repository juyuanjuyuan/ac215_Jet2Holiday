"""Pure logic of the revenue-concept audit tool (src/process/qc_revenue_audit.py). Offline, inline fixtures only."""
import datetime as dt

import pandas as pd

from src.process import qc_revenue_audit as q

D = dt.date


def test_candidate_set_definition():
    assert q.is_candidate("Revenues") and q.is_candidate("SalesRevenueNet") and q.is_candidate("RevenueFromContractWithCustomerExcludingAssessedTax")
    assert q.is_candidate("BusinessAcquisitionsProFormaRevenue")  # by the stated name rule; the audit later shows it is not a revenue to select
    for bad in ("CostOfRevenue", "DeferredRevenue", "RevenueRemainingPerformanceObligation", "AccountsReceivableRevenue", "SellingExpenseSales", "PercentageOfRevenue"):
        assert not q.is_candidate(bad), bad
    assert not q.is_candidate("AvailableForSaleSecurities")  # "ForSaleSecurities" must not match "Sales" (case-sensitive)
    assert not q.is_candidate("NetIncomeLoss")


def test_largest_prefers_value_then_priority_then_name():
    assert q.largest({"A": 5.0, "Revenues": 9.0, "B": 9.0}) == ("Revenues", 9.0)  # tie on value: earlier entry of the priority list wins
    assert q.largest({"Z": 9.0, "A": 9.0}) == ("A", 9.0)                              # no priority entry: alphabetical


def _facts():
    rows = [("Revenues", D(2022, 1, 1), D(2022, 12, 31), 54.0, "a1", D(2023, 2, 1), "FY"),
            ("RevenueFromContractWithCustomerIncludingAssessedTax", D(2022, 1, 1), D(2022, 12, 31), 1.1, "a1", D(2023, 2, 1), "FY"),
            ("Revenues", D(2022, 1, 1), D(2022, 12, 31), 99.0, "a2", D(2024, 2, 1), "FY"),      # another accession: must not leak in
            ("SalesRevenueNet", D(2022, 1, 2), D(2022, 12, 31), 7.0, "a1", D(2023, 2, 1), "FY")]  # start 1 day off: a different raw pair
    return pd.DataFrame(rows, columns=["concept", "start", "end", "val", "accn", "filed", "ptype"])


def test_period_candidates_same_accession_and_identical_raw_pair():
    cands, pair = q.period_candidates(_facts(), "a1", "FY", D(2022, 1, 1), D(2022, 12, 31), "Revenues")
    assert cands == {"Revenues": 54.0, "RevenueFromContractWithCustomerIncludingAssessedTax": 1.1}
    assert pair == (D(2022, 1, 1), D(2022, 12, 31))
    assert q.period_candidates(_facts(), "a3", "FY", D(2022, 1, 1), D(2022, 12, 31), None) == ({}, None)


def _fin(rows):
    df = pd.DataFrame(rows, columns=["cik", "period_end", "period_type", "revenue_first_reported"])
    df["period_status"], df["derived"] = "ok", False
    return df


def test_adjacency_flags_both_members_and_respects_gap_and_type():
    fin = _fin([("c", D(2021, 3, 31), "Q", 100.0), ("c", D(2021, 6, 30), "Q", 110.0), ("c", D(2021, 9, 30), "Q", 10.0),   # 10/110 < 0.4
                ("c", D(2022, 3, 31), "Q", 100.0),                                                                          # >130 days after the previous: not compared
                ("c", D(2021, 12, 31), "FY", 400.0), ("c", D(2022, 12, 31), "FY", 410.0)])
    out = q.adjacency_flags(fin)
    flagged = {(r.period_end, r.period_type) for r in out.itertuples() if r.flag_adjacent}
    assert flagged == {(D(2021, 6, 30), "Q"), (D(2021, 9, 30), "Q")}
    assert out[(out.period_end == D(2021, 9, 30))].adj_ratio_prev.iloc[0] == 10.0 / 110.0


def test_match_candidates_tolerance_and_ties():
    c = [{"concept": "A", "value": 3538.0}, {"concept": "B", "value": 3531.0}, {"concept": "C", "value": 4247.0}]
    assert q.match_candidates(3538.0, c) == "A|B"          # 3531 is 0.2% lower: inside the 0.5% tolerance, so both are listed
    assert q.match_candidates(4247.0, c) == "C"
    assert q.match_candidates(1000.0, c) == "none_of_candidates"


def test_wilson_interval():
    lo, hi = q.wilson(0, 100)
    assert lo == 0.0 and 0.036 < hi < 0.038
    assert q.wilson(5, 10)[0] < 0.5 < q.wilson(5, 10)[1]


def test_evidence_extraction_finds_label_row_header_and_unit():
    text = "\n".join(["Some prose", "CONSOLIDATED STATEMENTS OF OPERATIONS (dollars in millions, except per share data)",
               "Year Ended December 31,", "2022 | 2021 | 2020", "REVENUES | $54,022 | $51,682 | $48,097", "COSTS AND EXPENSES:", "Sales and marketing | 3,585 | 3,256 | 3,000"])
    ev = q.build_evidence(text, "FY")
    assert len(ev) == 1 and ev[0]["row"].startswith("REVENUES | $54,022")
    assert ev[0]["period_header"][0] == "Year Ended December 31," and "2022 | 2021 | 2020" in ev[0]["period_header"]
    assert "dollars in millions" in ev[0]["unit_note"]
    assert "Sales and marketing" not in ev[0]["row"]  # an expense line is not a revenue label


def test_evidence_respects_budget_and_card_id_is_stable():
    block = ["(in millions)", "Three Months Ended March 31,", "2022 | 2021", "Total revenues | 100 | 90", "Other | 1 | 2"]
    text = "\n".join(block * 12)
    ev = q.build_evidence(text, "Q")
    assert 1 <= len(ev) <= 5
    assert sum(len(x) for e in ev for x in e["before"] + e["after"] + e["period_header"] + [e["row"]] + ([e["unit_note"]] if e["unit_note"] else [])) <= q.EVIDENCE_BUDGET + 250
    assert q.card_id("0001", "a", D(2022, 1, 1), D(2022, 12, 31), "FY") == q.card_id("0001", "a", D(2022, 1, 1), D(2022, 12, 31), "FY")
    assert q.card_id("0001", "a", D(2022, 1, 1), D(2022, 12, 31), "FY") != q.card_id("0001", "b", D(2022, 1, 1), D(2022, 12, 31), "FY")
