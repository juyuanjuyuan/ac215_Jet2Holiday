"""A2 regression cases: one synthetic layout per method / known failure mode of a naive `Item 7` splitter."""
from src.process.htmltext import Block, blocks_to_text, html_to_blocks
from src.process.mdna import locate_mdna

FILL = "Revenue increased 5% compared with the prior year driven by higher volume and pricing. " * 12  # ~1k chars


def P(t):
    return Block(t, "para")


def T(t):
    return Block(t, "table")


def body(n=20):
    return [P(FILL) for _ in range(n)]


def locate(blocks, form="10-K"):
    text, st, en = blocks_to_text(blocks)
    return locate_mdna(blocks, st, en, form), blocks, text


def test_item_heading_skips_toc_rows_and_page_headers():
    blocks = (
        [T("Item 7. | Management's Discussion and Analysis of Financial Condition and Results of Operations | 33"),
         T("Item 7A. | Quantitative and Qualitative Disclosures About Market Risk | 56"),
         T("Item 8. | Financial Statements and Supplementary Data | 57")]
        + body(3)
        + [P("Item 7. Management's Discussion and Analysis of Financial Condition and Results of Operations")]
        + body(20)
        + [P("Item 7A. Quantitative and Qualitative Disclosures About Market Risk")] + body(2)
    )
    res, blocks, text = locate(blocks)
    assert res.method == "item_heading" and res.flag == ""
    assert text[res.char_start:].startswith("Item 7. Management's Discussion")
    assert blocks[res.end_block].text.startswith("Item 7A.")
    assert res.char_len > 8000


def test_toc_without_following_items_does_not_swallow_the_body():
    blocks = [T("Item 7. | Management's Discussion and Analysis | 33")] + body(5) + [P("Item 7. Management's Discussion and Analysis")] + body(4) + [P("Item 8. Financial Statements")] + body(2)
    res, blocks, text = locate(blocks)
    assert res.method == "item_heading"
    assert res.start_block == 6  # the body heading, not the table-of-contents row
    assert blocks[res.end_block].text.startswith("Item 8")


def test_10q_uses_item_2_not_part_ii_item_2():
    blocks = (
        [P("Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations")] + body(5)
        + [P("Item 3. Quantitative and Qualitative Disclosures About Market Risk")] + body(1)
        + [P("Item 2. Unregistered Sales of Equity Securities")] + body(3)
    )
    res, blocks, _ = locate(blocks, "10-Q")
    assert res.method == "item_heading" and blocks[res.start_block].text.startswith("Item 2. Management")
    assert blocks[res.end_block].text.startswith("Item 3.")


def test_dropcap_split_heading_found_after_html_conversion():  # TSLA
    html = ("<div>I</div><div>tem 7. Management's Discussion and Analysis of Financial Condition and Results of Operations</div>"
            + "".join(f"<p>{FILL}</p>" for _ in range(6)) + "<div>I</div><div>tem 7A. Quantitative and Qualitative Disclosures About Market Risk</div><p>x</p>")
    res, blocks, _ = locate(html_to_blocks(html))
    assert res.method == "item_heading" and blocks[res.start_block].text.startswith("Item 7. Management")


def test_item_and_title_in_separate_blocks():  # INTU
    blocks = [P("ITEM 2")] + [P("MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS")] + body(5) + [P("ITEM 3")] + [P("QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK")] + body(1)
    res, blocks, _ = locate(blocks, "10-Q")
    assert res.method == "item_heading" and res.start_block == 0 and blocks[res.end_block].text == "ITEM 3"


def test_crossref_index_layout_without_item_numbers():  # INTC / ILMN
    blocks = (
        body(2)
        + [P("Management's Discussion and analysis (md&A) - results of operations")] + body(8)
        + [P("QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK")] + body(2)
        + [P("FORM 10-K CROSS-REFERENCE INDEX"), T("Item 7. | Management's Discussion and Analysis of Financial Condition and Results of Operations: | Pages 15-35")]
    )
    res, blocks, _ = locate(blocks)
    assert res.method == "crossref_index" and "cross-reference index present" in res.note
    assert blocks[res.start_block].text.lower().startswith("management's discussion")
    assert blocks[res.end_block].text.startswith("QUANTITATIVE")


def test_narrative_analysis_reduced_disclosure_format():  # DISH
    blocks = [P("Item 7. MANAGEMENT'S NARRATIVE ANALYSIS OF RESULTS OF OPERATIONS")] + body(4) + [P("Item 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK")] + body(1)
    res, _, _ = locate(blocks)
    assert res.method == "narrative_analysis" and res.flag == "reduced_disclosure_format"


def test_short_span_is_flagged_not_failed():
    blocks = [P("Item 7. Management's Discussion and Analysis")] + body(3) + [P("Item 7A. Quantitative and Qualitative Disclosures About Market Risk")]
    res, _, _ = locate(blocks)
    assert res.method == "item_heading" and res.flag == "short"


def test_failure_is_explicit_never_silent():
    res, _, _ = locate(body(10))
    assert res.method == "FAILED" and res.char_start is None and "none >=" in res.note
    # a stub (heading immediately followed by the next item) is also a failure, not a tiny MD&A
    res2, _, _ = locate([P("Item 7. Management's Discussion and Analysis"), P("incorporated by reference"), P("Item 8. Financial Statements")] + body(3))
    assert res2.method == "FAILED"


# ---- relaxed_heading: layouts of D25 companies held by proc_20261030_r2 (tried only after every method above fails) ----

def relaxed(start, end, form="10-K", n=20, pre=()):
    res, blocks, _ = locate(list(pre) + start + body(n) + end + body(2), form)
    return res, blocks


def test_relaxed_stray_glyph_before_item_and_dash_separator():  # THG "0ITEM 7–MANAGEMENT'S"
    res, blocks = relaxed([P("0ITEM 7–MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS"),
                           T("Introduction | 36"), T("Quantitative and Qualitative Disclosures about Market Risk | 56")],
                          [P("ITEM 7A–QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK")])
    assert res.method == "relaxed_heading" and blocks[res.end_block].text.startswith("ITEM 7A")  # the MD&A contents rows are not its end


def test_relaxed_items_2_and_3_and_item_dot_number():  # NTRS, RES
    res, blocks = relaxed([P("Items 2. and 3. Management’s Discussion and Analysis of Financial Condition and Results of Operations")],
                          [P("Item 4. Controls and Procedures")], form="10-Q")
    assert res.method == "relaxed_heading" and blocks[res.start_block].text.startswith("Items 2. and 3.")
    res, _ = relaxed([T("ITEM. 2 | MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS")],
                     [P("ITEM 3. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK")], form="10-Q")
    assert res.method == "relaxed_heading"


def test_relaxed_heading_split_over_blocks_and_word_per_block_layout():  # ORC, CALM
    res, blocks = relaxed([P("ITEM 2. MANAGEMENT’S"), P("DISCUSSION AND ANALYSIS OF FINANCIAL"), P("CONDITION AND RESULTS OF OPERATIONS")],
                          [P("ITEM 3. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK")], form="10-Q")
    assert res.method == "relaxed_heading" and res.note == "start: item heading split over blocks"
    words = [P(w) for w in ("We", "describe", "this", "in", "Part", "II,", "Item", "8", "of", "the", "report.")]
    prose = [P(w) for w in ("revenue", "grew", "in", "the", "quarter.") * 400]
    blocks = [P("ITEM"), P("2."), P("MANAGEMENT’S"), P("DISCUSSION"), P("AND"), P("ANALYSIS")] + prose + words + prose \
        + [P("ITEM 3. QUANTITATIVE"), P("AND QUALITATIVE"), P("DISCLOSURES ABOUT MARKET RISK")] + prose
    res, blocks, _ = locate(blocks, "10-Q")
    assert res.method == "relaxed_heading" and blocks[res.end_block].text == "ITEM 3. QUANTITATIVE"  # "Item 8" in prose is not an end
    assert res.flag == "word_per_block_layout"


def test_relaxed_long_heading_and_item_7_in_a_10q():  # UTL, TASR
    long_head = "Item 7. | Management’s Discussion and Analysis of Financial Condition and Results of Operations (MD&A) " \
                "(Note references are to the Notes to Consolidated Financial Statements included in Part II, Item 8)"
    assert len(long_head) > 200
    res, _ = relaxed([T(long_head)], [T("Item 7A. | Quantitative and Qualitative Disclosures about Market Risk")])
    assert res.method == "relaxed_heading"
    res, blocks = relaxed([P("Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations")],
                          [P("Item 3. Quantitative and Qualitative Disclosures About Market Risk")], form="10-Q")
    assert res.method == "relaxed_heading" and blocks[res.end_block].text.startswith("Item 3.")


def test_relaxed_financial_review_ends_at_the_first_statement_not_at_a_toc_header():  # PNC 10-Q
    toc = [T("Item 2. Management’s Discussion and Analysis of Financial Condition and Results of Operations (MD&A)."),
           T("Financial Review | 1"), T("Executive Summary | 3")]
    res, blocks = relaxed([P("FINANCIAL REVIEW"), P("CONSOLIDATED INCOME STATEMENT REVIEW")], [P("CONSOLIDATED INCOME STATEMENT")],
                          form="10-Q", pre=toc + body(2))
    assert res.method == "relaxed_heading" and blocks[res.start_block].text == "FINANCIAL REVIEW"
    assert blocks[res.end_block].text == "CONSOLIDATED INCOME STATEMENT"


def test_relaxed_cross_reference_rows_are_not_ends():  # NBL
    start = [P("Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations"), P(FILL[:300]),
             T("Item 8. Financial Statements and Supplementary Data – Note 5. Acquisitions and Divestitures"),
             T("Item 8. Financial Statements and Supplementary Data – Consolidated Statements of Cash Flows | Liquidity and Capital Resources")]
    res, blocks = relaxed(start, [P("Item 7A. Quantitative and Qualitative Disclosures About Market Risk")])
    assert res.method == "relaxed_heading" and blocks[res.end_block].text.startswith("Item 7A.")


def test_relaxed_does_not_turn_an_incorporated_by_reference_stub_into_an_mdna():  # PGR, VZ, SEB...: the MD&A is in Exhibit 13
    stub = "Incorporated by reference from the Annual Report to Shareholders, which is included as Exhibit 13 to this Form 10-K."
    blocks = body(5) + [P("ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS"), P(stub),
                        P("ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK"), P(stub),
                        P("ITEM 8. FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA"), P(stub)] + body(5)
    res, _, _ = locate(blocks)
    assert res.method == "incorporated_by_reference" and res.char_start is None  # no span; the filing goes out of scope


def test_relaxed_never_changes_a_filing_the_other_methods_locate():
    blocks = [P("0ITEM 7–MANAGEMENT’S DISCUSSION AND ANALYSIS")] + body(30) + [P("Item 7. Management's Discussion and Analysis")] \
        + body(5) + [P("Item 7A. Quantitative and Qualitative Disclosures About Market Risk")] + body(2)
    res, blocks, _ = locate(blocks)
    assert res.method == "item_heading" and blocks[res.start_block].text.startswith("Item 7.")
