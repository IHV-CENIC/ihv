"""Run captured kubectl operations for dashboard deployment owners.

Dashboard collectors share this subprocess boundary so command failure, manifest input, and
captured-output behavior cannot drift between their deployment commands. Domain-specific
resource construction remains with each collector.
"""

from __future__ import annotations

from collections.abc import Sequence
import subprocess


def run(args: Sequence[str], *, input_text: str | None = None) -> str:
    """Run one captured kubectl operation.

    Args:
        args: Arguments appended to the ``kubectl`` executable.
        input_text: Optional manifest supplied on standard input.

    Returns:
        Captured standard output.

    Raises:
        subprocess.CalledProcessError: If kubectl exits unsuccessfully.
    """
    result = subprocess.run(
        ["kubectl", *args],
        check=True,
        capture_output=True,
        text=True,
        input=input_text,
    )
    return result.stdout


def apply_rendered_manifest(manifest: str) -> None:
    """Apply one generated manifest without placing its contents in command arguments.

    Args:
        manifest: Complete Kubernetes YAML sent to ``kubectl apply`` over standard input.

    Raises:
        subprocess.CalledProcessError: If kubectl exits unsuccessfully.
    """
    run(["apply", "-f", "-"], input_text=manifest)


__all__ = ["apply_rendered_manifest", "run"]
