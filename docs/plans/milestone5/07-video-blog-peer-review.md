---
title: Six-minute video, 600-800 word blog post, self and peer review forms, and the submission package
plan_id: M5-07
milestone: 5
stage: docs
status: in-progress
owner: paranxia919 (video), ewu18 (blog)
reviewers: []
internal_due: 2026-12-13
depends_on: [M5-05, M5-06]
course_reqs: [C5.5, C5.6, C5.7]
proposal_refs: []
created: 2026-10-08
updated: 2026-12-15
---

# M5-07 Video, blog and peer review

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

The video (12 of 24 points, 50%), the blog post (7.2 points, 30%) and the review forms (peer evaluation 1.2 points, 5%) are finished, accurate and consistent with the final report, and the submission package is checked by an upload test before the deadline (Tuesday 2026-12-15, 10:00 PM ET, no late submissions). Video lead: paranxia919. Blog lead: ewu18. Both start from one story outline (problem, solution, architecture, demo, challenges), shared on 12-08, so the video and the blog say the same thing.

## Requirement trace

- C5.5: 6-minute video covering the problem and proposed solution, the technical architecture and key components, a live demo, and challenges with solutions; MP4, at least 720p.
- C5.6: blog post of 600-800 words for a general audience; problem, solution, technical approach, impact; visuals where appropriate. Published on the course site AC215 Student Projects through one pull request to Harvard-IACS/AC215-Projects, open by 2026-12-15 08:00 ET and merged by 22:00 ET: a Quarto page with a 1200 x 675 JPG cover, every member as author with their agreement, and public repository and video links (Ed post #178 and https://harvard-iacs.github.io/AC215-Projects/submit.html, fetched 2026-12-15).
- C5.7: self-assessment and peer evaluation forms. Submission through the course portal: repository link, video file, blog link, forms.

## Current state (as of 2026-10-08)

- Nothing exists. The numbers come from `docs/report/numbers.md` (M5-05.7); the demo footage comes from the final application (M5-01, M5-06).
- Publishing the blog is outward-facing and public: it needs the explicit agreement of every team member and a decision about whose account publishes.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-07.1 | Video script and storyboard (paranxia919; hard limit 6:00; each member presents the part they built): 0:00-1:00 problem (a company says revenue will grow; did it?) and the solution; 1:00-2:30 architecture and key components (three layers, pipeline, model, conformal, selection bias, CI/CD on GKE); 2:30-5:00 live demo with narration (ledger, red claim and its source sentence, open claim interval, calibration, ladder, then a glimpse of the CI/CD run and the scaling demo); 5:00-6:00 challenges and solutions (timezone-mislabelled timestamps, selection bias, small samples, LLM inference cost, leakage control) and what is next. Every number from the numbers table | `docs/video/script.md` | none | done (paranxia919): the video is recorded and edited, reported finished by juyuanjuyuan on 2026-12-15; the script itself was not committed (`docs/video/segments/` holds two members' segment notes) |
| M5-07.2 | Recording: screen capture at 1920x1080 or at least 1280x720, clean desktop and browser profile, no secrets or personal accounts on screen, microphone check, one take per section; edit to the time limit; optional captions | MP4 | none | done: the recording is on Google Drive as `Claim Ledger Team Demo Video Presentation.MOV` (QuickTime); its share link, the one in the blog, opens without signing in (checked 2026-12-15 with `curl`, no cookies). Length and resolution not checked here; the MP4 for the portal is M5-07.3 |
| M5-07.3 | Format check: `ffprobe` shows H.264/AAC MP4, resolution >= 1280x720, duration <= 360 s; record the output in the Audit log; file size within the portal's limit (ask or test) | check record | none | in-progress: paranxia919 converts the recording to an H.264/AAC MP4 and checks it with `ffprobe` before the submission on 2026-12-15; not run yet, so no check record |
| M5-07.4 | Blog draft (ewu18; text only; due 12-10) in `docs/blog/claim-ledger/index.qmd`, the course site's page format (`docs/blog/README.md`): a hook a non-specialist understands; the problem; the solution in plain words (a scoreboard for corporate forecasts that checks statements against later-reported financial data); how it works without jargon (three steps, one diagram); the honest part (small samples, selection bias, what it cannot do, not investment advice); impact and what is next; links to the repository and the demo. 600-800 words by a counting script; visuals: the architecture diagram, one ledger screenshot, one calibration or ladder figure with alt text | draft + `scripts/count_words.py` or a one-line check | none | done ([`docs/worklog/ewu18/1211.md`](../../worklog/ewu18/1211.md), PR #312; 776 words, number check passes; open points for the team in its review notes) |
| M5-07.5 | Review of the draft by two people outside the team (general audience test) and by one team member for factual accuracy against the report; the number check (`scripts/check_numbers.py`) passes | review notes | none | cut 2026-12-15: the post was published (M5-07.6) before two outside readers read it and without a recorded factual check by a member; the number check passes on the published text (`python3 scripts/check_numbers.py docs/blog/claim-ledger/index.qmd`: every number is in the table) |
| M5-07.6 | Publish on the course site (AC215 Student Projects) through one pull request to Harvard-IACS/AC215-Projects, open by 12-15 08:00 ET and merged by 22:00 ET (Ed post #178), **only after every member agrees**; the published link is recorded; the post is public, so it contains no private data, no member's information beyond names they approve, and no claim beyond the report | the link | **[SIDE EFFECT]** public publication | done 2026-12-15: Harvard-IACS/AC215-Projects#47, opened by ewu18 from `docs/blog/claim-ledger/` with every checklist box ticked (all five members listed and agreed), merged by the course staff at 11:17 UTC; live at https://harvard-iacs.github.io/AC215-Projects/projects/ac215-fall-2026/claim-ledger/ (HTTP 200). The published `index.qmd` equals `docs/blog/claim-ledger/index.qmd` on `main`; 742 words of body text (798 with the title and the 7 figure captions); the repository and video links open without signing in. [Entry](../../worklog/ewu18/1215.md) |
| M5-07.7 | Self and peer review forms: each member completes the self assessment and the peer evaluation individually; a contribution aid built from `git shortlog`, plan owners and PR authorship is shared as a starting point, with the caveat that commits do not measure contribution | forms submitted | personal data stays in the forms, not in the repo | done: every member's self assessment and peer evaluation submitted (reported by juyuanjuyuan on 2026-12-15; the forms stay out of the repository) |
| M5-07.8 | Submission package and upload test on 12-13: repository link (`main`, tagged `v1.0-final`), the MP4, the blog link, the form confirmations; test the file upload path and size; submit on 12-15 by 12:00 ET; record the receipt | `docs/submission/ms5.md` (links and receipt, no personal data) | none | todo |

## Acceptance

- `ffprobe` output meets the requirement; the video plays from the file in a fresh player; a person who did not make it watched it once and found no factual error.
- The blog is 600-800 words by the script, published, readable by a general audience, with visuals, and every number is in the numbers table.
- All members submitted the forms; the submission receipt is recorded.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The portal accepts the file size we produce | ask staff or test the upload on 12-13 |
| 2 | The course site accepts the page as submitted (its check passes; staff merge it by 22:00 ET) | the course pull request's check and the staff review |
| 3 | The final numbers are ready by 12-09 | M5-05 |
| 4 | The demo footage can be captured against the public deployment without exposing credentials | rehearsal |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Voice | one narrator; several | each member presents the part they built, with one narrator for the opening and the transitions | every member is seen; the shared script keeps it consistent |
| Blog byline and course pull request | which members are named; who opens the one pull request | every member, with their agreement; the blog lead opens it from their fork | the post is public and attributable |
| Footage | live capture of the deployed app; local stack | the deployed app, with a local fallback | the course wants a live demo |

## Risks and fallbacks

- Recording slips past 12-11: the script is final on 12-10; the video uses screen capture without face cam.
- Numbers drift between report, video and blog: the numbers table and the check script are the guard.
- A reviewer reads the blog as investment advice: the disclaimer is in the text, not only in a footnote.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: video 12 points (50%), blog 7.2 (30%), peer evaluation 1.2 (5%); due Tue 2026-12-15; the blog platform is not named. Owners paranxia919 (video) and ewu18 (blog), were TBD; internal due 2026-12-13 (was 2026-12-09); title, goal, C5.6, current state, M5-07.1, .4, .6, .8, assumptions 1-3, the voice and platform decisions and the recording risk replaced in place. Index and roadmap rows synced. |
| 2026-12-11 | ewu18 (blog lead; agent session) | follow | M5-07.4 `done` (PR #312): `docs/blog/draft.md` and `scripts/count_words.py`; the draft was written from the final report without the shared story outline (not in the repository). Plan `in-progress` (was `proposed`); index and roadmap rows synced. |
| 2026-12-15 | ewu18 (blog lead; agent session) | follow | M5-07.4 visuals: two screenshots of the live app (McCormick's ledger and a claim page) added to `docs/blog/draft.md` with alt text, which restores the planned ledger screenshot (`docs/worklog/ewu18/1215.md`, `docs/evidence/ms5/blog_screenshots/`); 797 words, number check passes. Task status unchanged. |
| 2026-12-15 | ewu18 (blog lead; agent session) | modify | Platform settled by the course (Ed post #178): a pull request to Harvard-IACS/AC215-Projects, open by 12-15 08:00 ET, merged by 22:00 ET; Quarto page with a 1200 x 675 cover, all members as authors with their agreement, public repository and video links. The draft moved to `docs/blog/claim-ledger/` in that format (`docs/blog/README.md`); M5-07.6's platform question is answered, the byline and the video link remain. Task statuses unchanged. |
| 2026-12-15 | ewu18 (blog lead; agent session) | modify | Course-change sync (AGENTS.md section 9.6, raised by juyuanjuyuan in PR #330): C5.6, assumption 2 and the platform decision rewritten for the course site; the MS5 index row C5.6 and the roadmap change log updated. Statuses unchanged. |
| 2026-12-15 | juyuanjuyuan (agent session) | follow | M5-07.1, .2, .6 and .7 `done`, .5 `cut`, .3 `in-progress`, from what was checked on 2026-12-15 (the course pull request and page, the video link without sign-in, the number check; `docs/worklog/juyuanjuyuan/1215.md`, entry "MS5 close-out"). The plan stays `in-progress` (.3 and .8 open), so the index and roadmap rows are unchanged. |
