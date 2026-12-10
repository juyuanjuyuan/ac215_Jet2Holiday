#!/bin/zsh
# Waits until 00:01 UTC (so run1 and the idempotency rerun share one snapshot date), then starts the full ingest.
cd /Users/juyuan/Desktop/AC215/ac215_Jet2Holidy || exit 1
LOG=${1:-ingest_outputs/full/run1.log}
[ -n "$SEC_USER_AGENT" ] || { echo "set SEC_USER_AGENT (ADR-0017 B2)" > "$LOG"; exit 1; }
until [ "$(date -u +%H%M)" = "0001" ]; do sleep 5; done
pgrep -f ingest_edgar.py >/dev/null && { echo "ingest already running, refusing to start" > "$LOG"; exit 1; }
export PYTHONUNBUFFERED=1
exec caffeinate -i uv run --project src/ingest python src/ingest/ingest_edgar.py --bucket claimledger --prefix raw/ --universe-csv data/universe/universe_ingest.csv --start 2016-01-01 --user-agent "$SEC_USER_AGENT" > "$LOG" 2>&1
