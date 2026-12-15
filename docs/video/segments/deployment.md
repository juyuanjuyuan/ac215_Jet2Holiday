# Video segment: deployment, deploy on merge, scaling (juyuanjuyuan)

Draft of 2026-12-11 for the MS5 video (M5-07.1, script owner paranxia919). It covers the part juyuanjuyuan built (M5-01, GKE) and
fills the slots the plan gives it: "CI/CD on GKE" in the architecture section (1:00-2:30) and "a glimpse of the CI/CD run and the
scaling demo" at the end of the live demo (2:30-5:00). Optional part D fits "challenges and solutions" (5:00-6:00).

Length at 150 words a minute: A 55 words (22 s), B 61 (24 s), C 57 (23 s), so about 70 s for A-C; D 39 words (16 s). To save
time, cut D first, then the shot marked *(cut first)*.

Numbers spoken: only rows of `docs/report/numbers.md` (G1-G4) and the 24 workers named in G1's label. Checked on the narration
lines alone (`grep '^> '` of this file into a scratch file, then `python3 scripts/check_numbers.py <that file> --allow 24`: every
number is in the table; without `--allow 24` the 24 is the only number it reports).

## A. Where it runs (architecture section, about 20 s)

**Screen.** The browser on https://8-233-109-244.sslip.io with the address bar visible (2 s), then a terminal running
`deploy/gke/gke.sh status`: the two Deployments `api` and `frontend`, their pods `Running`, the certificate `Active`
(example output: `docs/evidence/ms5/gke/status_bf078c9fbe34.txt`).

**Narration.**
> Everything you see runs on Google Kubernetes Engine, at one public HTTPS address. Two services sit behind a Google load
> balancer: the React app and our API. The data, every claim, verdict and prediction, ships as its own versioned image, so we can
> release new data without touching the code, and roll back either one.

## B. Deploy on merge (end of the live demo, about 20 s)

**Screen.** GitHub: a merged pull request, then Actions, workflow `deploy`, the run
[48649199277](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48649199277) (merge of #300): the step list with build,
push, apply and smoke green. Then the browser on https://8-233-109-244.sslip.io/v1/version, with `code_commit` highlighted: the same
commit as the run (`bf078c9f...`, or whichever commit is live on the day: take the newest run in the Actions list).

**Narration.**
> Releases are automatic. When a pull request merges into main, GitHub Actions signs in to Google Cloud without a stored key,
> builds both images tagged with the commit, applies them to the cluster, and smoke-tests the public site. If the apply or the smoke
> test fails, the workflow rolls the cluster back. The version endpoint names the commit that is live.

## C. Scaling (end of the live demo, about 25 s)

**Screen.** `docs/evidence/ms5/scaling/20261208/scaling.png` full screen. Optional *(cut first)*: before it, 3 s of a terminal
typing `kubectl -n claimledger scale deployment/api --replicas=4`.

**Narration.**
> To test scaling, we sent a steady load of 24 simulated users to the public site and scaled the API from one running copy to
> four, then back to one. With four copies, the median response time fell from 667 to 161 milliseconds, and it rose again when we
> scaled back down. Of 24,265 requests, 6 failed.

## D. Optional: one challenge (challenges section, about 16 s)

**Screen.** `docs/evidence/ms5/scaling/20261208_run1_oom/scaling.png` next to `20261208/scaling.png`.

**Narration.**
> Our first scaling run did not scale: new copies ran out of memory while they loaded the data. We gave each copy more memory and
> made it load the data before it takes traffic, and the second run scaled.

## Recording notes

- Screen at 1920x1080 or at least 1280x720 (the course limit), browser zoom so the text is readable on a laptop.
- Do not show: `gcloud auth list` or any screen with the Google account, the billing console, `.env` or any key.
- The live URL works until the GKE teardown after the course grades are final. `gke.sh status` needs `gcloud auth login` and the
  cluster credentials (`deploy/gke/gke.sh credentials`).

## What the segment does not claim

- A rollback has never run on `main`: no deploy has failed (`docs/evidence/ms5/cicd/README.md`, "Not shown"). B says what the
  workflow does on a failure, not that we showed it.
- Autoscaling (HPA) is not built (M5-01.7 cut on 2026-12-11); C is manual scaling, as C5.1 asks.
- Not in `numbers.md`, so not spoken: requests per second (24.3 and 76.1), the 35 s scale-up, about 3 minutes per deploy, 0 errors
  in 6,662 requests during the rollout test. Ask the `numbers.md` owner (longtimenos) for rows first if the script needs them.
