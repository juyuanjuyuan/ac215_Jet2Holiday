# frontend

**Status: M2-07.3 (owner emilyyyliuu).** One static page (`index.html`, plain HTML and JS, no libraries) behind nginx on port 3000. It calls the API through `/api/` and shows, for one sample company at a time:
- the counts first: propositions, scored, and by status (fulfilled, not fulfilled, withdrawn, indeterminate, not scored); a note when fewer than 5 claims are scored. There is **no single company score**, and the peer base rate is shown as "not available yet" (M3);
- the ledger: claims by the date they were made, colored green (fulfilled), red (not fulfilled), grey (indeterminate / not scored); filters for metric family, horizon and "scored claims only";
- the claim detail: the source sentence with a link to the filing on sec.gov, the claim as extracted, the verdict with its reason, the **actual** (first-reported XBRL value, when and in which filing) and the **baseline estimates** of M2-09 in separate boxes (always fulfilled, development base rate, guidance midpoint, prior surprise, each with its note). Claims without a baseline row say why (held-out period, before 2018, no row); nothing is filled in with a guess;
- loading, empty and error states; a header that says "Sample data"; the footer: sample data, not investment advice, a miss is not an accusation of bad faith, that the claims were extracted by an LLM and not checked by a person (the figures are counts, not accuracy; ADR-0010 rejected), and the code and data versions from `/api/version`. The long banners were removed on 2026-10-18 to declutter the page; the required wording stays once, in the footer (AGENTS.md section 5).

Text that comes from the data is written with `textContent`, never as HTML. React comes in M4-06. There is no Python here, so no `pyproject.toml`, no `uv.lock` and no unit test.

Files:
- `index.html`: the page.
- `nginx.conf` listens on port 3000, serves the page and proxies `/api/` to `http://api:9000/` (same origin, so no CORS).
- `05-data-version.sh` prints the container's `DATA_VERSION` line at start-up, like the other containers.

- Run: `make run` (frontend on `localhost:3000`; it waits for the API to be healthy).
- Checked on 2026-10-18: `make run` (sample profile, Docker Desktop 29.8.0, Apple silicon / linux-aarch64, commit `bed1f9d`) built the four images and started the stack; `docker compose ps` shows api and frontend healthy, `curl localhost:9000/health` and `curl localhost:3000/api/health` return ok, `localhost:3000/` returns 200, and through nginx the API returns the same counts as the local run (AAPL 296 propositions, 17 scored). Not yet checked in a container: the M2-09 predictions (the file does not exist yet), a clean-machine build, and an amd64 build.
