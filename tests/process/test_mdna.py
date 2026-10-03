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
