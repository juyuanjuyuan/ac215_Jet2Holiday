from src.process import sgml

SHELL = (
    "<DOCUMENT>\n<TYPE>10-K\n<SEQUENCE>1\n<FILENAME>a10k.htm\n<DESCRIPTION>10-K\n<TEXT>\n"
    "<html><body><p>Hello</p>\t{script}</body>\n</html>\n</TEXT>\n</DOCUMENT>"
)
CDN = '<script type="text/javascript"  src="/_wPxOk28cEV9nzCHB4rN9sbjkGs/ENfEmwfpt48hfXG5/GzM7GGwHGgM/ES/JHClNELCo"></script>'
CDN_OTHER_DAY = '<script type="text/javascript"  src="/KSRe0AD3p8aBcDeFgHiJkLmNoPqRsTuVwXyZ/0123456789/abcdefghij"></script>'


def test_strip_sgml_shell_removes_wrapper():
    body, had, typ = sgml.strip_sgml_shell(SHELL.format(script=""))
    assert had and typ == "10-K"
    assert body.startswith("<html>") and body.rstrip().endswith("</html>")
    assert "<DOCUMENT>" not in body and "</TEXT>" not in body


def test_bare_html_is_untouched():
    s = "<html><body>x</body></html>"
    body, had, typ = sgml.strip_sgml_shell(s)
    assert (body, had, typ) == (s, False, None)


def test_cdn_script_stripped_but_real_script_kept():
    s, n = sgml.strip_cdn_script("<body>" + CDN + "</body>")
    assert n == 1 and "script" not in s
    s2, n2 = sgml.strip_cdn_script("<script>var a = 1;</script><script src='/x.js'></script>")
    assert n2 == 0 and "var a" in s2


def test_pilot_and_raw_twins_hash_equal_after_stripping():
    """F7: the same filing fetched on different days differs only by the rotating script path."""
    from src.process.clean import stripped_content
    from src.process.common import sha256_bytes

    a = stripped_content(SHELL.format(script=CDN).encode())[0]
    b = stripped_content(SHELL.format(script=CDN_OTHER_DAY).encode())[0]
    assert sha256_bytes(a.encode()) == sha256_bytes(b.encode())
    assert len(SHELL.format(script=CDN)) != len(SHELL.format(script=CDN_OTHER_DAY)) or CDN != CDN_OTHER_DAY


def test_doc_type_classification_covers_ex99_variants():
    for t in ("EX-99.1", "EX-99", "EX-99.01", "EX-99.02", "EX-99.", "EX-99..1", "EX-99.3"):
        assert sgml.classify_doc_type(t) == "ex99", t
    assert sgml.classify_doc_type("EX-1") == "ex1"
    assert sgml.classify_doc_type("8-K") == "main"
    for t in ("GRAPHIC", "ZIP", "XML", "EXCEL", "JSON", "EX-101.SCH", "EX-101.INS", "EX-10.1", "EX-3.2"):
        assert sgml.classify_doc_type(t) == "drop", t


SUBMISSION = b"""<SEC-DOCUMENT>0000006201-18-000005.txt : 20180125
<SEC-HEADER>0000006201-18-000005.hdr.sgml : 20180125
<ACCEPTANCE-DATETIME>20180125073024
ACCESSION NUMBER:\t\t0000006201-18-000005
CONFORMED SUBMISSION TYPE:\t8-K
ITEM INFORMATION:\t\tResults of Operations and Financial Condition
ITEM INFORMATION:\t\tRegulation FD Disclosure
FILED AS OF DATE:\t\t20180125
</SEC-HEADER>
<DOCUMENT>
<TYPE>8-K
<SEQUENCE>1
<FILENAME>a8k.htm
<TEXT>
<html><body>body text</body></html>
</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>EX-99.1
<SEQUENCE>2
<FILENAME>ex991.htm
<TEXT>
<html><body>press release</body></html>
</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>GRAPHIC
<SEQUENCE>3
<FILENAME>x.jpg
<TEXT>
begin 644 x.jpg
M_]C_X``02D9)1@`!`0$`2`!(``#_VP!#``@&!@<&!0@'!P<)"0@*#!0-#`L+
`
end
</TEXT>
</DOCUMENT>
</SEC-DOCUMENT>
"""


def test_parse_submission_header_and_documents():
    sub = sgml.parse_submission(SUBMISSION)
    assert sub.header["ACCEPTANCE-DATETIME"] == "20180125073024"
    assert sub.header["ACCESSION NUMBER"] == "0000006201-18-000005"
    assert sub.items == ["Results of Operations and Financial Condition", "Regulation FD Disclosure"]
    assert [d.type for d in sub.docs] == ["8-K", "EX-99.1", "GRAPHIC"]
    ex = sub.docs[1]
    assert SUBMISSION[ex.start:ex.end].strip() == b"<html><body>press release</body></html>"
