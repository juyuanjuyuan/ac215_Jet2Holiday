#!/bin/bash
cd <RUNS>/bench
export OMP_NUM_THREADS=3
<REPO>/src/predict/.venv/bin/python train.py --alias px --years 2019 2020 2021 2022 --models dyn+x dynq+x both+x bothq+x --extra <RUNS>/outputs/price/features.parquet > <RUNS>/logs/px_train.out 2>&1 &
<REPO>/src/predict/.venv/bin/python train.py --alias xgpx --years 2019 2020 2021 2022 --models dyn+x both+x --extra <RUNS>/outputs/xguide/features.parquet <RUNS>/outputs/price/features.parquet > <RUNS>/logs/xgpx_train.out 2>&1 &
<REPO>/src/predict/.venv/bin/python train.py --alias px_placebo --years 2019 2020 2021 2022 --models dyn+x dynq+x --extra <RUNS>/outputs/price/placebo.parquet > <RUNS>/logs/px_placebo_train.out 2>&1 &
wait
for a in px xgpx px_placebo; do <REPO>/src/predict/.venv/bin/python eval.py --alias $a --split selection --bootstrap 1000 > <RUNS>/logs/${a}_eval.out 2>&1; done
echo ALLDONE
