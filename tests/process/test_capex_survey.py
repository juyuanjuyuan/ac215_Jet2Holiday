"""src/process/qc_capex_survey.py (M4-14.1 evidence for ADR-0029 item c): offline, synthetic companyfacts, no GCS."""
import json

import pytest

from src.process import qc_capex_survey as cs


def fact(start, end, val, accn, filed, form="10-Q"):
    return {"start": start, "end": end, "val": val, "accn": accn, "filed": filed, "form": form}


def cf(concepts: dict) -> dict:
    return {"facts": {"us-gaap": {c: {"units": {"USD": facts}} for c, facts in concepts.items()}}}


def ytd_year(y: int, accn_prefix: str, scale: float = 1.0, q_single: bool = False) -> list[dict]:
    """One calendar fiscal year of cash-flow facts: Q1, H1 YTD, 9M YTD, FY (and Q2, Q3 singles when q_single)."""
    out = [fact(f"{y}-01-01", f"{y}-03-31", 10 * scale, f"{accn_prefix}-q1", f"{y}-05-01"),
           fact(f"{y}-01-01", f"{y}-06-30", 25 * scale, f"{accn_prefix}-q2", f"{y}-08-01"),
           fact(f"{y}-01-01", f"{y}-09-30", 40 * scale, f"{accn_prefix}-q3", f"{y}-11-01"),
           fact(f"{y}-01-01", f"{y}-12-31", 60 * scale, f"{accn_prefix}-fy", f"{y + 1}-02-15", "10-K")]
    if q_single:
        out += [fact(f"{y}-04-01", f"{y}-06-30", 15 * scale, f"{accn_prefix}-q2", f"{y}-08-01"),
                fact(f"{y}-07-01", f"{y}-09-30", 15 * scale, f"{accn_prefix}-q3", f"{y}-11-01")]
    return out


@pytest.mark.parametrize("concept, expected", [
    ("PaymentsToAcquirePropertyPlantAndEquipment", True),
    ("PaymentsToAcquireProductiveAssets", True),
    ("PaymentsForCapitalImprovements", True),
    ("PaymentsToDevelopSoftware", True),
    ("PaymentsToAcquireRealEstate", True),
    ("PaymentsToAcquireBusinessesNetOfCashAcquired", False),
    ("PaymentsToAcquireAvailableForSaleSecuritiesDebt", False),
    ("PaymentsToAcquireEquityMethodInvestments", False),
    ("PaymentsForRepurchaseOfCommonStock", False),
    ("Revenues", False),
])
def test_candidate_pattern(concept, expected):
    assert cs.is_candidate(concept) is expected


def test_ytd_only_company_and_its_pick():
    data = cf({"PaymentsToAcquirePropertyPlantAndEquipment": ytd_year(2018, "a") + ytd_year(2019, "b"),
               "PaymentsToAcquireBusinessesNetOfCashAcquired": [fact("2019-01-01", "2019-12-31", 5, "b-fy", "2020-02-15", "10-K")]})
    rows, comp = cs.survey_company("0000000001", data)
    assert comp["n_fy"] == 2 and comp["n_pick_switches"] == 0
    assert comp["q_per_fy"] == 1.0 and comp["ytd_only"] is True
    assert comp["priority_concepts"] == "PaymentsToAcquirePropertyPlantAndEquipment"
    assert comp["other_payments"] == "PaymentsToAcquireBusinessesNetOfCashAcquired"
    ppe = next(r for r in rows if r["concept"] == "PaymentsToAcquirePropertyPlantAndEquipment")
    assert (ppe["n_Q"], ppe["n_H1_YTD"], ppe["n_M9_YTD"], ppe["n_FY"]) == (2, 2, 2, 2)


def test_single_quarter_reporter_is_not_ytd_only():
    _, comp = cs.survey_company("0000000002", cf({"PaymentsToAcquirePropertyPlantAndEquipment": ytd_year(2018, "a", q_single=True)}))
    assert comp["q_per_fy"] == 3.0 and comp["ytd_only"] is False


def test_pick_follows_priority_within_the_first_fy_filing_and_counts_switches():
    data = cf({
        "PaymentsToAcquireProductiveAssets": ytd_year(2018, "a") + ytd_year(2019, "b"),
        # from FY2019 the company also tags the first-priority concept in the same 10-K
        "PaymentsToAcquirePropertyPlantAndEquipment": [fact("2019-01-01", "2019-12-31", 55, "b-fy", "2020-02-15", "10-K")],
    })
    _, comp = cs.survey_company("0000000003", data)
    assert comp["fy_picks"] == ("2018-12-31:PaymentsToAcquireProductiveAssets;"
                                "2019-12-31:PaymentsToAcquirePropertyPlantAndEquipment")
    assert comp["n_pick_switches"] == 1


def test_a_twelve_month_column_in_a_10q_is_not_a_fiscal_year():
    ttm = [fact("2018-04-01", "2019-03-31", 70, "ttm-q1", "2019-05-01", "10-Q"),
           fact("2018-07-01", "2019-06-30", 72, "ttm-q2", "2019-08-01", "10-Q")]
    rows, comp = cs.survey_company("0000000006", cf({"PaymentsToAcquirePropertyPlantAndEquipment": ytd_year(2018, "a") + ttm}))
    assert comp["n_fy"] == 1 and comp["fy_picks"].startswith("2018-12-31:")
    assert rows[0]["n_FY"] == 1
    assert comp["q_per_fy"] == 1.0


def test_a_comparative_column_of_an_old_year_is_not_a_pick():
    old_fy = fact("2014-01-01", "2014-12-31", 50, "old-fy", "2015-02-15", "10-K")
    comparative = fact("2014-01-01", "2014-12-31", 50, "a-fy", "2017-02-15", "10-K")  # FY2014 repeated in the FY2016 10-K
    data = cf({"PaymentsToAcquirePropertyPlantAndEquipment": [old_fy, comparative] + ytd_year(2016, "a")})
    _, comp = cs.survey_company("0000000007", data)
    assert comp["fy_picks"] == "2016-12-31:PaymentsToAcquirePropertyPlantAndEquipment"


def test_negative_values_and_facts_before_2016_are_reported_but_not_counted_as_recent():
    data = cf({"PaymentsToAcquirePropertyPlantAndEquipment": ytd_year(2014, "old") + [
        fact("2018-01-01", "2018-12-31", -7, "neg-fy", "2019-02-15", "10-K")]})
    rows, comp = cs.survey_company("0000000004", data)
    assert comp["any_negative"] is True
    r = rows[0]
    assert r["n_FY"] == 1 and r["n_Q"] == 0           # the 2014 periods were first filed before 2016
    assert r["share_negative"] == pytest.approx(0.2)  # 1 of 5 facts


def test_company_without_payments_concepts():
    rows, comp = cs.survey_company("0000000005", cf({"Revenues": ytd_year(2018, "a")}))
    assert rows == [] and comp["has_candidate"] is False and comp["n_fy"] == 0


def test_run_writes_tables_and_summary_reconciles(tmp_path):
    store = {
        "0000000001": cf({"PaymentsToAcquirePropertyPlantAndEquipment": ytd_year(2018, "a")}),
        "0000000002": cf({"PaymentsForCapitalImprovements": ytd_year(2018, "b", q_single=True)}),
        "0000000003": cf({"Revenues": ytd_year(2018, "c")}),
    }

    def load(cik):
        if cik not in store:
            raise FileNotFoundError(cik)
        return store[cik]

    ciks = [("0000000001", "AAA"), ("0000000002", "BBB"), ("0000000003", "CCC"), ("0000000009", "ZZZ")]
    s = cs.run(tmp_path, ciks, load=load)
    assert s["universe"] == 4 and s["with_companyfacts"] == 3 and s["missing_companyfacts"] == ["0000000009"]
    assert s["with_priority_concept"] == 2 and s["with_fy_pick_since_2016"] == 2
    assert s["ytd_only_companies"] == 1 and s["single_quarter_companies"] == 1
    assert s["fy_pick_counts"] == {"PaymentsForCapitalImprovements": 1, "PaymentsToAcquirePropertyPlantAndEquipment": 1}
    companies = (tmp_path / "companies.csv").read_text().splitlines()
    assert len(companies) == 1 + 3                  # header + one row per company with companyfacts
    assert json.loads((tmp_path / "summary.json").read_text())["universe"] == 4
    assert (tmp_path / "concepts.csv").read_text().startswith("concept,candidate,in_priority,n_companies")
