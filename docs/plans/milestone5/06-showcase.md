---
title: Showcase booth - public URL, QR code, demo script, fallbacks and rehearsals
plan_id: M5-06
milestone: 5
stage: web/mlops
status: in-progress
owner: emilyyyliuu
reviewers: []
internal_due: 2026-12-13
depends_on: [M5-01, M5-05]
course_reqs: [C5.8, C5.9]
proposal_refs: ["detailed proposal: demo script for MS3 and MS5"]
created: 2026-10-08
updated: 2026-12-06
---

# M5-06 Showcase

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

On Monday 2026-12-14, visitors can use the fully functional application at a public URL on GCP (scanned from a QR code on their own phones), a team member can walk anyone through the story in two minutes or go deep for ten, and a failure of the network, the cluster or a laptop does not end the demo.

## Requirement trace

- C5.8: 1-hour booth slot (visitors come and go; not a presentation); app fully functional and hosted on GCP or AWS with a public URL; QR code linking to the application; monitors are provided to most teams, teams arrange any other equipment. Best of Show: innovation and impact, technical complexity and robustness, clarity of presentation. The showcase carries no points of its own (course page of 2026-12-06); Best of Show is judged there.
- C5.9 (group flair, 5% of the grade): creativity, originality and a distinctive presentation of the project (M5-06.13).
- Product wording rules (AGENTS.md section 5) apply to everything on display: no single trust score, sample sizes and intervals visible, not investment advice, a miss is not an accusation of bad faith.

## Current state (as of 2026-10-08)

- No public URL beyond what M3-05 (Cloud Run) will provide; the frontend is desktop-only by MS4 decision. Visitors scanning a QR code use phones, so a minimal responsive layout for the ledger and claim detail screens is needed.
- Slot time, location, power, Wi-Fi quality and available equipment are unknown (the course page gives none).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-06.1 | Ask the course staff: slot time, location, monitor type and connector, table size, power, Wi-Fi, poster rules, setup time before the slot | logistics note in the Audit log | none | todo |
| M5-06.2 | Public URL: use the stable HTTPS address from M5-01.4 (certificate tested by 2026-12-08); keep the Cloud Run service from M3-05 as an HTTPS mirror; both URLs written on the booth card; uptime check (a simple external probe) from 12-08 | URLs + probe | **[SIDE EFFECT]** uptime check resource | doing ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): main URL https://8-233-109-244.sslip.io and the Cloud Run mirror written on the booth card and checked (200; the mirror's cold start 8.9 s); a laptop probe in `docs/showcase/booth.md`; the Cloud Monitoring uptime check is juyuanjuyuan's to create (side effect) |
| M5-06.3 | Phone-ready minimum: a responsive layout for the ledger and claim detail screens (single column, readable at 375 px); tested in the browser's device emulation and on two real phones (one iOS, one Android) on mobile data | frontend change (MS5 PR) + screenshots | none | doing ([entry](../../worklog/emilyyyliuu/1210.md), PR #299): every screen fits 375 px (header, one column, tables scroll in their card, the number line's values written out); checked with Chrome at a 375 px phone viewport against the deployed API (`docs/evidence/ms5/showcase_phone/`); the two real phones are still to do |
| M5-06.4 | QR code: generated from the final URL (not through a link shortener), printed at A4 and shown on screen, tested by scanning from two phones at 1 m and 2 m; a plain-text URL below it | `docs/showcase/qr.png` + print file | none | doing ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): `docs/showcase/qr.png` and `qr_print_a4.pdf` from the URL (no shortener), decoded back to the URL; printing and the two-phone scan at 1 m and 2 m are left |
| M5-06.5 | Load readiness: the expected simultaneous visitors (assume 20); run the load script at that level against the public URL; raise the minimum replicas for 12-13 to 12-14 (suggested 2 for the API and the frontend; the M5-01 owner runs the commands) and scale back after; record latency | evidence + note | small spend | done 2026-12-12 (juyuanjuyuan, [entry](../../worklog/juyuanjuyuan/1212.md), PR #319): one run at 20 closed-loop workers against the main URL, code `73165a3b`: 2,714 requests, 0 errors, p50 612 ms, p95 2.30 s ([evidence](../../evidence/ms5/showcase/load_20261212/README.md)). The replica raise is dropped by the M5-01 owner's call (lighter scope; this is the team's plan, not a course item): one replica served the ceiling load, so no spend; `gke.sh scale 2 api` stays the booth's fallback (`docs/showcase/booth.md` section 7) |
| M5-06.6 | Demo script: the two-minute visitor path (pick a company, open a red claim and its source sentence, open an open claim, its interval and the explanation with its cited sources (M4-10), glance at calibration and the ladder), and the ten-minute technical path (pipeline, data versions, CI/CD to GKE, scaling, the promotion gate); three guiding questions on a card for visitors who arrive alone | `docs/showcase/script.md` | none | done ([entry](../../worklog/emilyyyliuu/1210.md), PR #299): `docs/showcase/demo.md`, the two-minute visitor path (5 steps, what to click and say) and the ten-minute technical path (10 topics with the file to open); three questions for a visitor alone |
| M5-06.7 | Roles for the hour (greeter, demo driver, technical deep dive, floater) and a rotation so each member presents; every member can answer on every part (the same rule as the TF sessions); an FAQ card (why no trust score, how selection bias is handled, how leakage is avoided, what the model can't do, why the LLM explanation is not investment advice and cannot change the number) | script section | none | done ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): roles and a 15-minute rotation so every member drives the demo once; the FAQ card (six answers, numbers checked by `scripts/check_numbers.py`) in `docs/showcase/booth.md` |
| M5-06.8 | Booth kit checklist: laptop(s), chargers, power strip, display adapters (teams bring any equipment beyond the monitor), a phone hotspot, the QR code printed, a backup copy of the recorded demo on the laptop; nothing depends on one device | checklist | none | done ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): the kit checklist in `docs/showcase/booth.md` |
| M5-06.9 | Fallbacks, each tested: (a) the recorded demo plays offline; (b) the local compose stack runs on the laptop with the `sample` profile; (c) the Cloud Run mirror URL; (d) a short written outage procedure (who decides to switch, in how many seconds) | `docs/showcase/fallbacks.md` | none | doing ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): `docs/showcase/booth.md` section 5; the local sample stack (`make run`, 30 s) and the Cloud Run mirror were run on 2026-12-11; the recorded demo is not made yet |
| M5-06.10 | Monitoring at the booth: the built-in Cloud Logging and cluster / Cloud Run metrics pages open on a second screen so an outage is seen before a visitor reports it | page links | none | done ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): the monitoring pages and the probe in `docs/showcase/booth.md` section 6 |
| M5-06.11 | Rehearsals on 12-12 and 12-13 with a timed two-minute path; fix what failed | rehearsal notes | none | doing ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): the rehearsal sheet in `docs/showcase/booth.md` section 8; rehearsals 12-12 and 12-13 |
| M5-06.12 | After the event: scale down, record visitor questions, write what to put into the README's known issues, hand over the teardown list (M5-08.9) | notes | cloud changes | doing ([entry](../../worklog/emilyyyliuu/1211.md), PR #314): the after-event list in `docs/showcase/booth.md` section 9; carried out after the slot |
| M5-06.13 | Group flair (C5.9): one visual identity, the team logo and its palette, in the app (header, favicon), on the booth card and the QR print, in the video's title and end cards and in the blog's header image; agreed with the video and blog leads (M5-07) by 12-10 | assets in `docs/design/` | none | doing (juyuanjuyuan, [entry](../../worklog/juyuanjuyuan/1212.md), PR #316): logo chosen 2026-12-12 (mark 26 "bars and expectation lines", dusty blue); files, palette and usage rules in `docs/design/logo/` and `docs/design/README.md` "Logo"; the app header and favicon merged 2026-12-12 (#315). Left: the booth card and the QR print, the video's title and end cards, the blog header |

M5-06.6/.7 explain and demonstrate the single trained outcome task: a structured claim plus contemporaneous history yields a numerical financial forecast with its unit/period and uncertainty; a resolved example shows the later XBRL actual separately. State that few-shot extraction is preprocessing, human references check its quality, and the ordinary-LLM baseline's scores are compared on declared eligible rows. M5-06.9's offline fallback uses frozen extraction/baseline caches and the predictor artifact, without live provider calls (ADR-0005).

## Acceptance

- From a phone on mobile data, scanning the printed QR code opens the application and a ledger loads within a few seconds.
- The two fallbacks that do not need the cloud (recorded demo, local stack) were run offline once.
- Two rehearsals done; the two-minute path is under 2:30; every member has driven the demo once.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The venue has usable Wi-Fi, or a phone hotspot is enough for visitors' phones to reach us (visitors use their own data) and for us to reach the cluster | ask staff; test the hotspot |
| 2 | A monitor and a connector are provided | M5-06.1 |
| 3 | Visitors' phones can load the page quickly | test on two phones, 4G |
| 4 | Certificate and DNS are stable by 12-13 | the probe from 12-08 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Which URL goes on the QR code | GKE ingress HTTPS; Cloud Run HTTPS | the GKE URL if the certificate works by 12-08, else Cloud Run | whichever is more reliable wins; the course requires "GCP or AWS", not Kubernetes, for the booth |
| Mobile layout scope | ledger + claim detail only; everything | those two screens | time |
| Presenting live vs recorded | live with a recorded fallback | live | judges value robustness and clarity |

## Risks and fallbacks

- A late code change breaks the demo: freeze merges to `main` from the code freeze on 12-10 (M5-02 risk); a hotfix needs a second person and a cold check.
- An outage during the hour: the fallback procedure and the rehearsal.
- Overclaiming at the booth: the FAQ card and the app's own wording carry the limitations; no one says "predicts the stock market".

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-15 | juyuanjuyuan (owner request, agent session) | modify | Standard goal added (ADR-0008, proposed): the two-minute path shows the M4-10 explanation and the FAQ covers it. The M5-09 stretch is not demonstrated as advice. Dependencies and status unchanged. |
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: showcase Mon 2026-12-14 (was Thu 2026-12-10); the showcase carries no points of its own, and group flair (C5.9, 5%) is new. Owner emilyyyliuu (was TBD); internal due 2026-12-13 (was 2026-12-09); course_reqs add C5.9; new task M5-06.13 (group flair); dates in the goal, M5-06.2, .5, .11, assumption 4, the QR decision and the freeze risk replaced in place. Index and roadmap rows synced. |
| 2026-12-10 | emilyyyliuu (owner; agent session) | follow | `in-progress`: .6 done, .3 doing (real phones left) (PR #299). The demo script names clicks, not numbers, because the weekly data run changes them. |
| 2026-12-11 | emilyyyliuu (owner; agent session) | follow | .7, .8, .10 done; .2, .4, .9, .11, .12 doing (PR #314): what is left needs people (print and scan, the uptime check, the recording, the rehearsals, the event). |
| 2026-12-12 | juyuanjuyuan (M5-01 owner, runs the scaling commands; agent session) | modify | .5 done with a lighter scope: one load run at 20 workers instead of a before-and-after pair, and no replica raise for 12-13 to 12-14 (one replica served the ceiling load with 0 errors; the team plan is not a course item). `gke.sh scale 2 api` stays the fallback in `docs/showcase/booth.md` section 7. emilyyyliuu tagged in the PR. |
