# frontend

**Status: M2-07.3 (owner emilyyyliuu).** One static page (`index.html`, plain HTML and JS, no libraries) behind nginx on port 3000. It calls the API through `/api/` and shows, for one sample company at a time:
- the counts first: propositions, scored, and by status (fulfilled, not fulfilled, withdrawn, indeterminate, not scored); a note when fewer than 5 claims are scored. There is **no single company score**, and the peer base rate is shown as "not available yet" (M3);
- the ledger: claims by the date they were made, colored green (fulfilled), red (not fulfilled), grey (indeterminate / not scored); filters for metric family, horizon and "scored claims only";
- the claim detail: the source sentence with a link to the filing on sec.gov, the claim as extracted, the verdict with its reason, the **actual** (first-reported XBRL value, when and in which filing) and the **baseline estimates** of M2-09 in separate boxes (always fulfilled, development base rate, guidance midpoint, prior surprise, each with its note). Claims without a baseline row say why (held-out period, before 2018, no row); nothing is filled in with a guess. When the API serves the M3-04 predictions (contract 1.1.0, `prediction.model`), a **model estimate** box shows the median of the realized value, its 80% interval, the date it was made as of and which fit made it, or why there is none (withheld for held-out claims with a verdict); in label-store mode it replaces the empty baseline box;
- loading, empty and error states; a header that says "Sample data"; the footer: sample data, not investment advice, a miss is not an accusation of bad faith, that the claims were extracted by an LLM and not checked by a person (the figures are counts, not accuracy; ADR-0010 rejected), and the code and data versions from `/api/version`. The long banners were removed on 2026-10-18 to declutter the page; the required wording stays once, in the footer (AGENTS.md section 5).

Text that comes from the data is written with `textContent`, never as HTML. React comes in M4-06. There is no Python here, so no `pyproject.toml`, no `uv.lock` and no unit test.

Files:
- `index.html`: the page.
- `nginx.conf.template` listens on port 3000, serves the page and proxies `/api/` to `${API_UPSTREAM}/` (same origin, so no CORS). The nginx
  image renders it at start. `API_UPSTREAM` defaults to `http://api:9000` (the compose api, set in the Dockerfile); set it to the Cloud Run
  URL to serve the page against the deployed API (M3-05.6).
- `05-data-version.sh` prints the container's `DATA_VERSION` line at start-up, like the other containers.

- Run: `make run` (frontend on `localhost:3000`; it waits for the API to be healthy).
- Run against Cloud Run (M3-05.6): `docker build -f src/frontend/Dockerfile -t claimledger-frontend:dev .` from the repo root, then
  `docker run --rm -e API_UPSTREAM=https://claimledger-api-y4o5dixf6a-uc.a.run.app -p 3000:3000 claimledger-frontend:dev`. Checked on
  2026-11-06: `python3 scripts/smoke_cloudrun.py http://localhost:3000/api` 13 requests, 0 failed, and the page loads the companies, the
  ledger, a claim detail and the footer versions from Cloud Run (`docs/evidence/ms3/frontend_cloudrun.txt`). The page still calls the
  M2-07 paths (`/api/companies`, ...), which the API keeps as hidden aliases of `/v1`; moving it to `/v1` belongs to M4-06.
- Data label (M3-05.2, 2026-11-07): the header label and the first footer line come from the API. The label shows "Sample data" when the
  API's `notice` starts with it, else the number of companies served. The footer shows the API's `notice`, which carries the required
  wording. Before that both said "Sample data" whatever the API served. The company list is sorted by ticker. Checked with the frontend
  image against the label-store API image on localhost: the smoke test through `localhost:3001/api` gave 11 requests, 0 failed. The
  page showed "339 companies", the label store's notice, and AAPL with 274 propositions (17 scored: 15 fulfilled, 2 not fulfilled).
- Checked on 2026-10-18: `make run` (sample profile, Docker Desktop 29.8.0, Apple silicon / linux-aarch64, commit `bed1f9d`) built the four images and started the stack; `docker compose ps` shows api and frontend healthy, `curl localhost:9000/health` and `curl localhost:3000/api/health` return ok, `localhost:3000/` returns 200, and through nginx the API returns the same counts as the local run (AAPL 296 propositions, 17 scored). Not yet checked in a container: the M2-09 predictions (the file does not exist yet), a clean-machine build, and an amd64 build.
