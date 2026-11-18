"""The point-in-time feature builders of src/predict/features.py (claim, wording, company, vintage_available, macro) and the run summary
helpers of src/predict/variants.py (M4-07.9: modules of the gated set under 50% line coverage). Offline: tiny inline parquet in a temp dir;
the macro workbooks are replaced by in-memory frames, so no xlsx file and no gitignored input is read."""
import datetime as dt
import math

import numpy as np
import pandas as pd
import pytest

from src.predict import dataset, features, models, variants

D = dt.date
T = pd.Timestamp


def _claims(**cols) -> pd.DataFrame:
    return pd.DataFrame(cols, index=pd.RangeIndex(len(next(iter(cols.values())))) + 10)  # a non-default index: outputs must align to it


# ---- claim --------------------------------------------------------------------------------------------------------------------------

def test_claim_width_horizon_and_fy_flag():
    c = _claims(cik=["c1", "c1", "c2"], quantity=["level", "yoy_pct", "level"], op_effective=["between", "between", ">="],
                doc_type=["8-K", "10-Q", "8-K"], target_label=["FY2020", "FY2020Q2", "FY2020"],
                guided_low=[100.0, 3.0, 50.0], guided_high=[110.0, 5.0, 50.0], midpoint=[105.0, 4.0, 50.0],
                t0_date=pd.to_datetime(["2020-02-01", "2020-02-01", "2020-02-01"]))
    dim = pd.DataFrame({"cik": ["c1", "c2"], "fye_month": [12, np.nan]})
    out = features.claim(c, dim)
    assert out.index.equals(c.index)
    assert out.range_width.tolist() == pytest.approx([100 * 10 / 105, 2.0, 0.0])   # level: % of the midpoint; yoy: points
    assert out.target_is_fy.tolist() == [True, False, True]
    assert out.op.tolist() == ["between", "between", ">="] and out.doc_type.tolist() == ["8-K", "10-Q", "8-K"]
    # December year end, t0 2020-02-01: the last quarter that ended is FY2019 Q4; FY2020 means its Q4 (4 quarters on), FY2020Q2 is 2 on
    assert out.horizon_q.iloc[:2].tolist() == [4.0, 2.0]
    assert out.horizon_q.iloc[0] == dataset.fiscal_horizon(D(2020, 2, 1), "FY2020", 12)
    assert math.isnan(out.horizon_q.iloc[2])                                       # fiscal year end unknown -> no horizon


# ---- wording ------------------------------------------------------------------------------------------------------------------------

def test_wording_joins_the_sentence_cues_and_its_known_date(tmp_path):
    sent = pd.DataFrame({"sent_id": ["s1", "s1", "s2", "s9"], "t0_date": [D(2020, 1, 5)] * 2 + [D(2020, 3, 1), D(2021, 1, 1)],
                         "n_hedge_hits": [2, 2, 0, 7], "hedge_proxy": [0.5, 0.5, 0.0, 0.9],
                         "is_conditional_heuristic": [True, True, False, True]})
    path = tmp_path / "sentences.parquet"
    sent.to_parquet(path)
    recs = {"p1": {"source": {"sent_id": "s1"}, "conditionality": "conditional"},
            "p2": {"source": {"sent_id": "s2"}},                                           # no conditionality in the record
            "p3": {"source": {"sent_id": "missing"}, "conditionality": "unconditional"}}   # sentence not in processed
    out = features.wording(_claims(proposition_id=["p1", "p2", "p3"]), recs, str(path))
    assert out.conditionality.iloc[[0, 2]].tolist() == ["conditional", "unconditional"] and pd.isna(out.conditionality.iloc[1])
    assert out.n_hedge_hits.iloc[:2].tolist() == [2, 0] and math.isnan(out.n_hedge_hits.iloc[2])
    assert out.is_conditional_heuristic.iloc[:2].tolist() == [1.0, 0.0] and out.is_conditional_heuristic.dtype == float
    assert out.known_sentence.iloc[0] == T("2020-01-05") and out.known_sentence.iloc[1] == T("2020-03-01")
    assert pd.isna(out.known_sentence.iloc[2])


# ---- company ------------------------------------------------------------------------------------------------------------------------

def _fin_row(cik, end, known, revenue, suspect=False, status="ok", ptype="Q"):
    r = {"cik": cik, "period_type": ptype, "period_status": status, "period_end": end, "revenue_concept_suspect": suspect,
         "revenue_first_reported": revenue, "known_date_revenue": known}
    for kd in features_kd():
        r.setdefault(kd, None)
    return r


def features_kd():
    from src.process import xbrl
    return list(xbrl.FIELD_GROUPS)


def test_company_uses_only_quarters_public_at_t0(tmp_path):
    ctx_cols = ["last_rev_yoy", "rev_yoy_mean_last4", "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8",
                "n_quarters_history"]
    ctx = pd.DataFrame({"accession": ["a1"], **{c: [float(i + 1)] for i, c in enumerate(ctx_cols)},
                        "asof_max_known_date": [D(2020, 1, 20)]})
    ctx.to_parquet(tmp_path / "filing_context.parquet")
    fin = pd.DataFrame([
        _fin_row("c1", D(2019, 12, 31), D(2020, 1, 20), 100.0),
        _fin_row("c1", D(2020, 3, 31), D(2020, 4, 20), 200.0),                   # public only after the first claim's t0
        _fin_row("c1", D(2019, 9, 30), D(2019, 10, 20), 999.0, suspect=True),    # suspect concept: never used
        _fin_row("c2", D(2019, 12, 31), D(2020, 1, 25), 0.0),                    # no positive revenue -> no size
    ])
    fin.to_parquet(tmp_path / "fin_periods.parquet")
    dim = pd.DataFrame({"cik": ["c1", "c2"], "sic2": ["35", "73"]})
    c = _claims(cik=["c1", "c1", "c2", "c3"], accession=["a1", "a2", "a3", "a4"],
                t0_date=pd.to_datetime(["2020-03-01", "2020-05-01", "2020-03-01", "2020-03-01"]),
                company_group=["original_50", "original_50", "d25_added", "d25_added"], inclusion_prob=[1.0, 1.0, 0.25, 0.25])
    out = features.company(c, str(tmp_path / "filing_context.parquet"), str(tmp_path / "fin_periods.parquet"), dim)
    assert out.index.equals(c.index)
    assert out.last_rev_yoy.iloc[0] == 1.0 and out.n_quarters_history.iloc[0] == 7.0 and math.isnan(out.last_rev_yoy.iloc[1])
    assert out.known_context.iloc[0] == D(2020, 1, 20) and out.known_context.iloc[1] is None
    assert out.log_revenue_q.iloc[0] == pytest.approx(math.log(100.0))       # the Q4 2019 value, not the later Q1 2020 one
    assert out.log_revenue_q.iloc[1] == pytest.approx(math.log(200.0))       # by May the Q1 2020 value is public
    assert out.known_size.iloc[0] == D(2020, 1, 20) and out.known_size.iloc[1] == D(2020, 4, 20)
    assert math.isnan(out.log_revenue_q.iloc[2]) and out.known_size.iloc[2] is None   # only a zero revenue
    assert math.isnan(out.log_revenue_q.iloc[3]) and out.known_size.iloc[3] is None   # no XBRL periods at all
    assert out.sic2.tolist()[:3] == ["35", "35", "73"] and pd.isna(out.sic2.iloc[3])
    assert out.universe_source.tolist() == ["original_50", "original_50", "d25_added", "d25_added"]
    assert out.inclusion_prob.tolist() == [1.0, 1.0, 0.25, 0.25]


# ---- macro --------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("col, avail", [
    ("ROUTPUT26M11", "2026-12-01"),   # monthly vintage: from the first day of the next month
    ("RUC26Q3", "2026-10-01"),        # quarterly vintage: from the first day of the next quarter
    ("PCPI99M12", "2000-01-01"),      # two-digit years from 60 are 19xx
    ("RUC19Q4", "2020-01-01"),
])
def test_vintage_available(col, avail):
    assert features.vintage_available(col) == T(avail)


def _workbook(stem: str) -> pd.DataFrame:
    """24 monthly observations (2018:01 .. 2019:12) in two vintages: the Nov 2019 one (public from 2019-12-01) has 23 values and a level
    of 110 a year after 100; the Jan 2020 one (public from 2020-02-01) has all 24 and ends at 121."""
    obs = [f"{y}:{m:02d}" for y in (2018, 2019) for m in range(1, 13)]
    nov = [100.0] * 12 + [110.0] * 11 + [None]
    jan = [100.0] * 12 + [121.0] * 12
    return pd.DataFrame({"DATE": obs, f"{stem.upper()[:4]}19M11": nov, f"{stem.upper()[:4]}20M1": jan})


def test_macro_takes_the_latest_vintage_public_at_t0(monkeypatch):
    monkeypatch.setattr(features.pd, "read_excel", lambda path, engine=None: _workbook(path.stem))
    c = _claims(t0_date=pd.to_datetime(["2019-11-15", "2020-01-10", "2020-03-01"]))
    out = features.macro(c, "unused_dir")
    assert out.index.equals(c.index)
    assert set(features.MACRO_NUMS) <= set(out.columns)
    gdp, unrate = out.rt_gdp_yoy.tolist(), out.rt_unrate.tolist()               # a yoy feature and the one level feature
    assert math.isnan(gdp[0]) and math.isnan(unrate[0])                          # no vintage public yet
    assert gdp[1:] == pytest.approx([10.0, 21.0])                                # Nov 2019 vintage, then Jan 2020 vintage
    assert unrate[1:] == pytest.approx([110.0, 121.0])
    assert pd.isna(out.known_macro.iloc[0])
    assert out.known_macro.iloc[1] == T("2019-12-01") and out.known_macro.iloc[2] == T("2020-02-01")
    assert (out.known_macro.dropna() <= c.t0_date[out.known_macro.notna()]).all()  # never after t0


def test_macro_needs_a_year_of_history_for_a_yoy_value(monkeypatch):
    short = pd.DataFrame({"DATE": ["2019:01", "2019:02"], "X19M3": [1.0, 2.0]})
    monkeypatch.setattr(features.pd, "read_excel", lambda path, engine=None: short)
    out = features.macro(_claims(t0_date=pd.to_datetime(["2019-06-01"])), "unused_dir")
    assert math.isnan(out.rt_gdp_yoy.iloc[0]) and out.rt_unrate.iloc[0] == 2.0


# ---- variants: summary helpers -------------------------------------------------------------------------------------------------------

def test_level_summary_averages_the_effective_levels_by_test_year():
    P = pd.DataFrame({"fold": [2019, 2019, 2020]})
    used = np.tile(np.array(models.QUANTILES), (3, 1))
    used[0, models.I10], used[1, models.I10], used[2, models.I90] = 0.08, 0.12, 0.95
    assert variants.level_summary(P, used) == {2019: {"q0.10": 0.1, "q0.90": 0.9}, 2020: {"q0.10": 0.1, "q0.90": 0.95}}


def test_summary_keeps_the_pooled_keys_and_per_year_coverage_and_width():
    pooled = {k: i for i, k in enumerate(variants.SUMMARY_KEYS)}
    M = {"pooled": {**pooled, "extra": "dropped"}, "insufficient_support": 3,
         "by_year": {"2019": {"cov": 0.8, "width": 4.0, "n": 9}, "2020": {"cov": 0.7, "width": 5.0, "n": 4}}}
    s = variants.summary(M)
    assert {k: s[k] for k in variants.SUMMARY_KEYS} == pooled and "extra" not in s
    assert s["insufficient_support"] == 3
    assert s["cov_by_year"] == {"2019": 0.8, "2020": 0.7} and s["width_by_year"] == {"2019": 4.0, "2020": 5.0}
