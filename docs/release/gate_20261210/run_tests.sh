#!/bin/bash
# Release gate B: every stage's pytest suite in its own fresh locked uv environment (same commands as ci.yml), then the frontend.
cd "$(dirname "$0")/repo-tests" || exit 1
out=../tests.log
: > "$out"
PYTEST_COV_VERSION=$(grep -m1 -o 'PYTEST_COV_VERSION: *"*[0-9.]*' .github/workflows/ci.yml | grep -o '[0-9.]*$')
echo "pytest-cov $PYTEST_COV_VERSION" >> "$out"
while read -r stage project cov gate; do
  if [ "$project" = "-" ]; then
    run=(uv run --no-project --with pytest --with pyyaml --with "pytest-cov==$PYTEST_COV_VERSION")
  else
    run=(uv run --project "$project" --frozen --with "pytest-cov==$PYTEST_COV_VERSION")
  fi
  g=()
  if [ "$gate" != "-" ]; then g=(--cov-fail-under="$gate"); fi
  echo "=== $stage $(date +%H:%M:%S)" >> "$out"
  "${run[@]}" python -m pytest "tests/$stage" -q -rs -p no:cacheprovider --cov="$cov" --cov-report=term "${g[@]}" > "../test_$stage.log" 2>&1
  echo "exit $?" >> "$out"
  grep -E '^(TOTAL|FAIL Required|Required test coverage)|passed|failed|error' "../test_$stage.log" | tail -3 >> "$out"
done <<'EOF'
api src/api src/api 70
audit src/audit src/audit -
eval src/eval src/eval 70
explain src/explain src/explain -
extract src/extract src/extract -
ingest src/ingest src/ingest -
predict src/predict src/predict 70
process src/process src/process -
resolve src/resolve src/resolve 70
selection src/selection src/selection 70
vertex deploy/vertex/pipeline deploy/vertex/pipeline -
scripts - scripts -
EOF
echo "=== frontend $(date +%H:%M:%S)" >> "$out"
(cd src/frontend && npm ci && npm run lint && npm test && npm run build) > ../test_frontend.log 2>&1
echo "exit $?" >> "$out"
grep -E 'Tests +[0-9]|built in|problems' ../test_frontend.log | tail -3 >> "$out"
echo "=== ruff $(date +%H:%M:%S)" >> "$out"
uvx ruff check . >> "$out" 2>&1
echo "exit $?" >> "$out"
echo "=== done $(date +%H:%M:%S)" >> "$out"
