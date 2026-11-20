import os
import sys
from pathlib import Path
from gpu_idle_guard import run_guarded

run_guarded(
    ["bash", "/opt/splat/runtime/training-worker.sh"],
    log=sys.stdout,
    trace=Path(os.environ["WORK_DIR"]) / "logs/training-device.csv",
    policy={
        "soft_seconds": int(os.environ["GPU_IDLE_SOFT_SECONDS"]),
        "hard_seconds": int(os.environ["GPU_IDLE_HARD_SECONDS"]),
    },
    timeout=int(os.environ["TRAIN_COMPUTE_SECONDS"]),
)
