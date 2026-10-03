from src.process.htmltext import Block, blocks_to_text, html_to_blocks, merge_dropcaps


def texts(html):
    return [(b.kind, b.text) for b in html_to_blocks(html)]


def test_paragraph_boundaries_and_whitespace():
    html = "<html><body><div>First&nbsp;&nbsp;para\n  here</div><p>Second</p>line<br>third</body></html>"
    assert [t for _, t in texts(html)] == ["First para here", "Second", "line", "third"]


def test_inline_elements_join_without_spaces():
    assert texts("<p><font>Net</font><font>sales</font> up <b>5</b>%</p>") == [("para", "Netsales up 5%")]


def test_hidden_and_script_content_is_dropped():
    html = (
        "<html><head><title>T</title><style>p{}</style></head><body>"
        '<div style="display:none"><ix:header>HIDDEN XBRL</ix:header></div>'
        "<script>var x = 'secret';</script><p>Visible</p><p style='display: none'>also hidden</p></body></html>"
    )
    assert texts(html) == [("para", "Visible")]


def test_data_table_is_linearised_with_glued_currency_and_percent():
    html = (
        "<table><tr><td>Net sales</td><td>$</td><td>1,234</td><td>$</td><td>1,100</td><td>12.2</td><td>%</td></tr>"
        "<tr><td>Operating margin</td><td>(</td><td>2.5</td><td>)</td></tr></table>"
    )
    got = texts(html)
    assert got[0] == ("table", "Net sales | $1,234 | $1,100 | 12.2%")
    assert got[1] == ("table", "Operating margin | (2.5)")


def test_layout_table_flows_as_paragraphs():
    html = "<table><tr><td><p>One long paragraph of text.</p></td></tr><tr><td><p>Another.</p></td></tr></table>"
    assert texts(html) == [("para", "One long paragraph of text."), ("para", "Another.")]


def test_nested_table_outer_flows_inner_is_linearised():
    html = "<table><tr><td><table><tr><td>Revenue</td><td>5%</td></tr></table></td></tr></table>"
    assert texts(html) == [("table", "Revenue | 5%")]


def test_prose_in_label_value_table_is_not_a_table_row():
    prose = "We expect revenue to grow. " * 20
    html = f"<table><tr><td>(1)</td><td>{prose}</td></tr></table>"
    got = texts(html)
    assert all(kind == "para" for kind, _ in got)
    assert any("We expect revenue to grow." in t for _, t in got)


def test_page_numbers_and_toc_backlinks_are_dropped():
    html = "<p>Text before</p><p>42</p><p>Table of Contents</p><p>Text after</p>"
    assert [t for _, t in texts(html)] == ["Text before", "Text after"]


def test_dropcap_split_item_heading_is_merged():
    html = "<div>I</div><div>tem 7. Management's Discussion and Analysis</div>"
    assert texts(html) == [("para", "Item 7. Management's Discussion and Analysis")]
    merged = merge_dropcaps([Block("I", "para"), Block("tem 7.", "para")])
    assert [b.text for b in merged] == ["Item 7."]


def test_offsets_roundtrip():
    blocks = html_to_blocks("<p>alpha</p><table><tr><td>a</td><td>b</td></tr></table><p>gamma</p>")
    text, starts, ends = blocks_to_text(blocks)
    assert [text[s:e] for s, e in zip(starts, ends)] == [b.text for b in blocks]
    assert text == "alpha\na | b\ngamma"


def test_xml_declaration_and_ix_namespace_tags_parse():
    html = '<?xml version="1.0" encoding="utf-8"?><html xmlns:ix="x"><body><p>Revenue <ix:nonfraction>5</ix:nonfraction> million</p></body></html>'
    assert texts(html) == [("para", "Revenue 5 million")]
