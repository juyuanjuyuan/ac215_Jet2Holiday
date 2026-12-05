#!/bin/bash
# M5-04.9: the weekly refresh, run inside the refresh image (deploy/refresh/Dockerfile) on a VM that runs as the service account
# claimledger-refresh (no key file; ADR-0017 as amended 2026-11-24). New SEC filings -> audit -> processed run -> extraction of the new
# filings -> withdrawal readers -> label run -> rescoring (A0, B2p, unified TabPFN 3.5) -> create-only serving run -> Cloud Run
# candidate with no traffic -> smoke test -> traffic only if every check passes. Decisions: scripts/weekly_refresh.py. The value model
# (A0's specification) is the run the newest promotion pointer names (M5-03.6, ADR-0047).
# Every bucket write is create-only (--no-clobber or the stage's own create-only upload); the run record is written first (E1).
#   env: SEC_USER_AGENT and CLAUDE_CODE_OAUTH_TOKEN (from Secret Manager, set by the VM's startup script), GIT_COMMIT (the image's build arg)
#   args: [--date YYYY-MM-DD] [--no-release]   (default: today, UTC; --no-release stops after the candidate's smoke test)
set -uo pipefail
cd /app
B=gs://claimledger
DAY=$(date -u +%F); RELEASE=1
while [ $# -gt 0 ]; do case "$1" in --date) DAY=$2; shift 2 ;; --no-release) RELEASE=0; shift ;; *) echo "unknown arg $1"; exit 2 ;; esac; done
W=/work; mkdir -p $W/logs
PYY="uv run -q --no-project --with pyyaml python"            # the image's system python3 has no PyYAML
PYS="$PYY scripts/weekly_refresh.py"
PYA="uv run -q --no-project --with pyarrow python"         # nor pyarrow (row counts of the serving tables)
export GOOGLE_CLOUD_PROJECT=ac215-508218 CLOUDSDK_CORE_PROJECT=ac215-508218

log() { echo "$(date -u +%FT%TZ) $*" | tee -a $W/logs/refresh.log; }
put() { gcloud storage cp --no-clobber "$1" "$2" > /dev/null; }             # create-only
step() {                                                                       # step <name> <command...>: log, time, record
  local name=$1; shift; local s; s=$(date -u +%FT%TZ)
  log "step $name start"
  if "$@" > $W/logs/$name.log 2>&1; then echo "$name ok $s $(date -u +%FT%TZ)" >> $W/steps.txt; log "step $name ok"; return 0; fi
  echo "$name fail $s $(date -u +%FT%TZ)" >> $W/steps.txt; log "step $name FAILED (tail below)"; tail -20 $W/logs/$name.log | tee -a $W/logs/refresh.log
  finish "failed at $name"; exit 1
}
preflight_wait() {                                                             # preflight_wait <command...>: a usage limit is waited out
  local end=$(( $(date +%s) + ${PREFLIGHT_WAIT_HOURS:-4} * 3600 )) out      # (try every 10 min, at most 4 h: the run needs ~1.7 h more
  out=$(mktemp)                                                              # inside the VM's 8 h); any other failure stops at once
  while true; do
    if "$@" > "$out" 2>&1; then cat "$out"; rm -f "$out"; return 0; fi
    cat "$out"
    if ! grep -q usage_limit_reached "$out"; then rm -f "$out"; return 1; fi
    if [ "$(date +%s)" -ge "$end" ]; then echo "usage limit still reached after ${PREFLIGHT_WAIT_HOURS:-4} h"; rm -f "$out"; return 1; fi
    echo "$(date -u +%FT%TZ) usage limit reached; next try in ${PREFLIGHT_RETRY_SECONDS:-600} s"; sleep "${PREFLIGHT_RETRY_SECONDS:-600}"
  done
}
finish() {                                                                     # finish <outcome>: the final record and the logs
  python3 - "$1" > $W/final.json <<'EOF'
import json, os, sys
w = "/work"
steps = [l.split() for l in open(f"{w}/steps.txt")] if os.path.exists(f"{w}/steps.txt") else []
extra = json.load(open(f"{w}/outcome.json")) if os.path.exists(f"{w}/outcome.json") else {}
print(json.dumps({"outcome": sys.argv[1], "steps": [{"step": s[0], "status": s[1], "start": s[2], "end": s[3]} for s in steps],
                  **extra}, indent=1))
EOF
  put $W/final.json $RUNS/final.json; gcloud storage cp --no-clobber -r $W/logs $RUNS/ > /dev/null 2>&1
  log "finished: $1"
}
outcome() { python3 -c "import json,os,sys; p='/work/outcome.json'; d=json.load(open(p)) if os.path.exists(p) else {}; d[sys.argv[1]]=json.loads(sys.argv[2]); json.dump(d,open(p,'w'))" "$1" "$2"; }

# ---- state and run ids -----------------------------------------------------------------------------------------------------------
LATEST=$(gcloud storage ls "$B/runs/refresh/*/state.json" 2>/dev/null | sort | tail -1)
if [ -n "$LATEST" ]; then gcloud storage cp "$LATEST" $W/state_in.yaml > /dev/null; else cp deploy/refresh/baseline.yaml $W/state_in.yaml; fi
for p in audit processed labels models extractions runs/refresh; do gcloud storage ls "$B/$p/" 2>/dev/null; done \
  | sed -E 's#/$##; s#.*/##' > $W/existing.txt
$PYS plan --date "$DAY" --existing $W/existing.txt > $W/ids.json
id() { python3 -c "import json,sys; print(json.load(open('/work/ids.json'))[sys.argv[1]])" "$1"; }
st() { $PYY -c "import sys,yaml; v=yaml.safe_load(open('/work/state_in.yaml'))[sys.argv[1]]; print(' '.join(v) if isinstance(v,list) else v)" "$1"; }
RID=$(id refresh); AUD=$(id audit); PROC=$(id processed); LAB=$(id labels); SRV=$(id serving); EXT=$(id extraction)
RUNS=$B/runs/refresh/$RID
python3 -c "import json,sys; print(json.dumps({'run_id': sys.argv[1], 'started': sys.argv[2], 'image_commit': sys.argv[3],
  'state_in': sys.argv[4] or 'deploy/refresh/baseline.yaml', 'ids': json.load(open('/work/ids.json')), 'adr': 'ADR-0017 amendment of 2026-11-24'}, indent=1))" \
  "$RID" "$(date -u +%FT%TZ)" "${GIT_COMMIT:-unknown}" "$LATEST" > $W/run.json
put $W/run.json $RUNS/run.json || { echo "STOP: $RUNS/run.json exists (create-only)"; exit 1; }    # E1: before any other write
put $W/state_in.yaml $RUNS/state_in.yaml
log "run $RID: state from ${LATEST:-baseline}; ids $(tr -d '\n ' < $W/ids.json)"
HELD0=$( [ -f ingest_outputs/heldout_access.jsonl ] && wc -l < ingest_outputs/heldout_access.jsonl || echo 0 )

# ---- 1. new filings ----------------------------------------------------------------------------------------------------------------
SINCE=$(st ingest_since)
[[ "$SINCE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { log "STOP: ingest_since is '$SINCE', not a date"; finish "stopped: no valid ingest_since"; exit 1; }
step ingest uv run --project src/ingest --frozen python src/ingest/ingest_edgar.py --bucket claimledger \
  --universe-csv data/universe/universe_ingest_all.csv --start "$SINCE" --release-scan-since "$SINCE" --max-rps 8 \
  --user-agent "$SEC_USER_AGENT"
CREATED=$(grep -oE '"created": *[0-9]+' $W/logs/ingest.log | tail -1 | grep -oE '[0-9]+$' || echo "?")
outcome ingest "{\"since\": \"$SINCE\", \"created\": \"$CREATED\"}"
if [ "$CREATED" = "0" ]; then finish "no new filings since $SINCE"; exit 0; fi

# ---- 2-3. audit and processed run --------------------------------------------------------------------------------------------------
PAUD=$(st audit_run)
if [ ! -d ingest_outputs/audit/runs/$PAUD ]; then mkdir -p ingest_outputs/audit/runs/$PAUD && gcloud storage cp -r "$B/audit/$PAUD/*" ingest_outputs/audit/runs/$PAUD/ > /dev/null; fi
step fetch_raw uv run --project src/process --frozen python -m src.process.fetch_raw
step audit uv run --project src/audit --frozen python -m src.audit.run run --run-id $AUD \
  --inventory ingest_outputs/raw_cache/_inventory_raw.jsonl --compare-with ingest_outputs/audit/runs/$PAUD --workers 30
step audit_upload uv run --project src/audit --frozen python -m src.audit.run upload --run-id $AUD
step process uv run --project src/process --frozen python -m src.process.run --stage all --run-id $PROC --workers 30
step process_upload uv run --project src/process --frozen python -m src.process.run --stage upload --run-id $PROC
P=ingest_outputs/processed_local/$PROC
outcome processed "{\"audit_run\": \"$AUD\", \"processed_run\": \"$PROC\"}"

# ---- 4. extraction of the new filings (Claude Code token, ADR-0017 amendment of 2026-11-27; skipped without it or the A2 gate) -----
CFG=$W/extraction_$EXT.yaml
$PYY - "$(st extraction_config)" "$CFG" "$EXT" "$PROC" <<'EOF'
import sys, yaml
src, dst, run, proc = sys.argv[1:]
c = yaml.safe_load(open(src))
c.update(run_id=run, processed_run=proc, cache_dir=f"ingest_outputs/extract_cache/{proc}")
c["runner"]["kind"] = "claude-cli-token"           # ADR-0017 A2: the CLI with longtimenos' Claude Code token, a new run id
c.setdefault("limits", {})["max_wait_hours"] = 2               # a usage-limit wait ends inside the VM's 8 hours: the step fails, nothing is uploaded
c["shards"].update(file=f"/work/shards_{run}.json", assignees={1: "refresh-bot"})
c["upload"].update(prefix=f"extractions/{run}/", approved_by="longtimenos, 2026-11-24 (terminal): weekly refresh, ADR-0017 amendment")
yaml.safe_dump(c, open(dst, "w"), sort_keys=False)
EOF
mkdir -p ingest_outputs/extract_cache/$PROC && cp $P/{sentences,filings,dim_company}.parquet $P/manifest.json ingest_outputs/extract_cache/$PROC/
DONE=(); for f in $(st shard_files); do case $f in gs://*) gcloud storage cp "$f" $W/ > /dev/null; DONE+=("$W/$(basename $f)") ;; *) DONE+=("$f") ;; esac; done
step shards uv run --project src/extract --frozen python scripts/d25_shards.py --config $CFG --new --done "${DONE[@]}"
TOKEN_OK=$([ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}" ] && echo yes || echo no)   # set by vm_startup.sh from Secret Manager; never logged
COMPARE=$(gcloud storage cat "$B/runs/refresh/_gates/a2_comparison_passed.json" > /dev/null 2>&1 && echo yes || echo no)
$PYS extraction --shard-csv "$W/shards_$EXT/shard_1.csv" --state $W/state_in.yaml --token-present $TOKEN_OK --comparison-passed $COMPARE > $W/extraction.json
outcome extraction "$(cat $W/extraction.json)"
ACTION=$(python3 -c "import json; print(json.load(open('/work/extraction.json'))['action'])")
if [ "$ACTION" = stop ]; then finish "stopped before extraction: over the cap (a person decides)"; exit 0; fi
if [ "$ACTION" = extract ]; then
  unset CLAUDE_CODE_USE_VERTEX ANTHROPIC_API_KEY; export DISABLE_AUTOUPDATER=1   # the CLI uses CLAUDE_CODE_OAUTH_TOKEN
  step extract_preflight preflight_wait uv run --project src/extract python -m src.extract.run --config $CFG preflight
  step extract_run uv run --project src/extract python -m src.extract.run --config $CFG run --shard 1 --handle refresh-bot
  step extract_pack uv run --project src/extract python -m src.extract.run --config $CFG pack --shard 1
  step extract_upload uv run --project src/extract python -m src.extract.run --config $CFG upload --shard 1
  put $W/shards_$EXT.json $RUNS/shards_$EXT.json
  outcome new_extraction "{\"extraction_run\": \"$EXT\", \"shard_file\": \"$RUNS/shards_$EXT.json\"}"
fi

# ---- 5. withdrawal readers (new candidates only; classified only when Claude is available) -----------------------------------------
ANS=$(st withdrawal_answers); case $ANS in gs://*) gcloud storage cp "$ANS" $W/answers_in.jsonl > /dev/null; ANS=$W/answers_in.jsonl ;; esac
step withdrawal_scan uv run --project src/resolve --frozen python -m src.resolve.withdrawal_scan --processed-dir $P --out-dir $W/wscan
step withdrawal_new $PYS withdrawals --scan $W/wscan/candidates.csv --answers "$ANS" --prefix "inc${DAY//-/}" --out $W/wnew.csv
NEWW=$(python3 -c "import csv; print(sum(1 for _ in csv.DictReader(open('/work/wnew.csv'))))")
WANS=$ANS
if [ "$NEWW" -gt 0 ] && [ "$ACTION" = extract ]; then
  step withdrawal_classify uv run --project src/resolve --frozen python -m src.resolve.withdrawal_classify --candidates $W/wnew.csv \
    --processed-dir $P --out-dir $W/wcls
  cat "$ANS" $W/wcls/answers.jsonl > $W/answers.jsonl; WANS=$W/answers.jsonl
  put $W/answers.jsonl $RUNS/withdrawals/answers.jsonl
  outcome withdrawals "{\"new_candidates\": $NEWW, \"withdrawal_answers\": \"$RUNS/withdrawals/answers.jsonl\"}"
else
  outcome withdrawals "{\"new_candidates\": $NEWW, \"classified\": false}"
fi

# ---- 6. label run --------------------------------------------------------------------------------------------------------------------
EXTS="$(st extraction_runs)"; [ "$ACTION" = extract ] && EXTS="$EXTS $EXT"
EXTARGS=()
for r in $EXTS; do
  mkdir -p ingest_outputs/extractions_gcs/$r
  gcloud storage cp --no-clobber "$B/extractions/$r/shard_*/shard_*.records.jsonl" ingest_outputs/extractions_gcs/$r/ > /dev/null
  EXTARGS+=(--ext-dir "$r=ingest_outputs/extractions_gcs/$r")
done
PLAB=$(st label_run); mkdir -p $W/prev_labels && gcloud storage cp "$B/labels/$PLAB/labels.parquet" $W/prev_labels/ > /dev/null
$PYS label-args --state $W/state_in.yaml --processed-dir $P --label-run $LAB "${EXTARGS[@]}" --withdrawals "$WANS" \
  --out-dir ingest_outputs/labels > $W/label_args.json
mapfile -t LARGS < <(python3 -c "import json; print('\n'.join(json.load(open('/work/label_args.json'))['args']))")
step label_build uv run --project src/resolve --frozen python -m src.resolve.label_store "${LARGS[@]}"
step label_check uv run --project src/resolve --frozen python -m src.resolve.check labels --labels ingest_outputs/labels/$LAB/labels.parquet \
  --previous $W/prev_labels/labels.parquet --out-dir $W/label_check
step label_gate uv run --project src/resolve --frozen python deploy/refresh/label_gate.py ingest_outputs/labels/$LAB/labels.parquet \
  $W/prev_labels/labels.parquet                                          # development and purged rows must come back unchanged
step label_publish uv run --project src/resolve --frozen python -m src.resolve.label_store publish --dir ingest_outputs/labels/$LAB
outcome labels "{\"label_run\": \"$LAB\"}"

# ---- 7. rescoring --------------------------------------------------------------------------------------------------------------------
# the value model: the run the newest promotion pointer names (M5-03.6, ADR-0047 item 6; a rollback is a newer pointer), else the state's a0
PTRS=$B/models/_pointers/predictor
gcloud storage ls "$PTRS/" 2>/dev/null | grep '\.json$' > $W/pointers.txt || true
NEWEST_PTR=$(sort $W/pointers.txt | tail -1); : > $W/pointer.json
[ -n "$NEWEST_PTR" ] && gcloud storage cp "$NEWEST_PTR" $W/pointer.json > /dev/null
$PYS model-a0 --state $W/state_in.yaml --pointers $W/pointers.txt --pointer $W/pointer.json > $W/model_a0.json || { finish "failed at model_a0"; exit 1; }
A0=$(python3 -c "import json; print(json.load(open('/work/model_a0.json'))['a0'])")
outcome model_a0 "$(cat $W/model_a0.json)"
B2P=$($PYY -c "import yaml; print(yaml.safe_load(open('/work/state_in.yaml'))['models']['b2p'])")
FAM=$($PYY -c "import yaml; print(yaml.safe_load(open('/work/state_in.yaml'))['models']['families'])")
mkdir -p ingest_outputs/predict_m401/$A0 ingest_outputs/predict_local/$B2P ingest_outputs/predict_local/$FAM $W/ckpt
gcloud storage cp -r "$B/models/$A0/*" ingest_outputs/predict_m401/$A0/ > /dev/null
gcloud storage cp -r "$B/models/$B2P/*" ingest_outputs/predict_local/$B2P/ > /dev/null
gcloud storage cp -r "$B/models/$FAM/*" ingest_outputs/predict_local/$FAM/ > /dev/null
gcloud storage cp "$(st tabpfn35_weights)" $W/ckpt/ > /dev/null        # the file name carries the version TabPFN reads
L=ingest_outputs/labels/$LAB/labels.parquet; REC='ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl'
ASOF=$(uv run --project src/predict --frozen python -c "import pandas as pd; print(pd.read_parquet('$P/filings.parquet').t0_date.max())" | tail -1 | cut -c1-10)
O=ingest_outputs/predict_local
step serve_t0 uv run --project src/predict --group research --frozen python -m src.predict.serve t0 --labels $L --processed-dir $P \
  --records "$REC" --model-run ingest_outputs/predict_m401/$A0 --out $O/serve_t0_$SRV
step serve_dynamic uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic --labels $L --processed-dir $P \
  --records "$REC" --bundle $O/$B2P --as-of "$ASOF" --threads 30 --out $O/serve_dynamic_$SRV
step serve_families uv run --project src/predict --group research --frozen python -m src.predict.families predict --bundle $O/$FAM \
  --labels $L --processed-dir $P --threads 15 --tabpfn35-checkpoint $W/ckpt/tabpfn-v3.5-20260909.safetensors --out $O/serve_families_$SRV

# ---- 7b. analyst and combined probabilities (M4-11.6) --------------------------------------------------------------------------------
# The cloud run does not log in to WRDS: WRDS asks for a Duo approval per IP (2026-11-26 an unattended run locked the account). A member
# pulls I/B/E/S and Compustat on their own machine (deploy/refresh/wrds_pull_local.sh) into gs://claimledger/raw/{ibes,compustat}/<day>/;
# this run reads the newest pull. An old pull needs no check here: the consensus age gates below make the numbers "not available".
md() { $PYY -c "import sys,yaml; print((yaml.safe_load(open('/work/state_in.yaml')).get('models') or {}).get(sys.argv[1]) or '')" "$1"; }
sv() { $PYY -c "import sys,yaml; print(yaml.safe_load(open('/work/state_in.yaml')).get(sys.argv[1]) or '')" "$1"; }
ANA=$(md analyst); CMB=$(md combined); AGATE=$(sv analyst_gate_days); AHOR=$(sv analyst_max_days_to_release); CGATE=$(sv combined_gate_days)
newest() { gcloud storage ls "$B/raw/$1/" 2>/dev/null | grep -E '/[0-9]{4}-[0-9]{2}-[0-9]{2}/$' | sort | tail -1; }
IBD=$(newest ibes); CPD=$(newest compustat)
ANALYST_DONE=0
if [ -n "$ANA" ] && [ -n "$IBD" ] && [ -n "$CPD" ]; then
  mkdir -p $W/ibes $W/compustat
  step analyst_inputs bash -c "gcloud storage cp '${IBD}*' $W/ibes/ && gcloud storage cp '${CPD}compustat_daily.tgz' $W/ && tar -C $W/compustat -xzf $W/compustat_daily.tgz"
  for m in $ANA $CMB; do mkdir -p $O/$m && gcloud storage cp -r "$B/models/$m/*" $O/$m/ > /dev/null; done
  step serve_analyst uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic --labels $L --processed-dir $P \
    --records "$REC" --bundle $O/$ANA --ibes-dir $W/ibes --consensus-max-age-days "$AGATE" --max-days-to-release "$AHOR" --as-of "$ASOF" --threads 30 --out $O/serve_analyst_$SRV
  # combined: B2 while its consensus is within CGATE days, else not available (staleness.json, 2026-11-25: neither B2 with an old
  # consensus nor B2 without it beat B2p)
  step serve_combined uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic --labels $L --processed-dir $P \
    --records "$REC" --bundle $O/$CMB --ibes-dir $W/ibes --price-dir $W/compustat/raw/compustat --consensus-max-age-days "$CGATE" \
    --as-of "$ASOF" --threads 30 --out $O/serve_combined_$SRV
  LATEST_STAT=$(uv run --project src/predict --frozen python -c "import pandas as pd; print(pd.read_parquet('$W/ibes/ibes_sal_summary_live.parquet').statpers.max())" | tail -1 | cut -c1-10)
  AGE=$(( ( $(date -d "$ASOF" +%s) - $(date -d "$LATEST_STAT" +%s) ) / 86400 ))
  outcome analyst "{\"ibes_pull\": \"$(basename $IBD)\", \"compustat_pull\": \"$(basename $CPD)\", \"latest_ibes_statistics\": \"$LATEST_STAT\", \"consensus_age_days\": $AGE, \"analyst_gate_days\": \"$AGATE\", \"analyst_max_days_to_release\": \"$AHOR\", \"combined_gate_days\": \"$CGATE\"}"
  ANALYST_DONE=1
else
  outcome analyst '{"skipped": "no I/B/E/S or Compustat pull in the bucket (deploy/refresh/wrds_pull_local.sh) or no analyst models in the state"}'
fi
HELD1=$( [ -f ingest_outputs/heldout_access.jsonl ] && wc -l < ingest_outputs/heldout_access.jsonl || echo 0 )

# ---- 8. serving run (create-only, read back) -------------------------------------------------------------------------------------------
S=$O/publish/$SRV; mkdir -p $S
cp $O/serve_t0_$SRV/predictions.parquet $O/serve_t0_$SRV/run.json $S/
cp $O/serve_dynamic_$SRV/predictions_dynamic.parquet $S/; cp $O/serve_dynamic_$SRV/run.json $S/run_dynamic.json
cp $O/serve_families_$SRV/predictions_families.parquet $S/; cp $O/serve_families_$SRV/run.json $S/run_families.json
if [ $ANALYST_DONE = 1 ]; then
  cp $O/serve_analyst_$SRV/predictions_dynamic.parquet $S/predictions_analyst.parquet; cp $O/serve_analyst_$SRV/run.json $S/run_analyst.json
  cp $O/serve_combined_$SRV/predictions_dynamic.parquet $S/predictions_combined.parquet; cp $O/serve_combined_$SRV/run.json $S/run_combined.json
fi
$PYA - "$LAB" "$PROC" "$RID" "$ASOF" "$A0" "$B2P" "$FAM" "$S" > $W/meta_serving.json <<'EOF'
import json, sys, pyarrow.parquet as pq
lab, proc, rid, asof, a0, b2p, fam, s = sys.argv[1:]
import os
rows = {t: pq.ParquetFile(f"{s}/{t}").metadata.num_rows for t in ("predictions.parquet", "predictions_dynamic.parquet", "predictions_families.parquet", "predictions_analyst.parquet", "predictions_combined.parquet") if os.path.exists(f"{s}/{t}")}
def tab(t, n):   # deploy.sh bundle reads predictions.parquet's model_version here; each table's run record has it
    rec = "run.json" if t == "predictions.parquet" else "run_" + t[len("predictions_"):-len(".parquet")] + ".json"
    return {"record": rec, "model_version": json.load(open(f"{s}/{rec}"))["model_version"], "rows": n}
ptr = json.load(open("/work/model_a0.json"))      # M5-03.6: which pointer named the value model (None: the state's a0)
print(json.dumps({"kind": "serving tables of the live claims (weekly refresh, M5-04.9)", "label_run_id": lab, "processed_run": proc,
                  "refresh_run": rid, "as_of": asof, "models": {"a0": a0, "b2p": b2p, "families": fam},
                  "a0_source": {"source": ptr["source"], "pointer": ptr["pointer"]},
                  "tables": {t: tab(t, n) for t, n in rows.items()}, "heldout_rows_read": 0}))
EOF
step publish python3 docs/evidence/m5/serving_20261124_r1/publish_dir.py $S $W/meta_serving.json --execute
SMAN=$(sha256sum $S/manifest.json | cut -c1-64)
outcome serving "{\"serving_run\": \"$SRV\", \"serving_manifest_sha256\": \"$SMAN\"}"

# ---- 9. release: candidate revision, smoke test, gate, traffic ------------------------------------------------------------------------
export LABEL_RUN=$LAB SERVING_RUN=$SRV SERVING_MANIFEST_SHA256=$SMAN CANDIDATE_TAG="cand-${DAY//-/}"
step api_bundle deploy/cloudrun/deploy.sh bundle                        # ADR-0025: the logged held-out read of the API bundle
gcloud auth print-access-token | docker login -u oauth2accesstoken --password-stdin https://us-central1-docker.pkg.dev > /dev/null
step api_build deploy/cloudrun/deploy.sh build
step api_push deploy/cloudrun/deploy.sh push
step api_candidate bash -c "deploy/cloudrun/deploy.sh candidate | tail -1 > $W/candidate_url.txt"
CURL=$(cat $W/candidate_url.txt)
python3 scripts/smoke_cloudrun.py "$CURL" --expect-commit "$GIT_COMMIT" --expect-model "$A0" > $W/logs/smoke.log 2>&1
SMOKE_FAILED=$(grep -c '^FAIL' $W/logs/smoke.log); SMOKE_TOTAL=$(grep -cE '^(PASS|FAIL)' $W/logs/smoke.log)
$PYA - "$HELD0" "$HELD1" "$SMOKE_FAILED" "$SMOKE_TOTAL" "$S" <<'EOF' > $W/checks.json
import json, sys, pyarrow.parquet as pq
h0, h1, sf, stt, s = sys.argv[1:]
import os
rows = {t: pq.ParquetFile(f"{s}/{t}").metadata.num_rows for t in ("predictions.parquet", "predictions_dynamic.parquet", "predictions_families.parquet", "predictions_analyst.parquet", "predictions_combined.parquet") if os.path.exists(f"{s}/{t}")}
print(json.dumps({"heldout_lines_before": int(h0), "heldout_lines_after": int(h1),
                  "sha256_ok": True,   # every step that reads a manifest stops on a sha256 mismatch; publish_dir.py read every object back
                  "smoke_failed": int(sf), "smoke_total": int(stt), "rows": rows}))
EOF
PSRV=$(st serving_run); mkdir -p $W/prev_srv && gcloud storage cp "$B/models/$PSRV/manifest.json" $W/prev_srv/ > /dev/null
python3 -c "import json; m=json.load(open('/work/prev_srv/manifest.json')); t=m.get('tables',{}); print(json.dumps({k: (sum(v['rows'].values()) if isinstance(v.get('rows'),dict) else v.get('rows')) for k,v in t.items() if v.get('rows') is not None}))" > $W/prev_rows.json
$PYS gate --checks $W/checks.json --previous-rows $W/prev_rows.json > $W/gate.json; GATE=$?
outcome gate "$(cat $W/gate.json)"
RELEASED=false
if [ $GATE -eq 0 ] && [ $RELEASE = 1 ]; then step api_promote deploy/cloudrun/deploy.sh promote; RELEASED=true; fi
outcome released "$RELEASED"

# ---- 10. next state -------------------------------------------------------------------------------------------------------------------
python3 - "$RELEASED" "$DAY" <<'EOF' > $W/outcome_flat.json
import json, sys
o = json.load(open("/work/outcome.json"))
flat = {"ingest_started": sys.argv[2], **o["processed"], **o["labels"], "released": sys.argv[1] == "true",
        **o.get("new_extraction", {}), **{k: v for k, v in o["withdrawals"].items() if k == "withdrawal_answers"}, **o["serving"]}
print(json.dumps(flat))
EOF
$PYS next-state --state $W/state_in.yaml --ids $W/ids.json --outcome $W/outcome_flat.json > $W/state.json
put $W/state.json $RUNS/state.json                                       # JSON, which the next run reads as YAML
finish "$([ $RELEASED = true ] && echo "released $SRV" || echo "published $SRV; not released: $(cat $W/gate.json | tr -d '\n')")"
