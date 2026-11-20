"""Capex columns of fin_periods (src/process/capex.py, ADR-0044), offline on synthetic companyfacts. One test per ADR item, plus
gate G3's guarantee that the columns that existed before are unchanged, and the point-in-time behaviour of as_of."""
import datetime as dt
import json

import pandas as pd
import pytest

from src.process import capex, stage_xbrl, xbrl

D = dt.date
CIK = "0000000001"
PPE = "PaymentsToAcquirePropertyPlantAndEquipment"
PROD = "PaymentsToAcquireProductiveAssets"
REV = [100, 110, 120, 130]
CAPEX = [10, 15, 15, 20]  # Q1..Q4 of every year; reported year-to-date: 10, 25, 40, 60


def accn(y, q):
    return f"a{y}{q}"


def filed(y, q):
    return {"q1": f"{y}-05-01", "q2": f"{y}-08-01", "q3": f"{y}-11-01", "k": f"{y + 1}-02-15"}[q]


def f(start, end, val, acc, fd, form):
    return {"start": start, "end": end, "val": val, "accn": acc, "filed": fd, "form": form, "fy": 2099, "fp": "Q9"}


def company(years=(2017, 2018), capex_by_year=None, extra=None, single_quarters=False):
    """Revenue reported by single quarter and YTD; capex year-to-date only (Q1, H1, 9M in the 10-Qs, FY in the 10-K).
    capex_by_year: {year: (concept, [ytd Q1, H1, 9M, FY])}; None values are left out. extra: {concept: [facts]}."""
    facts: dict[str, list] = {"SalesRevenueNet": []}
    ends = ["03-31", "06-30", "09-30"]
    for y in years:
        for i, q in enumerate(("q1", "q2", "q3")):
            facts["SalesRevenueNet"].append(f(f"{y}-{['01-01', '04-01', '07-01'][i]}", f"{y}-{ends[i]}", REV[i], accn(y, q), filed(y, q), "10-Q"))
            if i:
                facts["SalesRevenueNet"].append(f(f"{y}-01-01", f"{y}-{ends[i]}", sum(REV[:i + 1]), accn(y, q), filed(y, q), "10-Q"))
        facts["SalesRevenueNet"].append(f(f"{y}-01-01", f"{y}-12-31", sum(REV), accn(y, "k"), filed(y, "k"), "10-K"))
        concept, ytd = (capex_by_year or {}).get(y, (PPE, [10, 25, 40, 60]))
        for v, q, end, form in zip(ytd, ("q1", "q2", "q3", "k"), ends + ["12-31"], ("10-Q", "10-Q", "10-Q", "10-K")):
            if v is not None:
                facts.setdefault(concept, []).append(f(f"{y}-01-01", f"{y}-{end}", v, accn(y, q), filed(y, q), form))
        if single_quarters:
            for i, q in ((1, "q2"), (2, "q3")):
                facts.setdefault(concept, []).append(
                    f(f"{y}-{['01-01', '04-01', '07-01'][i]}", f"{y}-{ends[i]}", CAPEX[i] + 1, accn(y, q), filed(y, q), "10-Q"))
    for c, fs in (extra or {}).items():
        facts.setdefault(c, []).extend(fs)
    return {"cik": 1, "facts": {"us-gaap": {c: {"units": {"USD": fs}} for c, fs in facts.items()}}}


def build(monkeypatch, cf):
    """Stage C's per-company sequence (stage_xbrl.build_fin_periods) on one synthetic company."""
    monkeypatch.setattr(xbrl, "load_companyfacts", lambda cik: cf)
    dim = pd.DataFrame([{"cik": CIK, "fye_month": 12, "ticker_2015": "SYN"}])
    fin, _ = stage_xbrl.build_fin_periods(dim, sum_tol=0.005)
    return fin


def row(fin, end, ptype="Q"):
    r = fin[(fin.period_end == end) & (fin.period_type == ptype)]
    assert len(r) == 1, (end, ptype, len(r))
    return r.iloc[0]


# item 4: quarters from year-to-date values ------------------------------------------------------------------------

def test_q2_q3_q4_are_year_to_date_differences_and_ytd_rows_are_reported(monkeypatch):
    fin = build(monkeypatch, company())
    for end, val, src in ((D(2018, 3, 31), 10, "reported"), (D(2018, 6, 30), 15, "ytd_difference"),
                          (D(2018, 9, 30), 15, "ytd_difference"), (D(2018, 12, 31), 20, "ytd_difference")):
        r = row(fin, end)
        assert (r.capex_first_reported, r.capex_source, r.capex_status, r.capex_reason) == (val, src, "resolved", None), end
    assert row(fin, D(2018, 6, 30), "H1_YTD").capex_first_reported == 25
    assert row(fin, D(2018, 12, 31), "FY").capex_first_reported == 60
    q2 = row(fin, D(2018, 6, 30))
    assert (q2.capex_first_accn, q2.capex_first_filed_date, q2.known_date_capex) == (accn(2018, "q2"), D(2018, 8, 1), D(2018, 8, 1))
    q4 = row(fin, D(2018, 12, 31))
    assert (q4.capex_first_accn, q4.known_date_capex) == (accn(2018, "k"), D(2019, 2, 15))


def test_a_reported_single_quarter_wins_over_the_difference_for_q2_and_q3(monkeypatch):
    fin = build(monkeypatch, company(single_quarters=True))
    assert (row(fin, D(2018, 6, 30)).capex_first_reported, row(fin, D(2018, 6, 30)).capex_source) == (16, "reported")
    assert row(fin, D(2018, 9, 30)).capex_first_reported == 16
    assert row(fin, D(2018, 12, 31)).capex_source == "ytd_difference"   # Q4 is always FY - 9M when both exist


def test_a_twelve_month_column_in_a_10q_is_not_an_fy(monkeypatch):
    # no FY capex in the 2018 10-K, but a trailing-twelve-month column ending on the fiscal year end in a 10-Q
    ttm = f("2018-01-01", "2018-12-31", 999, "ttm", "2019-01-20", "10-Q")
    fin = build(monkeypatch, company(capex_by_year={2018: (PPE, [10, 25, 40, None])}, extra={PPE: [ttm]}))
    fy = row(fin, D(2018, 12, 31), "FY")
    assert pd.isna(fy.capex_first_reported) and fy.capex_reason == "no_capex_concept"
    assert row(fin, D(2018, 12, 31)).capex_reason == "no_capex_concept"


# item 1: concept priority per accession -----------------------------------------------------------------------------

def test_priority_concept_is_chosen_within_the_accession(monkeypatch):
    prod = [f("2018-01-01", "2018-12-31", 75, accn(2018, "k"), filed(2018, "k"), "10-K")]
    fin = build(monkeypatch, company(extra={PROD: prod}))
    fy = row(fin, D(2018, 12, 31), "FY")
    assert (fy.capex_concept, fy.capex_first_reported) == (PPE, 60)


def test_a_lower_priority_concept_is_used_when_the_first_is_absent(monkeypatch):
    fin = build(monkeypatch, company(capex_by_year={2017: (PROD, [10, 25, 40, 60]), 2018: (PROD, [10, 25, 40, 60])}))
    assert row(fin, D(2018, 12, 31), "FY").capex_concept == PROD


# item 2: suspect concept ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("alt, suspect", [(6.0, True), (5.9, False)])  # 0.10 x the FY pick of 60
def test_suspect_at_ten_percent_of_the_pick_in_the_same_accession(monkeypatch, alt, suspect):
    re_ = [f("2018-01-01", "2018-12-31", alt, accn(2018, "k"), filed(2018, "k"), "10-K")]
    fin = build(monkeypatch, company(extra={"PaymentsToAcquireRealEstate": re_}))
    fy = row(fin, D(2018, 12, 31), "FY")
    assert bool(fy.capex_concept_suspect) is suspect and fy.capex_first_reported == 60   # the value is kept, only flagged
    assert bool(row(fin, D(2018, 12, 31)).capex_concept_suspect) is suspect              # Q4 = FY - 9M inherits it


def test_a_suspect_concept_in_another_accession_does_not_flag(monkeypatch):
    re_ = [f("2018-01-01", "2018-12-31", 500, "later", "2019-06-01", "10-K/A")]
    fin = build(monkeypatch, company(extra={"PaymentsToAcquireRealEstate": re_}))
    assert not row(fin, D(2018, 12, 31), "FY").capex_concept_suspect


# item 6: reasons -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ytd, end, ptype, reason", [
    ([10, 25, 40, -60], D(2018, 12, 31), "FY", "negative_value"),
    ([10, 25, 40, 30], D(2018, 12, 31), "Q", "negative_derived_quarter"),
    ([10, 25, None, 60], D(2018, 12, 31), "Q", "ytd_part_missing"),
    ([None, 25, 40, 60], D(2018, 6, 30), "Q", "ytd_part_missing"),
    ([None, None, None, None], D(2018, 3, 31), "Q", "no_capex_concept"),
])
def test_unresolvable_reasons_and_no_value(monkeypatch, ytd, end, ptype, reason):
    fin = build(monkeypatch, company(capex_by_year={2018: (PPE, ytd)}))
    r = row(fin, end, ptype)
    assert (r.capex_status, r.capex_reason) == ("unresolvable", reason)
    assert pd.isna(r.capex_first_reported) and pd.isna(r.capex_concept) and pd.isna(r.known_date_capex)


def test_concept_changed_within_year(monkeypatch):
    cf = company(capex_by_year={2018: (PPE, [10, 25, 40, None])},
                 extra={PROD: [f("2018-01-01", "2018-12-31", 60, accn(2018, "k"), filed(2018, "k"), "10-K")]})
    fin = build(monkeypatch, cf)
    assert row(fin, D(2018, 12, 31)).capex_reason == "concept_changed_within_year"
    assert row(fin, D(2018, 12, 31), "FY").capex_status == "resolved"  # the FY row itself is a reported value


def test_capex_status_is_null_when_the_period_is_not_ok(monkeypatch):
    fin = build(monkeypatch, company())
    fin2 = capex.finalize(fin.assign(period_status="ambiguous"))
    assert fin2.capex_status.isna().all() and fin2.capex_reason.isna().all()


# item 5: capex_yoy ----------------------------------------------------------------------------------------------------

def test_yoy_on_the_same_concept_only(monkeypatch):
    fin = build(monkeypatch, company(capex_by_year={2017: (PPE, [8, 20, 32, 48])}))
    fy = row(fin, D(2018, 12, 31), "FY")
    assert fy.capex_yoy == pytest.approx(60 / 48 - 1) and fy.known_date_capex_yoy == D(2019, 2, 15)
    fin = build(monkeypatch, company(capex_by_year={2017: (PROD, [8, 20, 32, 48])}))
    assert pd.isna(row(fin, D(2018, 12, 31), "FY").capex_yoy)


# gate G3: the columns that existed before are unchanged -------------------------------------------------------------

def test_existing_columns_are_unchanged_by_the_capex_step(monkeypatch):
    re_ = [f("2018-01-01", "2018-12-31", 30, accn(2018, "k"), filed(2018, "k"), "10-K")]
    cf = company(capex_by_year={2018: (PPE, [10, 25, 40, -1])}, extra={"PaymentsToAcquireRealEstate": re_})
    with_capex = build(monkeypatch, cf)
    monkeypatch.setattr(capex, "attach", lambda fp, cf: fp)
    monkeypatch.setattr(capex, "finalize", lambda fp: fp)
    monkeypatch.setattr(capex, "CAPEX_COLS", [])
    without = build(monkeypatch, cf)
    assert list(without.columns) == stage_xbrl.FIN_COLS
    pd.testing.assert_frame_equal(with_capex[stage_xbrl.FIN_COLS], without, check_exact=True)  # G3 means identical


# as_of: point in time, suspect blanking, runs without capex -----------------------------------------------------------

def test_as_of_returns_capex_only_once_public_and_blanks_suspect(monkeypatch):
    late_fy = [f("2018-01-01", "2018-12-31", 60, "amend", "2019-03-30", "10-K/A")]
    fin = build(monkeypatch, company(capex_by_year={2018: (PPE, [10, 25, 40, None])}, extra={PPE: late_fy}))
    fy_types = ("FY",)
    before = xbrl.as_of(fin, CIK, D(2019, 3, 1), fy_types)
    r = before[before.period_end == D(2018, 12, 31)].iloc[0]
    assert pd.isna(r.capex_first_reported) and r.revenue_first_reported == sum(REV)  # the row is public, its capex is not yet
    after = xbrl.as_of(fin, CIK, D(2019, 4, 1), fy_types)
    assert after[after.period_end == D(2018, 12, 31)].iloc[0].capex_first_reported == 60

    re_ = [f("2018-01-01", "2018-12-31", 30, accn(2018, "k"), filed(2018, "k"), "10-K")]
    fin = build(monkeypatch, company(extra={"PaymentsToAcquireRealEstate": re_}))
    g = xbrl.as_of(fin, CIK, D(2020, 1, 1), fy_types)
    r = g[g.period_end == D(2018, 12, 31)].iloc[0]
    assert pd.isna(r.capex_first_reported) and pd.isna(r.capex_concept) and r.revenue_first_reported == sum(REV)
    assert g[g.period_end == D(2017, 12, 31)].iloc[0].capex_first_reported == 60


def test_as_of_on_a_run_without_capex_columns(monkeypatch):
    fin = build(monkeypatch, company())
    old = fin.drop(columns=capex.CAPEX_COLS)
    a = xbrl.as_of(old, CIK, D(2020, 1, 1))
    b = xbrl.as_of(fin, CIK, D(2020, 1, 1))
    pd.testing.assert_frame_equal(a, b.drop(columns=[c for c in capex.CAPEX_COLS if c in b.columns]))


# gates G1 and G2 (qc stage) ------------------------------------------------------------------------------------------

class _Run:
    def __init__(self, qc):
        self.qc = qc


def _two_companies(monkeypatch, second_cf):
    a = build(monkeypatch, company(years=(2017, 2018, 2019)))
    b = build(monkeypatch, second_cf).assign(cik="0000000002")
    dim = pd.DataFrame([{"cik": CIK, "ticker_2015": "AAA"}, {"cik": "0000000002", "ticker_2015": "BBB"}])
    return pd.concat([a, b], ignore_index=True), dim


def test_g1_fails_below_the_coverage_share_and_writes_its_evidence(monkeypatch, tmp_path):
    from src.process import qc_checks
    from src.process.gates import Gates
    no_capex = {y: (PPE, [None, None, None, None]) for y in (2017, 2018)}
    fin, dim = _two_companies(monkeypatch, company(capex_by_year=no_capex))
    g = Gates()
    s = qc_checks.capex_gates(_Run(tmp_path), g, dim, fin)
    assert (s["g1_numerator"], s["g1_denominator"], s["g1_share"]) == (1, 2, 0.5)
    assert [i["gate"] for i in g.failed()] == ["CAPEX.G1_fy_coverage_share"]   # uncontained: the run stops
    ev = json.loads((tmp_path / "capex_g1_coverage.json").read_text())
    assert ev["companies_without"] == ["BBB"] and "331 of 350" in ev["survey_reference"]


def test_g2_counts_three_reasons_not_ytd_part_missing(monkeypatch, tmp_path):
    from src.process import qc_checks
    from src.process.gates import Gates
    # second company: 2018 has a negative derived Q4 (counted) and 2017 lacks its 9M (ytd_part_missing, not counted)
    cf = company(capex_by_year={2017: (PPE, [10, 25, None, 60]), 2018: (PPE, [10, 25, 40, 30])})
    fin, dim = _two_companies(monkeypatch, cf)
    g = Gates()
    s = qc_checks.capex_gates(_Run(tmp_path), g, dim, fin)
    assert s["g2_counted"] == 1 and s["ytd_part_missing"] == 1
    assert s["g2_share"] == pytest.approx(1 / s["g2_denominator"], abs=1e-4)
    assert s["g2_share"] > capex.G2_MAX_UNRESOLVABLE_SHARE                       # 1 of a few dozen periods: the gate fails
    assert "CAPEX.G2_unresolvable_share" in [i["gate"] for i in g.failed()]
    rows = (tmp_path / "capex_unresolvable_periods.csv").read_text()
    assert "negative_derived_quarter" in rows and "ytd_part_missing" in rows


def test_gates_pass_on_clean_companies(monkeypatch, tmp_path):
    from src.process import qc_checks
    from src.process.gates import Gates
    fin, dim = _two_companies(monkeypatch, company())
    g = Gates()
    s = qc_checks.capex_gates(_Run(tmp_path), g, dim, fin)
    assert g.failed() == [] and s["g1_share"] == 1.0 and s["g2_counted"] == 0
