"""Rules added 2026-11-04 for companies `proc_20261030_r2` held (ADR-0017 D2): an image-only 8-K release, a 10-K without an MD&A in
its stored document, SEC acceptance after the filing date (D3), a gross loss larger than revenue (D7), and fiscal years whose quarters
disagree with their YTD (D7). Offline, synthetic inputs."""
import datetime as dt
import tempfile
from pathlib import Path

import pandas as pd
import pytest

from src.process import clean, filings, qc_checks, xbrl
from src.process.gates import Gates
from src.process.htmltext import Block, blocks_to_text
from src.process.mdna import locate_mdna

D = dt.date


# ---- image-only 8-K release (FMBI, FWRD) ------------------------------------------------------------------------------------

def _sub(ex99: bytes) -> bytes:
    return (b"<SEC-DOCUMENT>\n<SEC-HEADER>\nACCEPTANCE-DATETIME:\t20170502160500\n</SEC-HEADER>\n<DOCUMENT>\n<TYPE>8-K\n<SEQUENCE>1\n"
            b"<FILENAME>a.htm\n<TEXT>\n<html><p>Item 2.02</p></html>\n</TEXT>\n</DOCUMENT>\n<DOCUMENT>\n<TYPE>EX-99.1\n<SEQUENCE>2\n"
            b"<FILENAME>b.htm\n<TEXT>\n" + ex99 + b"\n</TEXT>\n</DOCUMENT>\n</SEC-DOCUMENT>\n")


@pytest.mark.parametrize("ex99,ok", [(b'<html><body><img src="slide1.jpg"><img src="slide2.jpg"></body></html>', True),
                                     (b"<html><body><p> </p></body></html>", False)])
def test_image_only_release_is_kept_with_empty_text_and_an_empty_one_is_still_rejected(tmp_path, monkeypatch, ex99, ok):
    name = "raw/edgar/0000000001/0000000001-17-000042/0000000001-17-000042.txt"
    (tmp_path / name).parent.mkdir(parents=True)
    (tmp_path / name).write_bytes(_sub(ex99))
    monkeypatch.setattr(clean, "CACHE", tmp_path)
    res = clean.clean_one({"object": name, "source_type": "8-K-2.02", "form": "8-K", "cik": "0000000001",
                           "accession": "0000000001-17-000042", "run_root": str(tmp_path / "run")})
    assert res["ok"] is ok
    if ok:
        assert res["n_chars"] == 0 and res["source_used"] == "ex99" and res["release_n_images"] == 2
    else:
        assert res["reason"].startswith("ValueError: empty_text")


def test_filings_with_nothing_to_extract_go_out_of_scope_and_keep_an_earlier_note():
    df = pd.DataFrame({"n_chars": [0, 900, 50_000, 50_000, 0],
                       "mdna_method": [None, "document_too_short", "incorporated_by_reference", "item_heading", None],
                       "in_scope": [True, True, True, True, False],
                       "scope_note": [None, None, None, None, "after valid_until 2017-06-16 (Altaba, not the operating company)"]})
    filings.mark_nothing_to_extract(df)
    assert df.in_scope.tolist() == [False, False, False, True, False]
    assert df.scope_note.tolist()[:3] == ["release has no text (images only)", "no MD&A in the stored document (document_too_short)",
                                          "no MD&A in the stored document (incorporated_by_reference)"]
    assert df.scope_note.iloc[4].startswith("after valid_until")


# ---- no MD&A in the stored document (PGR, VZ, SEB, ... Exhibit 13; ORC 2021: an Exhibit 21.1) ------------------------------

def _locate(blocks, form="10-K"):
    text, st, en = blocks_to_text(blocks)
    return locate_mdna(blocks, st, en, form)


FILL = Block("Revenue increased 5% compared with the prior year driven by higher volume and pricing. " * 12, "para")


def test_mdna_incorporated_by_reference_from_the_annual_report():
    blocks = [FILL] * 5 + [Block("ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS", "para"),
                           Block("Incorporated by reference from Management’s Discussion and Analysis in our Annual Report, which is "
                                 "included as Exhibit 13 to this Form 10-K.", "para"),
                           Block("ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK", "para")] + [FILL] * 5
    res = _locate(blocks)
    assert res.method == "incorporated_by_reference" and res.char_start is None and "Annual Report" in res.note


def test_a_short_stub_without_the_annual_report_stays_failed_and_a_tiny_document_is_too_short():
    blocks = [FILL] * 5 + [Block("ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS", "para"), Block("Not applicable.", "para"),
                           Block("ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK", "para")] + [FILL] * 5
    assert _locate(blocks).method == "FAILED"
    tiny = [Block("Exhibit 21.1", "para"), Block("Subsidiaries of the Registrant", "para"), Block("ORC Sub LLC | Delaware", "table")]
    res = _locate(tiny)
    assert res.method == "document_too_short" and res.char_start is None


# ---- D3: SEC acceptance after the filing date (CINF, PRFT, FFNW) -------------------------------------------------------------

def test_d3_explains_acceptance_up_to_five_days_after_the_filing_date_only():
    f = pd.DataFrame({
        "cik": ["1", "2", "3", "4", "5"], "accession": ["after_cutoff", "accepted_late", "accepted_monday", "too_late", "early_unexplained"],
        "form": ["10-Q"] * 5,
        "filing_date": [D(2020, 7, 31), D(2019, 10, 24), D(2020, 8, 7), D(2020, 8, 1), D(2020, 8, 3)],
        "t0_date": [D(2020, 7, 30), D(2019, 10, 25), D(2020, 8, 10), D(2020, 8, 10), D(2020, 8, 2)],
        "acceptance_et": ["2020-07-30T17:45:00", "2019-10-25T07:37:03", "2020-08-10T13:16:15", "2020-08-10T09:00:00", "2020-08-02T12:00:00"],
        "t0_rule": ["filing_index"] * 5})

    class Run:
        qc = Path(tempfile.mkdtemp())

    g = Gates(None)
    out = qc_checks.d3_t0(Run, g, f)
    gate = next(i for i in g.items if i["gate"] == "D3.t0_ne_filing_date_explained_by_cutoff")
    assert not gate["ok"] and set(gate["held"]) == {"4", "5"}  # 9 days late; earlier than the filing date without the cut-off
    assert out["accepted_after_filing_date"] == 2


# ---- D7: quarters vs YTD (AVP, UTL, HIG, ...) and a gross loss larger than revenue (ACTG, FCEL, ...) -------------------------

def _fin(q1=100.0, q2=110.0, q3=120.0, h1=210.0, m9=330.0, fy=460.0, filed=D(2017, 10, 26), gm=0.4, restated=False):
    rows = []
    for pt, fq, s, e, v in (("Q", 1, "01-01", "03-31", q1), ("Q", 2, "04-01", "06-30", q2), ("Q", 3, "07-01", "09-30", q3),
                            ("H1_YTD", 2, "01-01", "06-30", h1), ("M9_YTD", 3, "01-01", "09-30", m9), ("FY", 4, "01-01", "12-31", fy),
                            ("Q", 4, "10-01", "12-31", fy - m9)):
        rows.append({"cik": "0000000001", "period_type": pt, "fiscal_year": 2017, "fiscal_quarter": fq, "period_start": pd.Timestamp(f"2017-{s}").date(),
                     "period_end": pd.Timestamp(f"2017-{e}").date(), "period_status": "ok", "period_note": None, "revenue_first_reported": v,
                     "revenue_first_filed_date": filed, "restated_flag": restated, "revenue_concept_suspect": False, "gross_margin": gm})
    return pd.DataFrame(rows)


def test_quarters_that_disagree_with_the_ytd_quarantine_that_fiscal_year_but_not_its_fy_row():
    fp = xbrl.quarantine_sum_check_years(_fin(q2=120.0), tol=0.005)  # Q1+Q2 = 220 vs H1 210: 4.8 %
    bad = fp[fp.period_status == xbrl.SUM_CHECK_FAILED]
    assert sorted(bad.period_type) == ["H1_YTD", "M9_YTD", "Q", "Q", "Q", "Q"] and "Q1+Q2 vs H1_YTD differ by 4.8%" in bad.period_note.iloc[0]
    assert fp[fp.period_type == "FY"].period_status.tolist() == ["ok"]
    assert xbrl.sum_check_rows(fp[fp.period_status == "ok"], 0.005) == []  # nothing left for gate D7 to fail on


@pytest.mark.parametrize("kw", [{}, {"q2": 110.4}, {"q2": 120.0, "restated": True}, {"q2": 120.0, "filed": D(2015, 10, 26)}])
def test_consistent_restated_or_pre_window_years_are_not_quarantined(kw):
    fp = _fin(**kw)
    pd.testing.assert_frame_equal(xbrl.quarantine_sum_check_years(fp, tol=0.005), fp)


def _d7(fin: pd.DataFrame) -> dict:
    """Run gate D7 on one synthetic company; the gate items by name."""
    fin = fin.assign(revenue_concept="Revenues", gp_first_reported=fin.gross_margin * fin.revenue_first_reported, revenue_yoy=0.05,
                     derived=False)
    ctx = pd.DataFrame({"cik": ["0000000001"], "accession": ["a"], "t0_date": [D(2018, 2, 1)], "asof_max_known_date": [D(2017, 10, 26)]})

    class Run:
        qc = Path(tempfile.mkdtemp())

    g = Gates(None)
    qc_checks.d7_xbrl(Run, g, None, pd.DataFrame({"cik": ["0000000001"], "ticker_2015": ["SYN"]}), fin, ctx,
                      {"sum_check_tolerance": 0.005, "yoy_review_threshold": 2.0})
    return {i["gate"]: i for i in g.items}


@pytest.mark.parametrize("gm,scale,fails", [(-4.5, 1.0, False),   # ACTG: gross loss 4.5x revenue, a real number
                                            (101.3, 1.0, True),   # ESS: gross profit 101x revenue, the revenue concept is a subtotal
                                            (1.21, -1.0, True)])  # MANH: negative revenue
def test_gross_margin_gate_fails_on_gross_profit_above_revenue_but_not_on_a_gross_loss(gm, scale, fails):
    fin = _fin(gm=gm)
    fin["revenue_first_reported"] = fin.revenue_first_reported * scale
    items = _d7(fin)
    assert items["D7.gross_margin_in_range_in_window"]["ok"] is (not fails)
    assert items["D7.gross_loss_larger_than_revenue_in_window"]["actual"] == (7 if not fails else 0)


def test_sum_check_gate_passes_once_stage_c_quarantined_the_year():
    assert not _d7(_fin(q2=120.0))["D7.sum_checks_in_window_unrestated_exceedances"]["ok"]
    assert _d7(xbrl.quarantine_sum_check_years(_fin(q2=120.0), 0.005))["D7.sum_checks_in_window_unrestated_exceedances"]["ok"]


# ---- ADR-0046 (2026-11-22): D7's out-of-range gross margins quarantined (FF, GNE, MGPI, PDLI, SRNE), D2.f7 without the script --------

@pytest.mark.parametrize("gm,scale,note", [(3.118, 1.0, "gross profit above revenue"),   # MGPI FY2015: revenue a partial line
                                           (1.548, -1.0, "gross profit above revenue"),  # PDLI Q2 2019: negative revenue and gross profit
                                           (-2.0, -1.0, "revenue at or below 0")])        # a gross loss on negative revenue
def test_periods_gate_d7_rejects_are_quarantined_and_the_gate_then_passes(gm, scale, note):
    fin = _fin(gm=gm)
    fin["revenue_first_reported"] = fin.revenue_first_reported * scale
    assert not _d7(fin)["D7.gross_margin_in_range_in_window"]["ok"]
    fp = xbrl.quarantine_gross_margin_periods(fin)
    assert (fp.period_status == xbrl.GM_OUT_OF_RANGE).all() and fp.period_note.str.endswith(note).all()
    assert _d7(fp)["D7.gross_margin_in_range_in_window"]["ok"]


@pytest.mark.parametrize("kw", [{"gm": -4.5},                              # a gross loss larger than positive revenue: a real number
                                {"gm": 0.4},
                                {"gm": 3.118, "filed": D(2015, 10, 26)}])  # first reported before 2016: outside the window
def test_gross_losses_normal_margins_and_pre_window_periods_stay_ok(kw):
    fp = _fin(**kw)
    pd.testing.assert_frame_equal(xbrl.quarantine_gross_margin_periods(fp), fp)


def test_a_year_already_quarantined_by_the_sum_check_keeps_that_status():
    fp = xbrl.quarantine_gross_margin_periods(xbrl.quarantine_sum_check_years(_fin(q2=120.0, gm=2.0), 0.005))
    assert fp[fp.period_type == "FY"].period_status.tolist() == [xbrl.GM_OUT_OF_RANGE]
    assert set(fp[fp.period_type != "FY"].period_status) == {xbrl.SUM_CHECK_FAILED}


def _d2(f: pd.DataFrame, root: Path) -> dict:
    class Run:
        pass
    Run.root, Run.qc = root, root / "qc"
    Run.qc.mkdir(exist_ok=True)
    g = Gates(None)
    qc_checks.d2_f7_and_pilot(Run, g, f, {"sgml_shell_docs": 0, "pilot_pairs": 0})
    return {i["gate"]: i for i in g.items}


def test_a_cleaned_periodic_document_without_the_script_is_evidence_and_an_uncleaned_one_still_holds(tmp_path, monkeypatch):
    def offline(prefix):
        raise RuntimeError("offline")
    monkeypatch.setattr(qc_checks.gcs, "list_objects", offline)
    (tmp_path / "text").mkdir()
    rows = []
    for i, (stripped, ncdn, resid) in enumerate([(True, 1, 0), (False, 0, 0), (None, None, None)]):  # stripped; none (FF); not cleaned
        (tmp_path / f"text/{i}.txt").write_text("Clean text.")
        rows.append({"cik": f"000000000{i}", "accession": f"a{i}", "form": "10-Q", "script_stripped": stripped, "n_cdn_scripts": ncdn,
                     "n_residual_cdn_scripts": resid, "text_path": f"text/{i}.txt", "has_sgml_shell": False,
                     "raw_object": f"raw/edgar/{i}", "cleaned_sha256": "h"})
    items = _d2(pd.DataFrame(rows), tmp_path)
    gate, ev = items["D2.f7_every_periodic_doc_had_one"], items["D2.f7_periodic_docs_without_the_script"]
    assert not gate["ok"] and set(gate["held"]) == {"0000000002"}
    assert ev["kind"] == "evidence" and ev["actual"] == 1 and ev["detail"] == "0000000001 a1"
    assert _d2(pd.DataFrame(rows[:2]), tmp_path)["D2.f7_every_periodic_doc_had_one"]["ok"]
