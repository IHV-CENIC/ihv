"""Define immutable contracts shared by sorted-storage alignment owners."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MovePlan:
    """Describe one planned action for a local sorted-media file.

    Attributes:
        action: Planned action name, such as ``move``, ``keep``, ``duplicate``, ``conflict``,
            or ``unmatched``.
        source: Local source path for the current file.
        destination: Local destination path when the action has a target.
        reason: Human-readable explanation written to audit outputs.
        s3_relative_path: Canonical S3-relative target path when the plan was matched to an
            S3 inventory object.
    """

    action: str
    source: Path
    destination: Path | None
    reason: str
    s3_relative_path: str | None = None


__all__ = ["MovePlan"]
