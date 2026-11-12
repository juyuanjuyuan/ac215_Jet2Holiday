"""Revenue-concept selection rules (src/process/revenue_rules.py) and the adjudicated regression fixture.

Unit tests use tiny inline facts and run offline. The data-level tests read companyfacts from the gitignored local raw cache and skip, with a
reason, when it is absent: a skip is not a pass (see skills/5-verify.md). The fixture tests/process/fixtures/revenue_adjudicated.csv holds the
high-confidence judgments of the revenue-concept audit (docs/worklog/juyuan/1008.md#audit-revenue-concept-selection-in-proc_20261002_r2): the total revenue read from the
filing text for 151 (accession, period) pairs.
"""
import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from src.process import revenue_rules as rr
from src.process import xbrl
from src.process.common import CACHE, REPO

D = dt.date
FIXTURE = REPO / "tests" / "process" / "fixtures" / "revenue_adjudicated.csv"
YAML_DRAFT = REPO / "src" / "process" / "config" / "revenue_concept_overrides.yaml"
TOL = 0.005  # relative difference allowed between the selected value and the total read from the text
PRIO = tuple(xbrl.REVENUE_CONCEPTS)
INCL, EXCL, REV, SRN = ("RevenueFromContractWithCustomerIncludingAssessedTax", "RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet")


def frame(rows):
    """rows: (concept, accn, val[, start, end]) -> fact frame as prepared by xbrl.prepare_facts (one FY period by default)."""
    out = []
    for r in rows:
        concept, accn, val = r[:3]
        s, e = (r[3], r[4]) if len(r) > 3 else (D(2022, 1, 1), D(2022, 12, 31))
        out.append({"concept": concept, "start": s, "end": e, "val": float(val), "accn": accn, "filed": D(2023, 2, 1), "form": "10-K", "ptype": "FY"})
    return pd.DataFrame(out)


def chosen(df, rule, cik="0000000001"):
    rev, _ = rr.select_revenue(df, rule, cik, xbrl.REVENUE_CONCEPTS)
    return sorted((r.accn, r.concept, r.val) for r in rev.itertuples())


# ----------------------------------------------------------------------------------------------- rules (offline)

def test_baseline_picks_first_priority_concept_of_the_accession_even_when_it_is_a_subtotal():
    """Documents today's behaviour: the CHTR failure mode (a 1B subtotal under an earlier-priority concept beats the 54B total)."""
    df = frame([(INCL, "a1", 1.0e9), (REV, "a1", 54.0e9), (REV, "a2", 50.0e9)])
    assert chosen(df, rr.BASELINE) == [("a1", INCL, 1.0e9), ("a2", REV, 50.0e9)]


def test_baseline_is_per_accession_and_drops_periods_the_chosen_concept_lacks():
    q = (D(2022, 1, 1), D(2022, 3, 31))
    df = frame([(EXCL, "a1", 10.0, *q), (REV, "a1", 99.0, D(2022, 4, 1), D(2022, 6, 30))])  # the accession's concept is EXCL: the REV-only period is dropped
    assert chosen(df, rr.BASELINE) == [("a1", EXCL, 10.0)]


def test_company_without_any_revenue_concept_gives_no_rows_not_a_frame_without_columns():
    """CFNB, IRC, ORC (D25) report interest income or real-estate revenue only: `proc_20261030_r2` held them on `KeyError: 'start'`."""
    df = frame([("GrossProfit", "a1", 5.0), ("CostOfRevenue", "a1", 3.0)])
    rev, concept = rr.select_revenue(df, rr.BASELINE, "0000000001", xbrl.REVENUE_CONCEPTS)
    assert rev.empty and list(rev.columns) == list(df.columns) and concept == {}


def test_build_company_without_revenue_concept_returns_an_empty_frame(monkeypatch):
    rec = {"start": "2022-01-01", "end": "2022-12-31", "val": 5.0, "accn": "a1", "fy": 2022, "fp": "FY", "form": "10-K", "filed": "2023-02-01"}
    cf = {"cik": 1, "entityName": "SYNTH", "facts": {"us-gaap": {"GrossProfit": {"units": {"USD": [rec]}}}}}
    monkeypatch.setattr(xbrl, "load_companyfacts", lambda cik: cf)
    fp, _ = xbrl.build_company("0000000001", 12)
    assert fp.empty


def test_guard_switches_to_the_largest_priority_concept_below_ratio_and_keeps_values_within_ratio():
    guard = rr.RevenueRule(name="g", guard_ratio=0.9)
    df = frame([(INCL, "a1", 1.0e9), (REV, "a1", 54.0e9),            # 1/54 < 0.9 -> switch to Revenues
                (EXCL, "a2", 3531.0), (REV, "a2", 3538.0)])          # 3531/3538 = 0.998 >= 0.9 -> keep (the CELG case is not fixed by the guard)
    assert chosen(df, guard) == [("a1", REV, 54.0e9), ("a2", EXCL, 3531.0)]


def test_guard_over_priority_concepts_ignores_non_revenue_look_alikes_but_over_all_candidates_is_misled():
    pro_forma = "BusinessAcquisitionsProFormaRevenue"
    df = frame([(REV, "a1", 6161.0), (pro_forma, "a1", 9988.0)])
    assert chosen(df, rr.RevenueRule(name="p", guard_ratio=0.9)) == [("a1", REV, 6161.0)]
    wide = rr.RevenueRule(name="w", guard_ratio=0.9, guard_concepts=PRIO + (pro_forma,))
    assert chosen(df, wide) == [("a1", pro_forma, 9988.0)]  # why the broad Revenue/Sales name set must not be used to choose values


def test_company_override_changes_only_that_cik():
    rule = rr.RevenueRule(name="c", cik_priority=(("0000000001", (REV,) + tuple(c for c in PRIO if c != REV)),))
    df = frame([(INCL, "a1", 1.0e9), (REV, "a1", 54.0e9)])
    assert chosen(df, rule, cik="0000000001") == [("a1", REV, 54.0e9)]
    assert chosen(df, rule, cik="0000000002") == [("a1", INCL, 1.0e9)]


def test_rule_from_dict_roundtrip():
    r = rr.rule_from_dict({"name": "x", "priority": [REV, EXCL], "guard": {"ratio": 0.8, "concepts": [REV]},
                           "company_overrides": {"123": {"priority": [EXCL]}}})
    assert (r.priority, r.guard_ratio, r.guard_concepts, r.cik_priority) == ((REV, EXCL), 0.8, (REV,), (("0000000123", (EXCL,)),))


def test_yaml_draft_matches_the_rules_that_were_simulated():
    from src.process import qc_revenue_audit as audit
    drafted = rr.load_candidate_rules(YAML_DRAFT, PRIO)
    simulated = audit.candidate_rules()
    for yaml_name, sim_name in (("R1_revenues_first", "R1_revenues_first"), ("R2_guard90_priority", "R2_guard90_priority"), ("R3_company_overrides", "R3_company_overrides")):
        a, b = drafted[yaml_name], simulated[sim_name]
        assert (a.priority, a.guard_ratio, a.guard_concepts, a.cik_priority) == (b.priority, b.guard_ratio, b.guard_concepts, b.cik_priority), yaml_name


def synthetic_companyfacts():
    def f(concept, val, accn):
        return concept, {"start": "2022-01-01", "end": "2022-12-31", "val": val, "accn": accn, "fy": 2022, "fp": "FY", "form": "10-K", "filed": "2023-02-01"}
    facts = {}
    for concept, val, accn in ((INCL, 1.0e9, "a1"), (REV, 54.0e9, "a1")):
        c, rec = f(concept, val, accn)
        facts.setdefault(c, {"units": {"USD": []}})["units"]["USD"].append(rec)
    return {"cik": 1, "entityName": "SYNTH", "facts": {"us-gaap": facts}}


def test_build_company_default_uses_the_production_rule_and_a_rule_can_be_passed(monkeypatch):
    monkeypatch.setattr(xbrl, "load_companyfacts", lambda cik: synthetic_companyfacts())
    default, _ = xbrl.build_company("0000000001", 12)
    explicit, _ = xbrl.build_company("0000000001", 12, revenue_rule=rr.PRODUCTION)
    pd.testing.assert_frame_equal(default, explicit)
    guarded, _ = xbrl.build_company("0000000001", 12, revenue_rule=rr.RevenueRule(name="g", guard_ratio=0.9))
    assert guarded.revenue_first_reported.iloc[0] == 54.0e9 and default.revenue_first_reported.iloc[0] == (
        54.0e9 if rr.PRODUCTION.guard_ratio else 1.0e9)


# ----------------------------------------------------------------------------------------------- fixture (offline)

def fixture():
    return pd.read_csv(FIXTURE, dtype={"cik": str}, parse_dates=["period_start", "period_end"])


def test_fixture_is_well_formed_and_only_high_confidence():
    fx = fixture()
    assert len(fx) == 151
    assert set(fx.confidence) == {"high"}
    assert not fx.duplicated(["cik", "accession", "period_type", "period_start", "period_end"]).any()
    assert (fx.text_total_revenue_usd > 0).all()
    assert set(fx.period_type) <= {"Q", "H1_YTD", "M9_YTD", "FY"}
    assert not fx.correct_concepts.isin(["cannot_determine", "none_of_candidates"]).any()
    assert fx.correct_concepts.str.len().gt(0).all()
    chtr = fx[(fx.cik == "0001091667") & (fx.period_type == "FY") & (fx.period_end >= "2022-12-31")]
    assert len(chtr) == 4 and set(chtr.correct_concepts) == {REV}  # the failure that motivated the audit


# ----------------------------------------------------------------------------------------------- data level (needs the local raw cache)

needs_cache = pytest.mark.skipif(not (CACHE / "raw" / "edgar-xbrl" / "companyfacts").exists(),
                                 reason="local raw cache (ingest_outputs/raw_cache) not present: data-level revenue selection checks did not execute")


def misses_for(rule: rr.RevenueRule) -> list[str]:
    """Fixture rows whose selected value is not within TOL of the total read from the filing text."""
    fx = fixture()
    cache: dict = {}
    out = []
    for r in fx.itertuples():
        if r.cik not in cache:
            df = xbrl.prepare_facts(r.cik)
            cache[r.cik] = rr.select_revenue(df, rule, r.cik, xbrl.REVENUE_CONCEPTS)[0]
        rev = cache[r.cik]
        k = rev[(rev.accn == r.accession) & (rev.ptype == r.period_type)
                & (rev.end.map(lambda e: abs((e - r.period_end.date()).days) <= 3)) & (rev.start.map(lambda s: abs((s - r.period_start.date()).days) <= 7))]
        if k.empty:
            out.append(f"{r.ticker} {r.accession} {r.period_type} {r.period_end.date()}: no selected value")
            continue
        v = float(k.sort_values(["filed", "val"], kind="mergesort").iloc[0].val)
        if abs(v - r.text_total_revenue_usd) / r.text_total_revenue_usd > TOL:
            out.append(f"{r.ticker} {r.accession} {r.period_type} {r.period_end.date()}: selected {v:,.0f} vs text {r.text_total_revenue_usd:,.0f}")
    return out


@needs_cache
def test_production_rule_selects_every_adjudicated_period_correctly():
    misses = misses_for(rr.PRODUCTION)
    assert not misses, "\n".join(misses)


@needs_cache
def test_baseline_misses_exactly_the_four_chtr_10k_periods():
    misses = misses_for(rr.BASELINE)
    assert len(misses) == 4 and all(m.startswith("CHTR 0001091667-") and " FY 20" in m for m in misses), misses


@needs_cache
@pytest.mark.parametrize("name", ["R1_revenues_first", "R2_guard90_priority", "R3_company_overrides"])
def test_candidate_rule_selects_every_adjudicated_period_correctly(name):
    rule = rr.load_candidate_rules(YAML_DRAFT, PRIO)[name]
    assert misses_for(rule) == []


def test_production_rule_is_the_r2_guard_of_adr_0030_and_matches_the_simulated_candidate():
    from src.process import qc_revenue_audit as audit
    sim = audit.candidate_rules()["R2_guard90_priority"]
    p = rr.PRODUCTION
    assert p.name == "R2_guard90_priority"
    assert (p.priority, p.guard_ratio, p.guard_concepts, p.cik_priority) == (sim.priority, sim.guard_ratio, sim.guard_concepts, sim.cik_priority)
    drafted = rr.load_candidate_rules(YAML_DRAFT, PRIO)
    import yaml
    with open(YAML_DRAFT) as f:
        assert yaml.safe_load(f)["selected"] == p.name
    assert drafted[p.name].guard_ratio == p.guard_ratio
