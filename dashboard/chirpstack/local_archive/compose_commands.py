"""Build Docker Compose commands from ordered project files."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path


def compose_command(
    compose_files: Sequence[Path],
    *arguments: str,
) -> tuple[str, ...]:
    """Build a shell-free Docker Compose command for ordered project files.

    Args:
        compose_files: Compose files in base-to-overlay precedence order.
        *arguments: Docker Compose subcommand and arguments.

    Returns:
        Immutable command arguments suitable for a bounded command runner.
    """

    command = ["docker", "compose"]
    for compose_file in compose_files:
        command.extend(("--file", str(compose_file)))
    command.extend(arguments)
    return tuple(command)


__all__ = ["compose_command"]
