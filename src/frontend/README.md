# frontend

**Status: M4-06 (owner emilyyyliuu), first part.** The React application (TypeScript, Vite) that replaced the MS2 static page
(M2-07.3) on 2026-11-29. It runs in its own container on port 3000 and calls the API on its own origin through `/api/` (nginx proxy),
on contract 1.3.0 (`docs/api/openapi.yaml`, `/v1` paths).

Screens in this version (the five of `docs/design/wireframes/`; the rest follow in later M4-06 PRs):

| Route | Screen | Shows |
|---|---|---|
| `/` | Home | a headline, a company search, the ledger's size (companies, claims, open claims) and a card per screen; the logo links here |
| `/companies` | | opens the default company (AAPL when served, else the first by ticker) |
| `/companies/:cik` | 1 Company ledger | a **company card** (ticker, name, CIK, filings; how many claims and how many scored, summed over the ledger rows; no company-wide outcome totals, which would read as one company score) with a **search box** that narrows the company list; **track record**: one card per metric family x horizon with scored claims, the company's fulfilled rate (n, 95% Wilson interval) next to the **peer base rate**, and a dot-and-whisker chart of both on one 0-100% axis; "fewer than 5 scored: says little" under small n; groups with no scored claims folded into one list; never one company score. **Claims** newest first, by year, coloured by verdict (green fulfilled, red not fulfilled, purple withdrawn, gold "open · not yet reported" for an open claim, i.e. `indeterminate` with reason `not_yet_reported` (ADR-0012), grey indeterminate for any other reason or not scored; the claim page's verdict tag uses the same label), filters for metric family, horizon and scored only, counts by status; each claim links to its detail |
| `/claims/:id` | 2 Claim detail | a **verdict banner** (claim date and form, company, metric, period, the guidance, the verdict and its reason); a **guidance vs outcome chart**: the guided range as a band, the first-reported figure as a diamond (green only when fulfilled, red when not fulfilled, grey for any other verdict) and the model's interval as a bar, on one number line in the claim's unit (only when the units agree); the source sentence and a link to the filing on sec.gov next to the claim as extracted; the **reported** figure and the **model estimate** in separate boxes (or why it is withheld or not available); for live claims the probabilities the guidance is met (family model or its base rate with n and interval, weekly estimate, analyst and combined models) when the API serves them; **probability over time** (contract 1.5.0, ADR-0051 as amended on 2026-12-15): two labelled series on one 0-100% axis, the **replay** (`dynamic.history`, a grey line: the current model's weekly probability from the filings public at each date, recomputed by every weekly run and not shown at the time; broken where the model horizon changes, the claim-date point open) and the **published** points (gold dots: `dynamic.published`, then the current point, as each weekly run showed them), with a legend, the issue date and, once resolved, the verdict and its date marked, a hover readout of both and a table of each; since contract 1.6.0 (ADR-0052) dashed lines with labels above the plot for what the company filed since the claim date (`dynamic.events`: its 10-Q / 10-K reports as "Q1 report" and later statements of the same guidance as "guidance reaffirmed" or "updated"; a day's events share one line; labels that would overlap are left out), named in the hover readout ("Filed since the previous point") and in a table with links to the filings, and a caption that says they mark when something was filed, not what moved the probability, and that a report without an extracted claim is not marked; a single published value with no replay is shown as a number, a held-out claim says the prediction is withheld and shows none, a claim without weekly values gives its issue and verdict dates; claim id and resolver version |
| `/live` | 3 Live claim | a full-screen introduction (skipped by a `?claim=` link), then two modes: **pick an open claim** (`GET /v1/claims?state=open`, searchable by ticker, company or metric from two characters) or **type a claim** (company, metric family, target period `FY2026` or `FY2026Q4`, an amount in $ billion or growth in percent, a range or a bound; checked before sending). `POST /v1/predict` answers: the probability that the guidance is met with its 95% interval, n and date; in plain words what it is based on (today the family's development base rate, the same for every claim of the family); the model's value interval against the guidance on the number line when the API serves one, or why not; the weekly, analyst and combined probabilities when served; `withheld` / `insufficient_support` with the reason; a link to the claim's page for served claims. `/live?claim=<id>` opens with that claim answered (the claim page of an open claim links here); `/live?mode=typed` opens the form |
| `/calibration` | 4 Calibration | per metric family (development folds; the held-out test is reported once, separately): a table of the served value's mean absolute error by fold year next to the baselines (B3 guidance midpoint, B4 prior surprise; the lowest bold) and how often its 80% interval held ("far from 80%" when off by more than 10 points); a **reliability diagram** (predicted probability against the share that came true, dot size ~ n, the diagonal for perfect calibration) and a table of Brier score, the difference with the base rate with its 95% interval, and calibration error, for each probability source at the chosen horizon (`GET /v1/calibration`) |
| `/ladder` | 5 Resolvability ladder | per metric family: the fulfilment rate by tier on the one directional predicate (chart and cards with k of n, interval, share scored); the share of statements that cannot be proved wrong (tier 0) with its definition; **naive next to the selection-corrected estimates and the bounds**, each with its assumption, or "not available yet" with the API's reason; rates by verdict source (`GET /v1/ladder`) |
| anything else | 404 | a page-not-found message with a link back |

Every data view has a loading state (spinner, `role="status"`), an empty state with a reason, and an error state (`role="alert"`) with
the API's message, its request id and a "Try again" button; when the API is down the nginx proxy answers 502 and the page says "The
API is not reachable." The footer shows the API's `notice` (data scope and the required wording), "Not investment advice. A miss is not
an accusation of bad faith.", that the claims were extracted by an LLM and not checked by a person, and the code, data, model and
contract versions from `/v1/version`. **Explanation panel** (M4-06.10) on Claim detail and Live claim when the claim has one
(`GET /v1/claims/{id}/explanation`): the text, a label for a template explanation, the probability and date, the company's and the other
companies' track record with n and interval, the drivers, the cited sentences linked to their filings, the caveats and the notice;
"No explanation: <reason>" when the API has none. On Live claim the headline probability is the weekly model's when the API marks it
`shown` (contract 1.2.0), with the base rate beside it for reference. Every precomputed table shows the API's `status`: an
`unavailable` table shows its reason and no number. Text from the data is rendered by React (never as HTML). Charts are inline SVG (no chart
library) with a text summary as their accessible name. The layout is fluid down to phone width (desktop is the target; checked at
520 px, `docs/evidence/ms4/m4-06_narrow.png`). Font: Inter, bundled with the app (`@fontsource/inter`; no request to a font CDN), falling back to the system font. The "Sample
data" label in the header comes from the `profile=` field of the API's data version line.

## Files
- `package.json`, `package-lock.json`: React 18, React Router 6; dev: Vite 5, TypeScript 5.6, ESLint 9 (typescript-eslint, react-hooks),
  Vitest 2 with Testing Library and jsdom.
- `src/api/types.ts`: types of the fields the page reads, written from `docs/api/openapi.yaml` 1.3.0 (plus `dynamic.published` of 1.5.0 and
  `dynamic.events` of 1.6.0, optional so the page also works against an older API, and `verdict.resolved_at` of 1.4.0); `src/api/client.ts`: the calls
  (`API_BASE` is `/api`, or `VITE_API_BASE` at build time) and `ApiError` (message, status, request id); `src/api/useApi.ts`: load,
  abort, retry.
- `src/pages/`: `LedgerPage.tsx` (screen 1 and `/`), `ClaimPage.tsx` (screen 2), `NotFound.tsx`; `src/components/`: layout and footer,
  loading / empty / error states, the verdict tag, `ProbabilityHistory.tsx` (the chart above); `src/lib/format.ts`: rates, intervals,
  amounts, guidance; `src/lib/history.ts`: the points the chart plots (published and replayed).
- Tests next to the code (`*.test.ts(x)`), fixtures and a fake `fetch` in `src/test/`.
- `Dockerfile`: multi-stage, `node:22-alpine` runs `npm ci` and `npm run build`, `nginx:1.27-alpine` serves `dist/` on port 3000.
  `nginx.conf.template` proxies `/api/` to `${API_UPSTREAM}/` (default `http://api:9000`, the compose api) and falls back to
  `index.html` for client routes; `05-data-version.sh` prints the container's `DATA_VERSION` line at start.

## Commands (in `src/frontend/`)
```bash
npm ci
npm run lint        # ESLint, no warnings allowed (the CI `eslint` job)
npm test            # Vitest
npm run build       # tsc + vite build into dist/
npm run dev         # http://localhost:3000, /api proxied to http://localhost:9000 (API_UPSTREAM to change it)
```
- The whole stack: `make run` from the repository root (frontend on `localhost:3000`, after the API is healthy).
- Against Cloud Run: `docker build -f src/frontend/Dockerfile -t claimledger-frontend:dev .` from the repository root, then
  `docker run --rm -e API_UPSTREAM=https://claimledger-api-y4o5dixf6a-uc.a.run.app -p 3000:3000 claimledger-frontend:dev`.

## Phones (M5-06.3, 2026-12-10)
Every screen fits a 375 px phone: under 40rem the header drops the tagline and its links scroll sideways, the grids become one
column, wide tables scroll inside their card (`.table-wrap`), and the claim page's number line hides its labels and writes the same values
as a line of text under it. Checked with Chrome at a 375 px phone viewport against the deployed API
(`docs/evidence/ms5/showcase_phone/`); not yet on real phones. The claim page also shows the tier and "How the verdict was checked"
(source, evidence, date, the direction test; contract 1.4.0).
