"""bench/train.py with two extra monotone constraints for the full-year model (research, development only):
xg_fyimpl_rel +1 and xg_impl_strict_rel +1 (a higher implied full year vs the threshold cannot lower P(fulfilled)), as dynamic.MONO
already does for g_latest_mid_rel / o_nowcast_rel. Same arguments as bench/train.py; bench/ is not modified."""
import sys
from pathlib import Path

RUNS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUNS / "bench"))
import harness  # noqa: E402,F401  (puts the repo on sys.path)
from src.predict import dynamic  # noqa: E402

dynamic.MONO.update({"xg_fyimpl_rel": 1, "xg_impl_strict_rel": 1})
import train  # noqa: E402

if __name__ == "__main__":
    train.main()
