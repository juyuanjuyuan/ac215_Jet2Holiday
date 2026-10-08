"""Classify every 8-K-2.02 that sits in a <=45-day cluster (or was flagged by the 5th-in-fiscal-year rule) as
   role = regular_release  (the ordinary quarterly earnings release; flagged by the rules only because an off-cadence filing is adjacent
                            or because the fiscal year contains extra 2.02 filings)
   role = off_cadence      (everything else = candidate guidance revision / event)
plus a type and a one-line description. Types/descriptions come from the extracted headline+lead (candidate_revisions_described.csv);
entries I read in full are overridden in OVERRIDES. Output: candidate_revisions_final.csv"""
import csv, re
from collections import defaultdict

d = list(csv.DictReader(open("ingest_outputs/full/candidate_revisions_described.csv")))
RES = re.compile(r"(reports?|reported|announces?)\b.*\b(results|quarter|earnings|year)|\bresults\b|\bQ[1-4]\b.*(results|update)|(quarter|year).*\bupdate\b", re.I)
NOTREG = re.compile(r"preliminary|pre-?announce|estimated|business update|investor relations|covid|adjusts|revises|shifts|recast|transcript|conference|presentation", re.I)

OVERRIDES = {  # (ticker, date): (role, type, one_line)
    ("AAL", "2020-07-02"): ("off_cadence", "business/IR update", "Liquidity update: new $4.5B financing, bridge-loan refinancing, term sheet for $4.75B Treasury loan"),
    ("AAL", "2021-04-13"): ("off_cadence", "guidance update", "Q1 2021 investor update with revised outlook (COVID-era capacity/cost/liquidity)"),
    ("AAPL", "2019-01-02"): ("off_cadence", "guidance revision", "Apple cuts fiscal Q1 2019 revenue guidance (about $84B) citing China/iPhone weakness; 8-K carries the CEO investor letter"),
    ("ALXN", "2017-01-05"): ("off_cadence", "accounting review + guidance reaffirmed", "Audit committee concludes prior results need no restatement; FY2016 revenue/EPS expected within guided ranges; JPM conference and earnings dates"),
    ("CMCSA", "2019-02-04"): ("off_cadence", "presentation change", "Non-GAAP reconciliation: Comcast will now present Adjusted EPS"),
    ("EA", "2018-08-30"): ("off_cadence", "guidance update", "Battlefield V launch date set (Nov 20); FY2019 outlook revised for launch timing, FX and mobile"),
    ("EBAY", "2024-01-24"): ("off_cadence", "corporate event", "eBay announces cutting about 1,000 roles (~9% of workforce) plus contractor reductions"),
    ("FISV", "2019-01-16"): ("off_cadence", "preliminary results", "Preliminary Q4 2018 results and 2019 outlook (announced ahead of the earnings release)"),
    ("FISV", "2019-10-03"): ("off_cadence", "accounting / presentation change", "Combined adjusted supplemental financials for the First Data acquisition (closed 2019-07-29)"),
    ("FISV", "2020-04-01"): ("off_cadence", "accounting / presentation change", "Segment realignment effective Q1 2020, with recast segment financials"),
    ("FISV", "2023-11-15"): ("off_cadence", "accounting / presentation change", "Plan to realign three reportable segments into two (Merchant Solutions, Financial Solutions)"),
    ("FISV", "2024-03-26"): ("off_cadence", "accounting / presentation change", "Segment realignment effective Q1 2024, with recast segment financials"),
    ("GILD", "2021-01-11"): ("off_cadence", "guidance update", "Gilead announces updated 2020 guidance (JPM-week pre-announcement)"),
    ("0001104659-22-010300",): ("off_cadence", "corporate event", "Same-day 8-K on the ViiV settlement: $1.25B payment and ongoing royalty, booked in Q1 2022"),
    ("0000882095-22-000003",): ("regular_release", "regular earnings release", "Q4/FY2021 results (same-day companion to the ViiV settlement 8-K)"),
    ("0001193125-21-101287",): ("regular_release", "regular earnings release", "Fiscal Q2 2021 results, guidance raised (same day as the recast 8-K)"),
    ("0001193125-21-101289",): ("off_cadence", "accounting / presentation change", "Same-day recast of prior periods for the pending sale of Alliance Healthcare"),
    ("EA", "2018-07-26"): ("regular_release", "regular earnings release", "Q1 FY19 results"),
    ("NFLX", "2020-01-21"): ("regular_release", "regular earnings release", "Q4 2019 results and Q1 2020 forecast (shareholder letter)"),
    ("NFLX", "2019-01-17"): ("regular_release", "regular earnings release", "Q4 2018 results and Q1 2019 forecast (shareholder letter)"),
    ("SIRI", "2016-01-05"): ("off_cadence", "guidance update", "SiriusXM exceeds 2015 subscriber guidance (29.6M subs, +2.3M net adds); issues 2016 guidance"),
    ("INTU", "2022-02-14"): ("off_cadence", "guidance update", "Intuit reiterates FY2022 revenue guidance; pre-announces Q2 revenue expectation"),
    ("INTU", "2022-11-01"): ("off_cadence", "guidance update", "Intuit reiterates FY2023 operating income/EPS guidance; expects Q1 results (pre-announcement)"),
    ("CELG", "2019-01-07"): ("off_cadence", "guidance update", "Celgene issues 2019 financial guidance and key milestones (JPM-week, ahead of Q4 earnings)"),
    ("REGN", "2025-01-13"): ("off_cadence", "preliminary results", "JPM Healthcare Conference business update, including preliminary FY2024 figures"),
    ("CELG", "2017-01-09"): ("off_cadence", "preliminary results", "Celgene announces preliminary 2016 unaudited results (JPM week, before the Q4 release)"),
    ("EA", "2025-01-22"): ("off_cadence", "preliminary results", "EA pre-announces preliminary Q3 FY25 results ahead of the 2025-02-04 earnings release"),
    ("INTU", "2018-07-18"): ("off_cadence", "guidance update", "Intuit sells its data center / accelerates cloud strategy; revises Q4 and FY2018 GAAP operating income guidance"),
    ("CTSH", "2023-01-12"): ("off_cadence", "guidance update", "Cognizant updates Q4 and full-year 2022 guidance (the same 8-K also carries an Item 5.02 officer change)"),
    ("GOOG", "2023-04-20"): ("off_cadence", "disclosure update", "Blog post ahead of Q1 2023 earnings on reporting/disclosure changes (workforce charges, useful-life change, segments)"),
    ("ILMN", "2016-07-26"): ("regular_release", "regular earnings release", "Q2 2016 results; release filed as document type EX-1 (not EX-99.1)"),
    ("ILMN", "2016-05-03"): ("regular_release", "regular earnings release", "Q1 2016 results; release filed as document type EX-1 (not EX-99.1)"),
    ("ILMN", "2016-07-27"): ("off_cadence", "supplemental Q&A", "Next-day 8-K furnishing a Q&A on Q2 2016 results (sequencing instrument decline)"),
    ("ILMN", "2016-01-14"): ("off_cadence", "conference presentation/transcript", "Transcript of Illumina's investor call around the January 2016 JPM conference"),
    ("KHC", "2018-03-27"): ("off_cadence", "accounting / presentation change", "Supplemental recast of prior-period results for the new EMEA segment structure"),
    ("KHC", "2019-05-06"): ("off_cadence", "restatement", "Non-reliance (Item 4.02): Kraft Heinz to restate prior results (procurement accounting investigation); 10-K delayed"),
    ("KHC", "2019-06-07"): ("off_cadence", "corporate event", "Announces 10-K filing with restatement; director retirement (Item 5.02)"),
    ("KHC", "2020-04-06"): ("off_cadence", "business/IR update", "COVID-19 business update: demand trends and liquidity"),
    ("NFLX", "2019-01-03"): ("off_cadence", "accounting / presentation change", "Reclassification of streaming personnel expenses; recast prior quarters (effective Q4 2018)"),
    ("NFLX", "2019-12-16"): ("off_cadence", "accounting / presentation change", "Supplemental streaming revenue and membership tables by region"),
    ("ORLY", "2017-07-05"): ("off_cadence", "preliminary results", "Q2 2017 comparable store sales (+1.7%) and the earnings date announcement"),
    ("PCLN", "2016-10-06"): ("off_cadence", "accounting / presentation change", "Recast of certain prior-period non-GAAP results"),
    ("PYPL", "2016-04-12"): ("off_cadence", "accounting / presentation change", "Reclassification of operating expenses from Q1 2016, with recast prior periods"),
    ("PYPL", "2019-04-09"): ("off_cadence", "accounting / presentation change", "Presentation change from Q1 2019 (non-GAAP treatment of strategic investment gains/losses)"),
    ("PYPL", "2019-07-09"): ("off_cadence", "preliminary results", "Expects Q2 2019 pre-tax gain of $218M on strategic investments (about +$0.14 EPS)"),
    ("PYPL", "2019-10-08"): ("off_cadence", "preliminary results", "Expects Q3 2019 pre-tax loss of $228M on strategic investments"),
    ("PYPL", "2020-01-09"): ("off_cadence", "preliminary results", "Expects Q4 2019 pre-tax gain of $38M on strategic investments"),
    ("PYPL", "2020-04-09"): ("off_cadence", "accounting / presentation change", "Non-GAAP results to exclude all strategic investment gains/losses from Q1 2020"),
    ("SBUX", "2020-04-08"): ("off_cadence", "business/IR update", "COVID-19 letter to investors: store closures and business impact"),
    ("SIRI", "2016-04-11"): ("off_cadence", "preliminary results", "Preliminary Q1 2016 subscriber results (30.1M subscribers, +465K net adds)"),
    ("TXN", "2018-07-18"): ("off_cadence", "preliminary results + corporate event", "Q2 2018 results reported early (revenue $4.02B, EPS $1.40) alongside CEO resignation"),
    ("INTC", "2021-01-14"): ("off_cadence", "guidance update", "Intel expects to exceed prior Q4 2020 revenue and EPS guidance; CEO succession (Item 5.02)"),
    ("KHC", "2018-02-16"): ("regular_release", "regular earnings release", "Q4/FY2017 results"),
}


def kind(r):
    h = (r["headline"] + " " + r["lead"]).lower()
    t = r["ticker"]
    hd = r["headline"].lower()
    if t == "TSLA":
        if re.search(r"e-?mail", hd): return "non-earnings: CEO email to employees"
        mth, day = int(r["filing_date"][5:7]), int(r["filing_date"][8:10])
        if re.search(r"production|deliver", hd) or (mth in (1, 4, 7, 10) and day <= 8): return "operational release (production/deliveries)"
        return "regular earnings release"
    if re.search(r"preliminary|pre-?announce", hd) or re.search(r"expects that its (gaap|financial)|expects to report", h): return "preliminary results"
    if re.search(r"transcript|presentation|j\.? ?p\.? ?morgan|participants|healthcare conference|investor conference", h): return "conference presentation/transcript"
    if re.search(r"investor relations update", hd): return "guidance update"
    if re.search(r"guidance|outlook|expectations", hd) and re.search(r"updat|adjust|revis|exceed|beats|issues|provides|reiterat|cuts|lower|raise|shift", hd): return "guidance update"
    if re.search(r"covid|business update|liquidity", h): return "business/IR update"
    if re.search(r"guidance|outlook|expectations", h) and re.search(r"updat|adjust|revis|exceed|beats|issues|provides|reiterat|cuts|lower|raise", h): return "guidance update"
    if re.search(r"restat|non-reliance|recast|reclassif|realign|supplemental|non-gaap|segment", h): return "accounting / presentation change"
    return "other (see headline)"


by = defaultdict(list)
for r in d: by[(r["ticker"], r["cluster_id"])].append(r)
out = []
for key, rows in by.items():
    rows.sort(key=lambda r: r["filing_date"])
    ovr = lambda r: (r["accession"],) in OVERRIDES or (r["ticker"], r["filing_date"]) in OVERRIDES
    cands = [r for r in rows if (RES.search(r["headline"]) or int(r["text_chars"] or 0) >= 20000) and not NOTREG.search(r["headline"])
             and kind(r) not in ("conference presentation/transcript", "preliminary results") and not ovr(r)]
    if key[0] == "TSLA": cands = [r for r in rows if kind(r) == "regular earnings release"]
    strong = [r for r in cands if RES.search(r["headline"])]
    regs = {r["accession"] for r in (strong if strong else ([max(cands, key=lambda r: int(r["text_chars"] or 0))] if cands else []))}
    if key[0] == "TSLA": regs = {r["accession"] for r in cands}
    for r in rows:
        k = (r["ticker"], r["filing_date"])
        if (r["accession"],) in OVERRIDES: role, typ, line = OVERRIDES[(r["accession"],)]
        elif k in OVERRIDES: role, typ, line = OVERRIDES[k]
        elif r["headline"].strip().startswith("Results of Operations and Financial Condition") and r["ticker"] in ("REGN", "BIIB"):
            role, typ, line = "off_cadence", "preliminary results", "Pre-announces acquired IPR&D charge for the quarter (GAAP and non-GAAP impact)"
        elif r["ticker"] == "BIIB" and "expects that its gaap" in r["headline"].lower():
            role, typ, line = "off_cadence", "preliminary results", "Pre-announces acquired IPR&D / upfront / milestone expense for the quarter (GAAP and non-GAAP impact)"
        elif re.search(r"investor relations update", r["headline"], re.I) and r["ticker"] == "AAL":
            role, typ, line = "off_cadence", "guidance update", re.sub(r"\s+", " ", r["headline"]) + ": pre-earnings update to the quarter's outlook"
        elif r["accession"] in regs: role, typ, line = "regular_release", "regular earnings release", r["headline"][:150]
        else: role, typ, line = "off_cadence", kind(r), re.sub(r"\s+", " ", r["headline"])[:150]
        if typ == "conference presentation/transcript" and k not in OVERRIDES and "update" not in r["headline"].lower():
            line = "J.P. Morgan Healthcare Conference presentation/transcript furnished under Item 2.02 (January " + r["filing_date"][:4] + ")"
        if r["ticker"] == "TSLA" and k not in OVERRIDES and (r["accession"],) not in OVERRIDES:
            if typ == "operational release (production/deliveries)": line = "Quarterly production & deliveries release: " + re.sub(r"\s+", " ", r["headline"])[:110]
            elif typ == "regular earnings release": line = "Quarterly earnings update letter: " + re.sub(r"\s+", " ", r["headline"]).replace(" Exhibit 99.1", "")[:100]
            elif typ.startswith("non-earnings"): line = "Musk email to all employees (" + re.sub(r"\s+", " ", r["headline"])[:90] + ")"
        out.append({"ticker": r["ticker"], "filing_date": r["filing_date"], "role": role, "type": typ, "one_line": line,
                    "rule_flags": r["flags"], "days_since_prev_202": r["days_since_prev_202"], "cluster_size": r["cluster_size"], "guidance_flag": r["guidance_flag"],
                    "items": r["items"], "accession": r["accession"], "headline_extracted": r["headline"][:160]})
out.sort(key=lambda o: (o["ticker"], o["filing_date"]))
with open("ingest_outputs/full/candidate_revisions_final.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
off = [o for o in out if o["role"] == "off_cadence"]
print("described filings:", len(out), "| regular_release:", sum(1 for o in out if o["role"] == "regular_release"), "| off_cadence:", len(off))
from collections import Counter
print("off_cadence by type:", dict(Counter(o["type"] for o in off).most_common()))
print("off_cadence by ticker:", dict(Counter(o["ticker"] for o in off).most_common()))
nonrev = [o for o in off if o["type"] != "operational release (production/deliveries)"]
print("off_cadence excluding TSLA routine deliveries:", len(nonrev))
