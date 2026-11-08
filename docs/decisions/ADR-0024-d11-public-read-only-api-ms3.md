# ADR-0024: The MS3 API stays public, unauthenticated and read-only on Cloud Run (D11, confirmed by the TF)

- Status: accepted
- Date: 2026-11-07
- Raised by: juyuanjuyuan (M3-05 owner), in `docs/worklog/juyuanjuyuan/1106.md` and `docs/worklog/juyuanjuyuan/1107.md`; D11 in the
  roadmap; M3-05 assumption 2; M3-06.1
- Decided by: the M3-05 owner juyuanjuyuan (keep the service public, 2026-11-06) and the TF (Peter), email reply recorded 2026-11-07

## Context
- C3.4 asks for a serverless deployment that is public or reachable by the teaching staff. D11 left open whether the API is public
  or IAM-protected (only granted accounts may call it). The plan's default was public read-only, subject to the TF's agreement
  (M3-05 assumption 2, M3-06.1).
- The service `claimledger-api` (Cloud Run, `us-central1`, project `ac215-508218`) has been public since its first deploy on
  2026-11-03 (`AUTH=public` in `deploy/cloudrun/deploy.sh`). It is read-only and serves only published data: SEC filings (public
  records), the resolver's verdicts and the labelled baseline predictions. It serves no personal data. `max-instances 2` caps the load
  and the cost. The cost line is D10: USD 10 until the end of the course.
- An IAM-only service would need a grant for every staff account. It would also block the MS4 frontend and the MS5 showcase for anyone
  without a grant.

## Options
1. **Public, unauthenticated, read-only (the plan's default).** No grants to manage; anyone with the URL can read. Risk: unwanted
   traffic. That is bounded by `max-instances 2` and the D10 cap.
2. IAM invoker for the teaching staff only (`AUTH=iam` plus `roles/run.invoker` per account). The staff need identity tokens to call
   it; the browser frontend and the showcase cannot use it without a proxy.
3. API key. Needs API Gateway or our own key check; a key in a public page is not a secret anyway.

## Decision
Option 1 for MS3. The owner asked the TF by email whether public, unauthenticated read-only access is acceptable or whether staff-only
IAM access is preferred. The TF answered: "Public access should be fine for MS3." The live service stays as it is (`AUTH=public`,
min 0 / max 2 instances); no redeploy is needed.

The serving stack part of D11 is not changed by this ADR. Cloud Run serves MS3 (deployed, M3-05). GKE serves MS5, because the course
requires it (C5.1, M5-01).

The answer covers MS3 only. Public read-only stays the default for the MS4 frontend and for the MS5 GKE deployment and showcase. It is
re-confirmed with the TF at the MS5 plan audit (2026-11-17, MS5 index), and the answer is added here.

## Consequences
- D11 is decided for MS3 (roadmap D11 row). M3-05.3 has no open approval. M3-05 assumption 2 holds. M3-06.1 has its authentication
  answer; the rubric, the non-Vertex fallback and the presentation slot questions are separate.
- The wording rules stay in force on a public URL. The list, ledger and detail responses carry the `notice` field, which says the data
  is not investment advice and that a miss is not an accusation of bad faith (`docs/api/openapi.yaml`, ADR-0021).
- Held-out verdicts stay out of the public API (resolved held-out claims are `withheld`, ADR-0021; AGENTS.md 6.6). That rule is about
  evaluation integrity and does not depend on who can call the API.
- If traffic or cost grows: lower `max-instances`, or stop the service and ask (D10).

## Rollback plan
If the TF or a later course page asks for staff-only access, redeploy with `AUTH=iam deploy/cloudrun/deploy.sh deploy`. Then grant
each staff account `roles/run.invoker`, using the command in `deploy/cloudrun/README.md` (Troubleshooting). That takes one redeploy
and a few minutes. The MS4 frontend would then need a server-side proxy with its own identity.
