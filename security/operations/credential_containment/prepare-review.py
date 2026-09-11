"""Build a review snapshot from maintained scripts and retained verification evidence."""

import hashlib
import subprocess
from pathlib import Path

source_root = Path(__file__).resolve().parent
root = Path("tmp/task-credential-containment")
files = [
    "rotate-key.py",
    "rotate-password.py",
    "prepare-token-plan.py",
    "rotate-archive-tokens.py",
    "run-archive-rotation.py",
    "rotate-collector-tokens.py",
    "post-rotation-storage.py",
    "fixed-frame-storage.py",
]
snapshot = subprocess.check_output(
    [
        "git",
        "diff",
        "--",
        "TODO.md",
        "CHANGELOG.md",
        "sensors/chirpstack/credential-transport-review-2026-09-09.md",
    ],
    text=True,
)
for f in files:
    snapshot += (
        "\n\n--- Owned operational script: " + f + " ---\n" + (source_root / f).read_text()
    )
for f in [
    "rotation-result.json",
    "password-result.json",
    "collector-token-results.json",
    "archive-token-results.jsonl",
]:
    snapshot += "\n\n--- Verification: " + f + " ---\n" + (root / f).read_text()
(root / "review-snapshot.txt").write_text(snapshot)
print("Baseline", (root / "baseline-head.txt").read_text().strip())
print("SHA256", hashlib.sha256(snapshot.encode()).hexdigest())
