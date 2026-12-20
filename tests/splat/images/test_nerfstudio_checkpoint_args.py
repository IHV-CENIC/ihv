"""Regression tests for Nerfstudio checkpoint-flag resolution helpers."""

from __future__ import annotations

from pathlib import Path
import shlex

from tests.support.shell_script_test_support import run_shell


REPO_ROOT = Path(__file__).resolve().parents[3]
COMMAND_HELPERS = (
    REPO_ROOT / "splat" / "images" / "splat-trainer" / "nerfstudio_command_helpers.sh"
)


def resolve_checkpoint_args(help_out: str) -> list[str]:
    """Run the shell helper and collect its checkpoint args as one Python list."""
    script = (
        "help_out=$(cat <<'EOF'\n"
        f"{help_out}\n"
        "EOF\n"
        ")\n"
        'resolve_nerfstudio_checkpoint_args "$help_out" 5000 3\n'
    )
    proc = run_shell(script, sources=[COMMAND_HELPERS])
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


def test_resolve_checkpoint_args_reads_a_long_help_text_under_pipefail(tmp_path: Path) -> None:
    """Find the flags early in real-sized help text, where grep -q stops reading at a match.

    The helper runs under ``set -o pipefail``. A pipe from printf into ``grep -q`` failed when
    grep exited at its match while printf still had help text to write: printf died of SIGPIPE
    and the pipe reported failure. On December 14 a training run logged that it found no
    checkpoint flag and trained without periodic saves.
    """
    padding = "".join(f"  --option-{i:05d} VALUE\n" for i in range(8000))
    help_file = tmp_path / "help.txt"
    help_file.write_text(
        "usage: ns-train\n  --logging.steps-per-save STEPS\n"
        "  --logging.max-num-checkpoints COUNT\n" + padding,
        encoding="utf-8",
    )
    script = (
        f"help_out=$(cat {shlex.quote(str(help_file))})\n"
        'resolve_nerfstudio_checkpoint_args "$help_out" 5000 3\n'
    )

    proc = run_shell(script, sources=[COMMAND_HELPERS])

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "--logging.steps-per-save",
        "5000",
        "--logging.max-num-checkpoints",
        "3",
    ]
