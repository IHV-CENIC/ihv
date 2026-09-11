"""Run the maintained storage diagnostic and retain this entrypoint's report paths."""

from pathlib import Path
import sys

# Preserve filename invocation without requiring PYTHONPATH.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from security.operations.credential_containment.storage_verification import (
    run_storage_verification,
)

root = Path("tmp/task-credential-containment")
raise SystemExit(
    run_storage_verification(
        Path(__file__).with_name("post-rotation-storage.py"),
        root / "post-rotation-storage.jsonl",
        root / "storage-error.secret.txt",
    )
)
