# Showcase booth kit (M5-06)

The booth on **Mon 2026-12-14**: a one-hour slot, visitors come and go, a monitor is provided, we bring everything else. Drafted
2026-12-11 by emilyyyliuu (M5-06 owner). The demo script is [`demo.md`](demo.md). Every rate on display shows its n and interval;
never a single company score; *Not investment advice. A miss is not an accusation of bad faith.*

## 1. URLs (M5-06.2)

| Use | URL | Checked 2026-12-11 |
|---|---|---|
| **Main, on the QR code** | **https://8-233-109-244.sslip.io** (GKE, `docs/deployment.md`) | page and `/api/v1/version` 200 |
| Mirror if GKE fails | the Cloud Run API through the frontend on the laptop: `docker run --rm -e API_UPSTREAM=https://claimledger-api-y4o5dixf6a-uc.a.run.app -p 3000:3000 claimledger-frontend:dev`, then http://localhost:3000 | 200; **the first request took 8.9 s (cold start): open it 10 minutes before the slot** |
| Offline | the local sample stack: `make run`, then http://localhost:3000 (5 companies, sample data; calibration and ladder show "not available") | started in 30 s; page and API 200 |

Both URLs go on the booth card. **Uptime check:** a Cloud Monitoring uptime check on the main URL is a cloud resource (M5-06.2,
side effect): to be created by juyuanjuyuan (M5-01 owner) with the team's agreement, from 12-12 to the GKE teardown (after the course grades are final). Until then, a
laptop probe every minute:
```bash
while true; do printf '%s ' "$(date +%H:%M:%S)"; curl -s -m 10 -o /dev/null -w '%{http_code} %{time_total}s\n' https://8-233-109-244.sslip.io/api/v1/version; sleep 60; done
```

## 2. QR code (M5-06.4)
- `qr.png` (the code alone) and `qr_print_a4.pdf` (A4 sheet: title, the code, the plain URL, the notice). Generated from the URL
  itself, no shortener, error correction M; decoded back to `https://8-233-109-244.sslip.io` (OpenCV) on 2026-12-11.
- **To do by a person:** print the A4 sheet twice (one on the table, one on the stand); scan it from two phones (iOS, Android) at 1 m
  and 2 m on mobile data, and note the result here. Also show `qr.png` full screen on the monitor at the start of the slot.

## 3. Roles for the hour (M5-06.7)
Four roles, rotated every 15 minutes so that every member drives the demo once; everyone answers on every part.

| Minutes | Greeter (says hello, hands the QR) | Demo driver (`demo.md`, two minutes) | Technical deep dive (ten minutes) | Floater (monitoring, photos, fallback) |
|---|---|---|---|---|
| 0-15 | paranxia919 | emilyyyliuu | juyuanjuyuan | ewu18 |
| 15-30 | longtimenos | ewu18 | emilyyyliuu | paranxia919 |
| 30-45 | emilyyyliuu | longtimenos | ewu18 | juyuanjuyuan |
| 45-60 | juyuanjuyuan | paranxia919 | longtimenos | emilyyyliuu |

The rotation is a proposal; swap freely at the rehearsal. The deep-dive person goes to their own part first (deployment juyuanjuyuan,
retraining and the final evaluation longtimenos, CI/CD ewu18, extraction and explanations paranxia919, the app and selection bias
emilyyyliuu).

### The FAQ card (print, A5)
- **Why no trust score for a company?** One number hides that the same company can be reliable on revenue and not on capex, and
  small samples look certain. Each rate is per metric and horizon, with n and an interval, next to other companies.
- **How do you handle selection bias?** Only checkable claims get a verdict, and specific claims come true more often (tier 1 73%,
  tier 3 89%). Reweighting barely moves the rate; without assumptions the rate of all revenue guidance is a range, 54.5% to 92.0%
  (`docs/experiments/ms4-selection.md`).
- **How do you avoid leakage?** A claim's features use only what was public at its EDGAR acceptance time; the test set is every claim
  issued from 2025-01-01, read once per frozen model after the protocol was committed (`src/resolve/split.py`,
  `docs/experiments/ms4-heldout.md`).
- **What can't the model do?** It does not know the future; at the claim's date its probability is no better than the base rate on
  the held-out test; it covers what the filings and XBRL say, not private information.
- **Is the explanation investment advice? Can the LLM change the number?** No and no: the explanation is written from cited,
  point-in-time sources, code checks every number and citation, and it never changes the probability.
- **Who checked the extraction?** An LLM extracted the claims with a second verifier call; automated checks, no human-audited
  accuracy figure (ADR-0016).

## 4. Kit checklist (M5-06.8)
Nothing depends on one device.

- [ ] Two laptops, each able to run the demo (browser on the main URL; Docker for the offline stack), with chargers
- [ ] Display adapters for the provided monitor (HDMI and USB-C; ask the staff which, M5-06.1)
- [ ] Power strip
- [ ] A phone hotspot (tested with the laptop)
- [ ] QR code printed twice (A4) and the FAQ card printed
- [ ] The recorded demo (the video, or a screen recording of `demo.md`'s visitor path) on both laptops, playable offline
- [ ] The offline stack built on both laptops beforehand (`make run` once, so no image pull is needed at the venue)
- [ ] The frontend image for the Cloud Run mirror built on both laptops (`docker build -f src/frontend/Dockerfile -t claimledger-frontend:dev .`)
- [ ] Browser: a clean profile, no personal accounts or notifications on screen

## 5. Fallbacks (M5-06.9)

| If | Then | Checked |
|---|---|---|
| The GKE URL fails (probe not 200 twice in a row, or the page does not load in 10 s) | switch the laptop to the Cloud Run mirror; tell visitors the QR works again shortly | mirror 200 on 2026-12-11 |
| The internet fails | the offline sample stack on the laptop (`make run`); say it is sample data | `make run` 30 s, 200 on 2026-12-11 |
| The laptop fails | the second laptop; or play the recorded demo | not yet (no recording yet) |
| Nothing runs | the recorded demo and the printed QR for visitors to try later | not yet |

**Who decides:** the floater watches the probe and the monitoring page; if the main URL fails twice in a row, the floater tells the demo
driver and switches within 30 seconds. No fixes at the booth: the code freeze holds; a cluster problem goes to juyuanjuyuan.

## 6. Monitoring at the booth (M5-06.10)
On the second laptop, open before the slot (project `ac215-508218`):
- the probe in section 1 in a terminal;
- Kubernetes Engine > Workloads (namespace `claimledger`): CPU, memory, restarts;
- Network services > Load balancing: request count, latency, 5xx;
- Logs Explorer, the API's request lines (query in `docs/deployment.md` section 10); or `deploy/gke/gke.sh errors 20` in a terminal.

## 7. Load and scaling (M5-06.5, with juyuanjuyuan)
Assume 20 visitors at once. The tool and its earlier result: `deploy/loadtest/load.py`, `docs/evidence/ms5/scaling/README.md`
(24.3 requests/s at 1 API replica, 76.1 at 4). Checked on 2026-12-12 at 20 workers against the main URL: 2,714 requests, 0 errors,
p50 612 ms, p95 2.30 s (`docs/evidence/ms5/showcase/load_20261212/README.md`). The workers send requests back to back, far more than
20 people clicking, so the replicas stay as they are for the slot (no scale-up, no extra spend). Fallback if the monitoring in
section 6 shows slow pages or `502`s: `deploy/gke/gke.sh scale 2 api` (juyuanjuyuan, signed-in `gcloud`), and back to 1 after.

## 8. Rehearsals (M5-06.11)
Two, on 12-12 and 12-13. Each: time the two-minute path (goal under 2:30), every member drives it once, switch to each fallback once,
note what failed and fix it in this file.

| Date | Who drove | Time of the 2-minute path | Fallbacks tried | What failed / fixed |
|---|---|---|---|---|
| 12-12 | | | | |
| 12-13 | | | | |

## 9. After the event (M5-06.12)
- Scale back down only if the fallback of section 7 was used (juyuanjuyuan): `deploy/gke/gke.sh scale 1 api`; the teardown (after the course grades are final) is `docs/deployment.md` section 11.
- Write down the visitors' questions and what broke, here; add real issues to the README's known gaps (M5-08).
- Remove the uptime check with the teardown list (M5-08.9).
