# M2-08.5 cold run, 2026-10-18 (emilyyyliuu)

Output of the commands, in the order they were run. Fresh clone of `main` at `73f784d6ccc1158712659b59dadf45cddf57a270`, Apple M5 (arm64), Docker Desktop 4.92.0 (engine 29.8.0). Written up in `docs/worklog/emilyyyliuu/1018.md` (entry "M2-08.5"). Not a pristine machine (uv and gcloud installed, Docker set up before); arm64 only.

| File | Step |
|---|---|
| `00-machine-and-start.txt` | machine, versions, start time |
| `01-clear-cache.txt` | `docker image rm` of the base images (they were not there), the project images, `docker builder prune -af` |
| `02-clone.txt` | `git clone`, commit hash |
| `03-setup-sections-3-4.txt` | the commands of `docs/setup.md` sections 3 and 4 as written (section 4 in a login zsh; regenerated 21:40 after a wrong first version, see the log's correction) |
| `04-make-run.txt` | `make run` with the full build log (38 s) |
| `05-checks.txt` | `docker compose ps -a`, `curl .../health`, images, commit, arch |
| `06-page.png`, `06-claim-api.txt` | the page after a scripted click on one claim (headless Chrome through a local proxy to :3000), and the API answer for that claim |
| `07-build-full-tools.txt` | optional step: `docker compose --profile full --profile tools build` (49 s, build only) |
| `08-make-down.txt` | `make down`, compose empty, ports closed |
