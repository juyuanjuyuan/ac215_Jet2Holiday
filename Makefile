# Claim Ledger: one command for the pipeline (M2-01.5, course item C2.3).
# Needs only Docker (Compose v2) and make. Written for GNU Make 3.81 (the one macOS ships): no .ONESHELL, no $(file ...), no grouped targets.
#
#   make run        build and start the sample stack (extract replay -> resolve -> predict -> api -> frontend); api on :9000, frontend on :3000
#   make run-full   full profile (owner's Mac): ingest dry-runs + process; needs SEC_USER_AGENT, mounted gcloud credentials and the raw cache
#   make logs       all container logs (the DATA_VERSION lines are the first line of each)
#   make test       unit tests of every stage (needs uv on the host)
#   make system-test  the system test (tests/system/: HTTP and a Playwright browser) against the stack `make run` started (needs uv
#                     on the host; once: uv run --no-project --with playwright==$(PLAYWRIGHT) python -m playwright install chromium)
#   make down       stop the stack      make clean   stop it and delete out/ and .data_versions.env
#   make deploy-cloudrun   build, push and deploy the API to Cloud Run, then smoke-test it ([SIDE EFFECT]; deploy/cloudrun/README.md)
#   make rollback-cloudrun REVISION=<name>   all Cloud Run traffic to an earlier revision ([SIDE EFFECT])
#   make smoke URL=<base url>               the API smoke test (scripts/smoke_cloudrun.py), e.g. URL=http://localhost:9000

COMPOSE ?= docker compose
PLAYWRIGHT ?= 1.65.2
PROFILE ?= sample
GIT_COMMIT := $(shell git rev-parse HEAD 2>/dev/null || echo unknown)
export GIT_COMMIT
export PROFILE

.PHONY: run run-full versions ps down logs test system-test clean deploy-cloudrun rollback-cloudrun smoke train-vertex

run: versions
	mkdir -p out
	$(COMPOSE) up --build --detach --wait
	$(COMPOSE) ps
	@echo "api:      http://localhost:9000/health"
	@echo "frontend: http://localhost:3000/"

versions:
	$(COMPOSE) build versions
	$(COMPOSE) run --rm versions

run-full:
	@test -n "$$SEC_USER_AGENT" || { echo 'run-full: set SEC_USER_AGENT, e.g. "ClaimLedger AC215 you@example.edu" (SEC fair access)'; exit 2; }
	$(MAKE) versions PROFILE=full
	$(COMPOSE) --profile full build
	$(COMPOSE) --profile full run --rm ingest-edgar
	$(COMPOSE) --profile full run --rm ingest-market
	$(COMPOSE) --profile full run --rm process

ps:
	$(COMPOSE) ps

down:
	$(COMPOSE) down --remove-orphans

logs:
	$(COMPOSE) logs --no-color

test:
	uv run --project src/ingest python -m pytest tests/ingest -q -rs
	uv run --project src/process python -m pytest tests/process -q -rs
	uv run --project src/resolve python -m pytest tests/resolve -q -rs
	uv run --project src/predict python -m pytest tests/predict -q -rs
	uv run --project src/api python -m pytest tests/api -q -rs --cov=src/api --cov-report=term
	uv run --project src/extract python -m pytest tests/extract -q -rs
	uv run --project src/audit python -m pytest tests/audit -q -rs
	uv run --project src/eval python -m pytest tests/eval -q -rs
	uv run --with pytest --with pyyaml python -m pytest tests/scripts -q -rs

system-test:
	SYSTEM_STACK=1 uv run --no-project --with pytest --with playwright==$(PLAYWRIGHT) python -m pytest tests/system -q -rs

clean:
	$(COMPOSE) down --remove-orphans --volumes
	rm -rf out .data_versions.env

deploy-cloudrun:
	deploy/cloudrun/deploy.sh all

rollback-cloudrun:
	@test -n "$(REVISION)" || { echo 'usage: make rollback-cloudrun REVISION=<name>  (names: deploy/cloudrun/deploy.sh revisions)'; exit 2; }
	deploy/cloudrun/deploy.sh rollback $(REVISION)

smoke:
	@test -n "$(URL)" || { echo 'usage: make smoke URL=<base url>, e.g. URL=http://localhost:9000'; exit 2; }
	python3 scripts/smoke_cloudrun.py $(URL)

train-vertex:
	deploy/vertex/train.sh build && deploy/vertex/train.sh push && deploy/vertex/train.sh submit
