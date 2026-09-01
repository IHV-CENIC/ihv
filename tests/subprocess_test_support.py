"""Shared recording command doubles for Python subprocess tests."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field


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


__all__ = ["RecordingTextCommandRunner", "TextCommandCall"]
