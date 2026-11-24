#!/bin/bash
# Train + evaluate the textevt ablation variants (selection folds 2019-2022), two at a time, single-threaded each.
RUNS=<RUNS>
PY=<REPO>/src/predict/.venv/bin/python
run() {  # $1 = variant
  cd $RUNS/bench && OMP_NUM_THREADS=1 $PY train.py --alias textevt --years 2019 2020 2021 2022 --models consensus dyn+x both+x \
    --extra $RUNS/outputs/textevt/features_$1.parquet --output-dir $RUNS/outputs/textevt/$1 > $RUNS/logs/textevt/train_$1.stdout 2>&1 \
  && cd $RUNS/experiments/textevt && OMP_NUM_THREADS=1 $PY eval_variant.py --variant $1 > $RUNS/logs/textevt/eval_$1.stdout 2>&1
  echo "$(date '+%F %T') variant $1 exit $?"
}
for v in "$@"; do run $v & while [ $(jobs -r | wc -l) -ge 2 ]; do sleep 2; done; done
wait
