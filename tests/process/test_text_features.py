import datetime as dt

import pytest

from src.process import features, horizon, lex, numbers, segment


def split(s, table_row=False):
    return [s[a:b] for a, b in segment.split_sentences(s, table_row)]


def test_financial_text_is_not_split_inside_abbreviations_or_numbers():
    s = "Revenue was $1.2 billion in the U.S. and Canada. Apple Inc. reported approx. 5% growth on Dec. 31, 2018. See Note 5. Next."
    assert split(s) == [
        "Revenue was $1.2 billion in the U.S. and Canada.",
        "Apple Inc. reported approx. 5% growth on Dec. 31, 2018.",
        "See Note 5.",
        "Next.",
    ]
    assert split("The call is at 4:30 p.m. Eastern Time. A replay follows.") == ["The call is at 4:30 p.m. Eastern Time.", "A replay follows."]
    assert split("It filed with the SEC. The company grew.") == ["It filed with the SEC.", "The company grew."]
    assert split("Sales rose in the U.S. We expect more.") == ["Sales rose in the U.S.", "We expect more."]


def test_offsets_are_exact_and_table_rows_are_not_split():
    s = "  First sentence.  Second one!  Third?  "
    for a, b in segment.split_sentences(s):
        assert s[a:b] == s[a:b].strip() and s[a:b]
    row = "Net sales | $1,234. 5 | 12.2%"
    assert split(row, table_row=True) == [row]


def nums(s):
    return [(e["text"], e["unit"], e["value"], e["is_range"]) for e in numbers.extract_numbers(s, lex.match_text(s))]


def test_numbers_units_ranges_and_exclusions():
    assert nums("revenue of $1.3 billion to $1.4 billion") == [("$1.3 billion to $1.4 billion", "usd", 1.35e9, True)]
    assert nums("growth of 5% to 7%") == [("5% to 7%", "pct", 6.0, True)]
    assert nums("between 60% and 62%") == [("between 60% and 62%", "pct", 61.0, True)]
    assert nums("up 150 basis points") == [("150 basis points", "bps", 150.0, False)]
    assert nums("a 2.5x multiple") == [("2.5x", "x", 2.5, False)]
    assert nums("$5 and $6 respectively") == [("$5", "usd", 5.0, False), ("$6", "usd", 6.0, False)]
    assert nums("mid-single-digit growth")[0][:2] == ("mid-single-digit", "pct")
    assert nums("decline of (2.0)%") == [("(2.0)%", "pct", -2.0, False)]
    # not numbers: years, dates, quarter labels, forms, footnotes, times, COVID-19
    assert nums("In Q3 2018, on March 31, 2019 (see Note 5) per Form 10-K at 4:30 p.m. Q1'21 COVID-19 (1)") == []


def test_quantified_magnitude_definition():
    e = numbers.extract_numbers("5 million subscribers", "5 million subscribers")
    assert numbers.has_quantified_magnitude(e)  # count with a scale word
    assert not numbers.has_quantified_magnitude(numbers.extract_numbers("100 stores", "100 stores"))


REF = dt.date(2018, 3, 31)


def hz(s, ref=REF, fye=12, start_year=False):
    h = horizon.parse_horizon(lex.match_text(s), ref, fye, start_year)
    return h.kind, h.quarters


def test_horizon_explicit_relative_vague():
    assert hz("we expect revenue in the second quarter of 2018") == ("explicit", 1)
    assert hz("for the second half of 2018") == ("explicit", 3)
    assert hz("full year 2018 revenue") == ("explicit", 3)
    assert hz("in fiscal 2019") == ("explicit", 7)
    assert hz("revenue in Q3'18") == ("explicit", 2)
    assert hz("by December 31, 2019")[0] == "explicit"
    assert hz("next quarter") == ("relative", 1)
    assert hz("over the next twelve months") == ("relative", 4)
    assert hz("for the remainder of the year") == ("relative", 3)
    assert hz("going forward") == ("vague", None)
    assert hz("revenue was strong") == ("none", None)


def test_horizon_past_period_and_nested_year_are_not_future():
    # "fiscal 2018" inside "the first quarter of fiscal 2018" must not become a separate full-year anchor
    assert hz("revenue grew in the first quarter of fiscal 2018") == ("none", None)
    assert hz("in 2017 revenue grew")[0] == "none"


def test_horizon_respects_fiscal_year_end():
    # Apple-style Sept year end, reference period Dec quarter (Q1 FY2018): full-year FY2018 ends 3 quarters later
    assert hz("fiscal 2018", ref=dt.date(2017, 12, 30), fye=9) == ("explicit", 3)
    # ROST labels fiscal years by the year they start
    assert hz("fiscal 2018", ref=dt.date(2018, 5, 5), fye=1, start_year=True) == ("explicit", 3)


CTX = features.Ctx(t0_year=2018, ref_end=REF, fye_m=12)


def feat(s, safe=False, row=False):
    return features.sentence_features(s, CTX, safe, row)


def test_pre_tier_ladder():
    assert feat("We expect revenue to grow 5% to 7% in the second quarter of 2018.")["pre_tier"] == 3
    assert feat("We expect revenue to grow in the second quarter of 2018.")["pre_tier"] == 2
    assert feat("We expect revenue to grow going forward.")["pre_tier"] == 1
    assert feat("We expect to open new stores next year.")["pre_tier"] == 0               # no metric / direction
    assert feat("Revenue grew 5% in the first quarter of 2018.")["pre_tier"] == 0         # no forward-looking cue
    sh = "This release contains forward-looking statements under the Private Securities Litigation Reform Act; actual results may differ materially."
    assert feat(sh, safe=True)["pre_tier"] == 0 and feat(sh, safe=True)["is_candidate_fls"] is False
    assert feat(sh)["pre_tier"] == 0 and feat(sh)["boilerplate_score"] >= 2 / 3


def test_pre_tier_ignores_whether_the_metric_is_in_scope():
    f = feat("We expect capital expenditures to increase 10% in the second quarter of 2018.")
    assert f["in_scope_metric"] == "none" and f["pre_tier"] == 3


def test_hedge_proxy_formula_and_names():
    f = feat("Revenue may increase.")
    assert f["n_hedge_hits"] == 1 and f["n_booster_hits"] == 0 and f["hedge_proxy"] == pytest.approx(1 / (1 + 0 + 1))
    f = feat("Revenue will increase and we are confident.")
    assert f["n_booster_hits"] == 2 and f["hedge_proxy"] == 0
    assert "hedge_strength" not in f and "hedge_proxy" in f


def test_in_scope_metric_routing():
    assert feat("We expect gross margin to improve in the second quarter of 2018.")["in_scope_metric"] == "gross_margin"
    assert feat("We expect revenue to grow in 2018.")["in_scope_metric"] == "revenue_growth"
    assert feat("Total net revenue | $1,234 | $1,100", row=True)["in_scope_metric"] == "none"       # a line item, not a growth statement
    assert feat("Total net revenue | 12.2%", row=True)["in_scope_metric"] == "revenue_growth"
    assert feat("Cost of revenue increased.")["in_scope_metric"] == "none"                          # not revenue


def test_cue_lists_carry_the_matched_words():
    f = feat("We believe that if demand improves we will exceed our guidance.")
    assert {"will", "guidance"} <= set(f["fls_cues"]) and "we believe" in f["fls_cues"]
    assert f["conditional_cues"] == ["if"] and f["is_conditional_heuristic"]
    assert f["direction_cue"] == "increase" and any(h.startswith("inc:") for h in f["direction_hits"])
    assert f["future_time_cue"] == [] or all(isinstance(x, str) for x in f["future_time_cue"])


def test_level_guidance_is_flagged_but_not_promoted():
    f = feat("We expect revenue of $1.3 billion to $1.4 billion in the second quarter of 2018.")
    assert f["direction_cue"] == "none" and f["pre_tier"] == 0 and f["level_guidance_flag"] is True
