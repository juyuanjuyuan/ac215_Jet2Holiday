"""Stream stored 8-K-2.02 .txt files, extract EX-99.x text (and main 8-K body as fallback), and derive per-filing features:
 - guidance_flag: heuristic 'contains a forward-looking outlook / guidance section' (see H below)
 - title: first ~200 chars of the first EX-99.x (or 8-K body) for describing what the exhibit announces
Only derived rows are written; bytes are discarded.  usage: analyze_8k_exhibits.py --bucket B --manifest M --out O [--paths p1 p2 ..]
H (per exhibit, text = HTML stripped, boilerplate lines removed):
  forward sentence := a sentence/bullet-window that has ALL of
     (a) a guidance cue      : guidance | outlook | expects? | expected to | anticipates? | forecasts? | projects? | targets? | on track to | plans? to
     (b) a financial noun    : (not needed when the cue is guidance/outlook) revenue|sales|earnings|EPS|per share|margin|income|growth|cash flow|capital expenditure|capex|tax rate|EBITDA|
                               billings|bookings|deliveries|production|subscribers|expenses|opex|profit|loss|comparable|orders|free cash flow
     (c) a forward period    : (the|its|our)? (first|second|third|fourth|next|coming|current) quarter|full[- ]year|fiscal (year )?20xx|FY ?xx|Q[1-4]|next year|20xx (>= filing year)
     (d) a number            : $ amount, %, million/billion, or a numeric range in the sentence or the following 300 chars
  OR heading := a short line (<=90 chars) containing 'outlook' or 'guidance' (not 'forward-looking'), followed within 800 chars by (d).
  Lines with 'forward-looking statement', 'safe harbor', 'risks and uncertainties', 'actual results' are dropped first (cautionary boilerplate).
"""
import argparse, csv, html, re, sys
from concurrent.futures import ThreadPoolExecutor
from google.cloud import storage

DOC = re.compile(r"<DOCUMENT>\s*<TYPE>(\S+)(.*?)</DOCUMENT>", re.S)
CUE = re.compile(r"\b(guidance|outlook|expects?|expected to|expecting|anticipates?|anticipated|forecasts?)\b", re.I)
PRIOR = re.compile(r"(compared (to|with)|versus|relative to|exceed(ed|s)?|above|below|in line with|better than|ahead of|consistent with)\W+(our |the |its )?(prior |previous |initial |original )?(forward-looking )?(guidance|outlook)|guidance provided on|accounting (guidance|standards)|(guidance|outlook)\W+(that (we|the company) )?(previously|was previously)\W+(provided|given|issued)|previously (provided|issued|given)\W+(\w+\W+){0,2}(guidance|outlook)|(miss(ed)?|beat|exceed(ed|s)?|shortfall)\W+(\w+\W+){0,4}(guidance|outlook)", re.I)
FIN = re.compile(r"\b(revenues?|sales|earnings|eps|per share|margins?|income|growth|cash flows?|capital expenditures?|capex|tax rate|ebitda|billings|bookings|deliveries|production|subscribers?|expenses|opex|profit|loss|comparable|orders|net adds)\b", re.I)
PER = re.compile(r"\b(first|second|third|fourth|next|coming|upcoming|current)[- ](fiscal )?(quarter|year|half)\b|\bfull[- ]year\b|\bfiscal (year )?(20\d\d|\d\d)\b|\bfy ?\d\d\b|\bq[1-4]\b|\bnext year\b|\b(20\d\d)\b", re.I)
NUM = re.compile(r"\$ ?\d|\d ?%|\b\d[\d,\.]* ?(million|billion|percent|bps|basis points)\b|\b\d+(\.\d+)? ?(to|-|–|and) ?\$?\d+|\b(single|double)[- ]digit", re.I)  # v2: + word magnitudes
TGT = re.compile(r"\b(provid\w+|updat\w+|rais\w+|introduc\w+|reaffirm\w+|reiterat\w+|issu\w+|sets?)\b[^.\n]{0,60}\btargets?\b|\bfinancial targets?\b", re.I)  # v2: 'targets' as guidance cue (e.g. Adobe)
BOILER = re.compile(r"forward-looking statement|safe harbor|risks and uncertainties|actual results (may|could|to) differ|private securities litigation|cautionary", re.I)
HEAD = re.compile(r"(outlook|guidance|financial targets?)", re.I)
REVW = re.compile(r"\b(raises?|raised|lowers?|lowered|cuts?|updates?|updated|revises?|revised|reaffirms?|reiterates?|preliminary|pre-?announce\w*|withdraws?|increases? (its )?(outlook|guidance)|narrows?)\b", re.I)

def strip_html(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>|</h\d>|</table>", "\n", s)
    s = re.sub(r"(?i)</t[dh]>", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v  ​]+", " ", s)
    return re.sub(r"\n[ \n]*", "\n", s).strip()

def clean_body(raw):
    # drop SGML preamble up to <TEXT>
    i = raw.find("<TEXT>"); raw = raw[i + 6:] if i >= 0 else raw
    return strip_html(raw)

def analyse(text, filing_year):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    lines = [l for l in lines if not BOILER.search(l)]
    # (1) forward sentence windows
    best = ""
    n_fwd = 0
    joined = "\n".join(lines)
    for m in re.finditer(r"[^\n]+", joined):
        line = m.group(0)
        for sent in re.split(r"(?<=[.!?;:])\s+(?=[A-Z•\-])", line):
            if len(sent) < 25: continue
            strong = re.search(r"\b(guidance|outlook)\b", sent, re.I) or TGT.search(sent)
            if not ((CUE.search(sent) or TGT.search(sent)) and (strong or FIN.search(sent))): continue
            per = PER.search(sent)
            if not per: continue
            if PRIOR.search(sent): continue
            words = re.search(r"\b(first|second|third|fourth|next|coming|upcoming|current|full[- ]year|q[1-4])\b", sent, re.I)
            yrs = [int(y) for y in re.findall(r"\b(20\d\d)\b", sent)]
            if not words and not (yrs and max(yrs) >= filing_year): continue
            window = joined[m.start(): m.start() + len(line) + 300]
            if NUM.search(sent) or NUM.search(window[len(sent):len(sent) + 300]):
                n_fwd += 1
                if not best: best = sent[:220]
    # (2) heading
    head = ""
    for m in re.finditer(r"^(.{0,90})$", joined, re.M):
        l = m.group(1)
        if HEAD.search(l) and not re.search(r"forward|accounting", l, re.I) and not PRIOR.search(l) and len(l) >= 7:
            if NUM.search(joined[m.end(): m.end() + 800]): head = l.strip()[:120]; break
    return {"n_fwd_sentences": n_fwd, "heading": head, "guidance_flag": bool(n_fwd or head), "evidence": best or head}

def extract(txt):
    docs = [(m.group(1), m.group(2)) for m in DOC.finditer(txt)]
    ex99 = [(t, clean_body(b)) for t, b in docs if t.upper().startswith("EX-99")]
    main = next((clean_body(b) for t, b in docs if t.upper().startswith("8-K")), "")
    return ex99, main

def title_of(text):
    t = re.sub(r"(?i)^\s*(exhibit\s*99(\.\d+)?|ex-?99(\.\d+)?)\s*", "", text.strip())
    t = re.sub(r"\s+", " ", t)
    return t[:240]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--bucket"); ap.add_argument("--manifest"); ap.add_argument("--out"); ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--paths", nargs="*"); a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(a.manifest)) if r["source_type"] == "8-K-2.02" and (not a.paths or r["path"] in a.paths)]
    bucket = storage.Client().bucket(a.bucket)
    def one(r):
        base = {k: r[k] for k in ("ticker", "cik", "accession", "filing_date", "published_at", "items", "path")}
        try:
            txt = bucket.blob(r["path"]).download_as_bytes().decode("latin-1")
            ex99, main = extract(txt); fy = int(r["filing_date"][:4])
            if ex99:
                res = [analyse(b, fy) for _, b in ex99]
                any_pos = any(x["guidance_flag"] for x in res); first = next((x for x in res if x["guidance_flag"]), res[0])
                src = "ex99"; title = title_of(ex99[0][1]); chars = sum(len(b) for _, b in ex99); revw = sorted({m.group(0).lower() for _, b in ex99 for m in REVW.finditer(b[:1500])})
                pos = {"n_fwd_sentences": max(x["n_fwd_sentences"] for x in res), "heading": first["heading"], "guidance_flag": any_pos, "evidence": first["evidence"]}
            else:
                pos = analyse(main, fy); src = "main_8k"; title = title_of(re.sub(r"(?is).*?item\s*2\.02[^\n]*\n", "", main, count=1)); chars = len(main); revw = sorted({m.group(0).lower() for m in REVW.finditer(main[:3000])})
            return {**base, "source": src, "ex99_types": "|".join(t for t, _ in ex99), "text_chars": chars, **pos, "revision_words": "|".join(revw), "title": title, "error": ""}
        except Exception as e:
            return {**base, "source": "", "ex99_types": "", "text_chars": 0, "n_fwd_sentences": 0, "heading": "", "guidance_flag": False, "evidence": "", "revision_words": "", "title": "", "error": repr(e)}
    with ThreadPoolExecutor(a.workers) as ex: res = list(ex.map(one, rows))
    res.sort(key=lambda d: (d["ticker"], d["published_at"]))
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)
    ex = [d for d in res if d["source"] == "ex99"]
    print(f"filings {len(res)} | errors {sum(1 for d in res if d['error'])} | with EX-99.x {len(ex)} | guidance_flag among EX-99 filings: {sum(1 for d in ex if d['guidance_flag'])} ({sum(1 for d in ex if d['guidance_flag'])/max(1,len(ex)):.1%})")
