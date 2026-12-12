# Video segment: the app (live demo) and selection bias (emilyyyliuu)

Draft of 2026-12-12 for the MS5 video (M5-07.1, script owner paranxia919). It covers the parts emilyyyliuu built: the React app (M4-06,
the live demo, 2:30-5:00) and the selection correction (M4-03, one beat in the architecture section or in "challenges and solutions",
5:00-6:00). The click path is `docs/showcase/demo.md`; record on https://8-233-109-244.sslip.io at 1920x1080, a clean browser profile.

Length at 150 words a minute: A 57 words (23 s), B 46 (18 s), C 46 (18 s), D 39 (16 s), E 53 (21 s): about 96 s for A-E. To save time,
cut D first, then B's last sentence.

Numbers spoken: only rows of `docs/report/numbers.md` (D1, S3, S5, S6, S8). Checked on the narration lines alone (`grep '^> '` of this
file into a scratch file, then `python3 scripts/check_numbers.py <that file>`: every number is in the table).

## A. A company, never one score (about 20 s)

**Screen.** The home page; type AAPL in its search. Hover over the company card (claims, scored), then the three track-record cards
(gross margin, revenue, capex) and their dot-and-whisker charts.

**Narration.**
> This is the app. We follow 350 companies. Every rate here is one kind of claim, one horizon: how often the company met its own
> guidance, next to other companies, with how many claims we checked and an interval. There is no single score, because the same
> company can be reliable on revenue and not on capex.

## B. A claim that missed (about 20 s)

**Screen.** Scroll to the claims, click a red chip. The verdict banner, the number line (the gold band is the guidance, the red diamond
what was reported), then "How the verdict was checked" and the link to the filing on sec.gov.

**Narration.**
> Here is a miss. The gold band is what the company guided; the red diamond is what it reported. Below, how the verdict was checked:
> the source, the evidence, and the sentence from the filing, one click away. Every verdict can be checked by the viewer.

## C. Ask the model (about 20 s)

**Screen.** Live claim: its introduction, then **Try it**. Type a ticker in the search, pick an open claim. The probability, the base
rate beside it, the model's interval against the guidance on the number line; open "Why this probability" with its cited sentences.

**Narration.**
> This claim is not decided yet. The model gives the chance the guidance is met, from filings public so far, with the base rate
> beside it, and its interval for the value. Why this probability is written from cited filings, and it never changes the number.

## D. Honest about errors (about 20 s)

**Screen.** Calibration: the error table by year with the flagged year, then the reliability diagram.

**Narration.**
> The app shows where the model is wrong as clearly as where it is right: the years its intervals held less often are flagged, and
> the reliability chart shows whether a stated probability matches how often claims came true.

## E. Selection bias (about 25 s; architecture section or "challenges and solutions")

**Screen.** Ladder: the tier chart, then the table of methods with their assumptions.

**Narration.**
> Not every claim can be checked, and the checkable ones are not random: vague guidance came true 73% of the time, specific
> guidance 89%. Of the claims we could score, 87% came true, but counting the ones nobody can check, the honest answer is a
> range, from 54.5% to 92.0%.

## Recording notes
- The numbers on screen change with the weekly data run; say only the narration's numbers (they are the development set's).
- On a phone (optional cutaway, 3 s): the same page on a phone held to the camera, after scanning `docs/showcase/qr.png`.
