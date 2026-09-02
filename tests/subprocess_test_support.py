"""Shared recording command doubles for Python subprocess tests."""

from __future__ import annotations

from collections.abc import Sequence
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class TextCommandCall:
    """Capture one text-command invocation.

    Attributes:
        args: Command arguments supplied by the caller.
        kwargs: Keyword options supplied by the caller.
    """

    args: list[str]
    kwargs: dict[str, object]


@dataclass
class RecordingTextCommandRunner:
    """Return a static text result while retaining every command invocation.

    Attributes:
        returncode: Exit status exposed on the completed process.
        stdout: Captured standard output exposed on the completed process.
        stderr: Captured standard error exposed on the completed process.
        calls: Command invocations retained in source order.
    """

    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    calls: list[TextCommandCall] = field(default_factory=list, init=False)

    def __call__(
        self,
        args: list[str],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        """Record one invocation and return its configured static result.

        Args:
            args: Command arguments supplied by the code under test.
            **kwargs: Subprocess options supplied by the code under test.

        Returns:
            Completed process carrying the configured result fields.
        """

        self.calls.append(TextCommandCall(args=list(args), kwargs=dict(kwargs)))
        return subprocess.CompletedProcess(
            args,
            self.returncode,
            stdout=self.stdout,
            stderr=self.stderr,
        )


@dataclass
class RecordingRcloneMoveRunner:
    """Execute fixture-path moves while retaining each rclone-style command.

    Attributes:
        create_destination_parent: Whether to create the destination directory before moving.
        calls: Command arguments retained in source order.
    """

    create_destination_parent: bool = False
    calls: list[list[str]] = field(default_factory=list, init=False)

    def __call__(self, command: Sequence[str]) -> None:
        """Move the path in arguments two and three and record the complete command.

        Args:
            command: Rclone-style command with source and destination paths at indexes two and
                three.

        Raises:
            IndexError: If the command omits either path argument.
            OSError: If directory creation or the filesystem move fails.
        """

        args = list(command)
        self.calls.append(args)
        destination = Path(args[3])
        if self.create_destination_parent:
            destination.parent.mkdir(parents=True, exist_ok=True)
        Path(args[2]).rename(destination)


__all__ = [
    "RecordingRcloneMoveRunner",
    "RecordingTextCommandRunner",
    "TextCommandCall",
]
