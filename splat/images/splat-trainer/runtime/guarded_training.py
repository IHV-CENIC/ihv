"""Run the trainer worker under the GPU idle guard from the scheduling time of its Pod."""

import os
from pathlib import Path
import sys

from gpu_idle_guard import measure_startup_idle, read_own_pod, run_guarded


def main() -> None:
    """Start the worker with the idle time that the Pod used before Python started."""
    work = Path(os.environ["WORK_DIR"])
    run_guarded(
        ["bash", "/opt/splat/runtime/training-worker.sh"],
        log=sys.stdout,
        trace=work / "logs/training-device.csv",
        policy={
            "soft_seconds": int(os.environ["GPU_IDLE_SOFT_SECONDS"]),
            "hard_seconds": int(os.environ["GPU_IDLE_HARD_SECONDS"]),
        },
        timeout=int(os.environ["TRAIN_COMPUTE_SECONDS"]),
        startup_idle_seconds=measure_startup_idle(read_own_pod),
        receipt=work / "gpu-allocation.json",
    )


if __name__ == "__main__":
    main()
