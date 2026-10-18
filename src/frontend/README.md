# frontend

**Status: M2-07.3 (owner emilyyyliuu).** One static page (`index.html`, plain HTML and JS, no libraries) behind nginx on port 3000. It calls the API through `/api/` and shows, for one sample company at a time:
- the counts first: propositions, scored, and by status (fulfilled, not fulfilled, withdrawn, indeterminate, not scored); a note when fewer than 5 claims are scored. There is **no single company score**, and the peer base rate is shown as "not available yet" (M3);
- the ledger: claims by the date they were made, colored green (fulfilled), red (not fulfilled), grey (indeterminate / not scored); filters for metric family, horizon and "scored claims only";
- the claim detail: the source sentence with a link to the filing on sec.gov, the claim as extracted, the verdict with its reason, the **actual** (first-reported XBRL value, when and in which filing) and the **model prediction** in separate boxes. The prediction says "not available" and why until the M2-09 file exists; nothing is filled in with a guess;
- loading, empty and error states; a header that says "Sample data"; the footer: sample data, not investment advice, a miss is not an accusation of bad faith, that the claims were extracted by an LLM and not checked by a person (the figures are counts, not accuracy; ADR-0010 rejected), and the code and data versions from `/api/version`. The long banners were removed on 2026-10-18 to declutter the page; the required wording stays once, in the footer (AGENTS.md section 5).

Text that comes from the data is written with `textContent`, never as HTML. React comes in M4-06. There is no Python here, so no `pyproject.toml`, no `uv.lock` and no unit test.

Files:
- `index.html`: the page.
- `nginx.conf` listens on port 3000, serves the page and proxies `/api/` to `http://api:9000/` (same origin, so no CORS).
- `05-data-version.sh` prints the container's `DATA_VERSION` line at start-up, like the other containers.

- Run: `make run` (frontend on `localhost:3000`; it waits for the API to be healthy).
- Checked on 2026-10-18 **without Docker**: the page against the local API on the real sample (`out/resolve_sample` from `src.resolve.run`), rendered in headless Chrome: ledger, counts and a not-fulfilled claim detail look as described above. The nginx image with this page was **not built** and `make run` was **not run** on this machine.
