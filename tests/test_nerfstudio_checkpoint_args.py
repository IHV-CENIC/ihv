"""Regression tests for Nerfstudio checkpoint-flag resolution helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
COMMAND_HELPERS = (
    REPO_ROOT / "splat" / "images" / "splat-trainer" / "nerfstudio_command_helpers.sh"
)


def resolve_checkpoint_args(help_out: str) -> list[str]:
    """Run the shell helper and collect its checkpoint args as one Python list."""
    script = (
        "set -euo pipefail\n"
        f"source '{COMMAND_HELPERS}'\n"
        "help_out=$(cat <<'EOF'\n"
        f"{help_out}\n"
        "EOF\n"
        ")\n"
        'resolve_nerfstudio_checkpoint_args "$help_out" 5000 3\n'
    )
    proc = subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.splitlines()


def test_resolve_checkpoint_args_uses_modern_flags_when_available() -> None:
    """Prefer the non-logging checkpoint flags when the current CLI exposes them."""
    help_out = """
usage: ns-train
  --steps-per-save STEPS
  --max-num-checkpoints COUNT
"""

    assert resolve_checkpoint_args(help_out) == [
        "--steps-per-save",
        "5000",
        "--max-num-checkpoints",
        "3",
    ]


def test_resolve_checkpoint_args_supports_logging_prefixed_flags() -> None:
    """Do not misread logging-prefixed flags as the newer unprefixed names."""
    help_out = """
usage: ns-train
  --logging.steps-per-save STEPS
  --logging.max-num-checkpoints COUNT
"""

    assert resolve_checkpoint_args(help_out) == [
        "--logging.steps-per-save",
        "5000",
        "--logging.max-num-checkpoints",
        "3",
    ]


def test_resolve_checkpoint_args_returns_empty_when_help_has_no_checkpoint_flags() -> None:
    """Return no args when the current ns-train build exposes no checkpoint controls."""
    assert (
        resolve_checkpoint_args("usage: ns-train\n  --viewer.quit-on-train-completion\n") == []
    )
