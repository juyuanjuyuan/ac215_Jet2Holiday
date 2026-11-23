"""Stage C on a synthetic company: concept resolution by accession, period construction from dates, Q4 = FY - 9M,
first-reported vs latest, gross-margin reason codes, and the point-in-time guarantee of as_of()."""
import datetime as dt

import pandas as pd
import pytest

from src.process import revenue_rules, xbrl

D = dt.date


def fact(concept, start, end, val, accn, filed, form="10-Q"):
    return concept, {"start": start, "end": end, "val": val, "accn": accn, "fy": 2099, "fp": "Q9", "form": form, "filed": filed}


def companyfacts(items):
    facts = {}
    for concept, f in items:
        facts.setdefault(concept, {"units": {"USD": []}})["units"]["USD"].append(f)
    return {"cik": 1, "entityName": "SYNTH", "facts": {"us-gaap": facts}}


REV16 = [100, 110, 120, 130]
REV17 = [110, 121, 132, 143]
FILINGS = {  # accession -> (filed, form)
    "a16q1": ("2016-04-27", "10-Q"), "a16q2": ("2016-07-27", "10-Q"), "a16q3": ("2016-10-26", "10-Q"), "a16k": ("2017-02-15", "10-K"),
    "a17q1": ("2017-04-27", "10-Q"), "a17q2": ("2017-07-27", "10-Q"), "a17q3": ("2017-10-26", "10-Q"), "a17k": ("2018-02-15", "10-K"),
    "a18q1": ("2018-04-26", "10-Q"),
}


def build_items(gp_until=None, cost_concept=None, add_direct_q4=False, suspect=False):
    it = []

    def add(concept, start, end, val, accn):
        filed, form = FILINGS[accn]
        it.append(fact(concept, start, end, val, accn, filed, form))

    qs = [("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30")]
    for yr, rev, tag in ((2016, REV16, "a16"), (2017, REV17, "a17")):
        for i, (s, e) in enumerate(qs):
            acc = f"{tag}q{i+1}"
            add("SalesRevenueNet", f"{yr}-{s}", f"{yr}-{e}", rev[i], acc)
            if i >= 1:  # YTD facts appear in the Q2 / Q3 10-Q
                add("SalesRevenueNet", f"{yr}-01-01", f"{yr}-{e}", sum(rev[:i + 1]), acc)
            if gp_until is None or yr <= gp_until:
                add("GrossProfit", f"{yr}-{s}", f"{yr}-{e}", rev[i] * 0.4, acc)
                if i >= 1:
                    add("GrossProfit", f"{yr}-01-01", f"{yr}-{e}", sum(rev[:i + 1]) * 0.4, acc)
            if cost_concept:
                add(cost_concept, f"{yr}-{s}", f"{yr}-{e}", rev[i] * 0.6, acc)
                if i >= 1:
                    add(cost_concept, f"{yr}-01-01", f"{yr}-{e}", sum(rev[:i + 1]) * 0.6, acc)
        kacc = f"{tag}k"
        add("SalesRevenueNet", f"{yr}-01-01", f"{yr}-12-31", sum(rev), kacc)
        if gp_until is None or yr <= gp_until:
            add("GrossProfit", f"{yr}-01-01", f"{yr}-12-31", sum(rev) * 0.4, kacc)
        if cost_concept:
            add(cost_concept, f"{yr}-01-01", f"{yr}-12-31", sum(rev) * 0.6, kacc)
        if add_direct_q4:
            add("SalesRevenueNet", f"{yr}-10-01", f"{yr}-12-31", rev[3], kacc)
    # prior-year comparatives reported in the 2017 filings
    add("SalesRevenueNet", "2016-01-01", "2016-03-31", REV16[0], "a17q1")
    # 2018 Q1: new revenue concept, and the Q1 2017 comparative is restated upwards by 2 %
    add("RevenueFromContractWithCustomerExcludingAssessedTax", "2018-01-01", "2018-03-31", 120, "a18q1")
    add("RevenueFromContractWithCustomerExcludingAssessedTax", "2017-01-01", "2017-03-31", REV17[0] * 1.02, "a18q1")
    if suspect:  # a much larger total sits under a lower-priority concept in the same accession
        add("Revenues", "2018-01-01", "2018-03-31", 120 * 60, "a18q1")
    return it


@pytest.fixture
def build(monkeypatch):
    def _build(revenue_rule=None, **kw):
        cf = companyfacts(build_items(**kw))
        monkeypatch.setattr(xbrl, "load_companyfacts", lambda cik: cf)
        fp, diag = xbrl.build_company("0000000001", 12, revenue_rule=revenue_rule)
        fp = xbrl.add_derived_measures(fp)
        fp = xbrl.classify_gm(fp, diag)
        return fp, diag

    return _build


def row(fp, end, ptype="Q"):
    r = fp[(fp.period_end == end) & (fp.period_type == ptype)]
    assert len(r) == 1, (end, ptype, len(r))
    return r.iloc[0]


def test_periods_come_from_dates_not_from_fy_fp(build):
    fp, _ = build()
    assert (fp.fiscal_year != 2099).all()
    r = row(fp, D(2017, 6, 30))
    assert (r.fiscal_year, r.fiscal_quarter, r.days) == (2017, 2, 91)
    assert row(fp, D(2017, 6, 30), "H1_YTD").fiscal_quarter == 2 and row(fp, D(2017, 9, 30), "M9_YTD").fiscal_quarter == 3
    assert row(fp, D(2017, 12, 31), "FY").revenue_first_reported == sum(REV17)


def test_q4_is_fy_minus_9m_and_known_only_when_the_10k_is_filed(build):
    fp, _ = build()
    q4 = row(fp, D(2017, 12, 31))
    assert q4.derived and q4.revenue_first_reported == pytest.approx(REV17[3])
    assert q4.revenue_first_filed_date == D(2018, 2, 15) and q4.revenue_first_accn == "a17k"
    assert not row(fp, D(2017, 9, 30)).derived


def test_a_directly_reported_q4_does_not_create_a_second_row(build):
    fp, _ = build(add_direct_q4=True)
    assert len(fp[(fp.period_end == D(2017, 12, 31)) & (fp.period_type == "Q")]) == 1
    assert row(fp, D(2017, 12, 31)).derived


def test_first_reported_vs_latest_and_restatement_flag(build):
    fp, _ = build()
    q1 = row(fp, D(2017, 3, 31))
    assert q1.revenue_first_reported == REV17[0] and q1.revenue_first_filed_date == D(2017, 4, 27)
    assert q1.revenue_latest == pytest.approx(REV17[0] * 1.02) and q1.restated_flag  # 2 % > 0.5 %
    assert not row(fp, D(2017, 6, 30)).restated_flag


def test_revenue_concept_is_resolved_per_accession(build):
    fp, diag = build()
    assert row(fp, D(2017, 3, 31)).revenue_concept == "SalesRevenueNet"
    assert row(fp, D(2018, 3, 31)).revenue_concept == "RevenueFromContractWithCustomerExcludingAssessedTax"
    assert diag["rev_concept_by_accn"]["a18q1"] == "RevenueFromContractWithCustomerExcludingAssessedTax"


def test_yoy_and_qoq_use_first_reported_values(build):
    fp, _ = build()
    r = row(fp, D(2017, 6, 30))
    assert r.revenue_yoy == pytest.approx(REV17[1] / REV16[1] - 1)
    assert r.revenue_qoq == pytest.approx(REV17[1] / REV17[0] - 1)
    q1_18 = row(fp, D(2018, 3, 31))
    assert q1_18.revenue_yoy == pytest.approx(120 / REV17[0] - 1)   # vs the ORIGINAL 110, not the restated 112.2
    assert q1_18.revenue_yoy_as_presented == pytest.approx(120 / (REV17[0] * 1.02) - 1)  # management's comparison at the time
    assert row(fp, D(2017, 12, 31)).revenue_qoq == pytest.approx(REV17[3] / REV17[2] - 1)


def test_gross_margin_routes_and_reason_codes(build):
    fp, _ = build()
    r = row(fp, D(2017, 6, 30))
    assert r.gm_source == "GrossProfit" and r.gross_margin == pytest.approx(0.4) and r.gm_status == "resolved"
    fp2, _ = build(gp_until=2016, cost_concept="CostOfRevenue")
    r2 = row(fp2, D(2017, 6, 30))
    assert r2.gm_source == "Revenue-Cost" and r2.gross_margin == pytest.approx(0.4)
    fp3, _ = build(gp_until=2015)
    assert set(fp3[fp3.period_status == "ok"].gm_reason.dropna()) == {"no_cost_concept"}
    fp4, _ = build(gp_until=2015, cost_concept="CostOfGoodsSold")   # product-only cost concept is not a total cost
    assert set(fp4[fp4.period_status == "ok"].gm_reason.dropna()) == {"partial_cost_only"}
    fp5, _ = build(gp_until=2016)
    assert row(fp5, D(2016, 9, 30)).gm_status == "resolved"
    assert row(fp5, D(2017, 9, 30)).gm_reason == "concept_discontinued_after_2017"  # last resolvable FIRST filing is the 2016 10-K (filed 2017-02)


def test_non_calendar_period_lengths_are_classified():
    assert xbrl.classify_duration(D(2018, 1, 1), D(2018, 3, 31)) == "Q"
    assert xbrl.classify_duration(D(2018, 1, 1), D(2018, 4, 7)) == "Q"       # 14-week quarter
    assert xbrl.classify_duration(D(2017, 12, 31), D(2018, 12, 29)) == "FY"  # 52 weeks
    assert xbrl.classify_duration(D(2018, 1, 1), D(2019, 2, 20)) is None     # stub / odd


def test_as_of_never_returns_a_number_that_was_not_public(build):
    fp, _ = build()
    fp["cik"] = "0000000001"
    for offset in range(0, 1100, 7):
        t0 = D(2016, 1, 1) + dt.timedelta(days=offset)
        g = xbrl.as_of(fp, "0000000001", t0)
        assert "revenue_latest" not in g.columns and "restated_flag" not in g.columns
        for kd, cols in xbrl.FIELD_GROUPS.items():
            if kd not in g.columns:  # capex groups (ADR-0044) on a frame built without capex.attach
                continue
            for i, r in g.iterrows():
                known = r[kd]
                for c in cols:
                    if c in g.columns and not pd.isna(r[c]):
                        assert known is not None and not pd.isna(known) and known <= t0, (t0, c, r[c], known)
        assert all(d <= t0 for d in g.known_date_revenue)
    # specific expectations
    assert D(2017, 12, 31) not in set(xbrl.as_of(fp, "0000000001", D(2018, 2, 14)).period_end)       # Q4 needs the 10-K
    assert D(2017, 12, 31) in set(xbrl.as_of(fp, "0000000001", D(2018, 2, 15)).period_end)            # same day counts (date resolution)
    q1_18 = xbrl.as_of(fp, "0000000001", D(2018, 4, 25))
    assert D(2018, 3, 31) not in set(q1_18.period_end)
    after = xbrl.as_of(fp, "0000000001", D(2018, 4, 27))
    assert after[after.period_end == D(2017, 3, 31)].revenue_first_reported.iloc[0] == REV17[0]       # the restated value is never shown
    assert xbrl.as_of(fp, "0000000002", D(2018, 4, 27)).empty


def test_suspect_revenue_concept_is_flagged_and_kept_out_of_features(build):
    # the safety net under the baseline rule (it stays for any rule: a partial concept the guard cannot replace is still flagged)
    fp, _ = build(suspect=True, revenue_rule=revenue_rules.BASELINE)
    fp["cik"] = "0000000001"
    r = row(fp, D(2018, 3, 31))
    assert r.revenue_concept_suspect and r.revenue_alt_ratio == pytest.approx(60.0)
    assert D(2018, 3, 31) not in set(xbrl.as_of(fp, "0000000001", D(2018, 6, 1)).period_end)
    assert r.revenue_first_reported == 120  # the value itself still follows the priority rule


def test_production_guard_replaces_a_partial_concept_with_the_larger_priority_concept(build):
    # D7 (ADR-0030): with the production rule the same accession and period take the larger `Revenues` value and are not suspect
    fp, _ = build(suspect=True)
    fp["cik"] = "0000000001"
    r = row(fp, D(2018, 3, 31))
    assert r.revenue_first_reported == 120 * 60 and not r.revenue_concept_suspect
    assert D(2018, 3, 31) in set(xbrl.as_of(fp, "0000000001", D(2018, 6, 1)).period_end)


def test_same_period_tagged_with_shifted_dates_is_one_period_with_a_restatement(monkeypatch):
    """MSFT-style: the 2016 Q3 period is 07-01..09-30 in the original 10-Q and 07-02..09-30 in a later recast comparative."""
    items = build_items()
    items.append(fact("RevenueFromContractWithCustomerExcludingAssessedTax", "2017-07-02", "2017-09-30", REV17[2] * 1.07, "a18q1", "2018-04-26"))
    cf = companyfacts(items)
    monkeypatch.setattr(xbrl, "load_companyfacts", lambda cik: cf)
    fp, diag = xbrl.build_company("0000000001", 12)
    q3 = fp[(fp.period_end == D(2017, 9, 30)) & (fp.period_type == "Q")]
    assert len(q3) == 1 and q3.iloc[0].period_status == "ok"
    r = q3.iloc[0]
    assert r.period_start == D(2017, 7, 1)                      # the earliest-filed fact defines the period
    assert r.revenue_first_reported == REV17[2] and r.revenue_latest == pytest.approx(REV17[2] * 1.07) and r.restated_flag
    assert (fp.period_status == "ok").all()


def test_adjacent_quarters_are_never_merged():
    df = pd.DataFrame({"concept": ["SalesRevenueNet"] * 2, "start": [D(2017, 1, 1), D(2017, 4, 1)], "end": [D(2017, 3, 31), D(2017, 6, 30)],
                       "val": [1, 2], "accn": ["a", "b"], "filed": [D(2017, 4, 1), D(2017, 7, 1)], "form": ["10-Q"] * 2, "ptype": ["Q", "Q"]})
    out = xbrl.merge_equivalent_periods(df)
    assert sorted(out.end) == [D(2017, 3, 31), D(2017, 6, 30)]
