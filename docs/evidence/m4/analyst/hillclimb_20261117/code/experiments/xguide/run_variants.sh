#!/bin/zsh
# Fit and evaluate the xguide variants on the selection folds, at most 2 processes at a time (OMP_NUM_THREADS=1).
set -e
RUNS=<RUNS>
PY=<REPO>/src/predict/.venv/bin/python
export OMP_NUM_THREADS=1
fit() {  # $1 = variant name
  V=$RUNS/outputs/xguide/variants/$1
  (cd $RUNS/bench && $PY train.py --alias xguide --years 2019 2020 2021 2022 --models consensus dyn+x both+x \
      --extra $V/features.parquet --output-dir $V > $V/train.out 2>&1) && \
  $PY $RUNS/experiments/xguide/eval_variant.py --pred $V/pred.parquet --name $1 > $V/eval.out 2>&1
}
for pair in "$@"; do
  set -- ${(s:,:)pair}
  for v in "$@"; do fit $v & done
  wait
done
