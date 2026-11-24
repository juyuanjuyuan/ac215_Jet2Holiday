# Source before running any script of the tabpfn experiment (T1-5).
# No accounts or tokens: TabPFN v2 weights (Prior-Labs/TabPFN-v2-clf, not gated, Prior Labs License 1.1) only.
export RUNS=<RUNS>
export PY=$RUNS/envs/tabpfn/bin/python
export TABPFN_MODEL_CACHE_DIR=$RUNS/checkpoints/tabpfn/weights   # weights live in the scratchpad, not ~/Library/Caches
export TABPFN_MODEL_VERSION=v2                                     # never the gated v2.5+ / v3 / v3.5 defaults
export TABPFN_NO_BROWSER=1                                         # never open a browser login
export TABPFN_ALLOW_CPU_LARGE_DATASET=1                            # CPU speed guard (v2: 1,000 rows); below the 10k pretraining limit
export HF_HOME=$RUNS/checkpoints/tabpfn/hf_home                    # no user HF cache / token file
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1                             # never send a stored HF token
export HF_HUB_DISABLE_TELEMETRY=1
export OMP_NUM_THREADS=1                                           # numpy/LightGBM single-threaded; torch set to 4 in code
export MKL_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
