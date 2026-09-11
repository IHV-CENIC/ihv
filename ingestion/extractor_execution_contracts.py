"""Define injectable metadata-extractor execution contracts."""

from __future__ import annotations

from collections.abc import Callable as _Callable, Mapping as _Mapping, Sequence as _Sequence
from pathlib import Path as _Path
from typing import Any as _Any, Protocol as _Protocol, TYPE_CHECKING as _TYPE_CHECKING

if _TYPE_CHECKING:
    from subprocess import CompletedProcess as _CompletedProcess


ExtractorRunner = _Callable[[_Sequence[str]], "_CompletedProcess[str]"]
RasterioReader = _Callable[[_Path], _Mapping[str, _Any]]


class ExtractorExecutionConfig(_Protocol):
    """Describe configuration fields required by local extractor execution.

    Attributes:
        max_output_bytes: Maximum bytes retained from each command output stream.
        rasterio_reader: Optional injectable Rasterio metadata reader.
        runner: Optional injectable external-command runner.
    """

    @property
    def max_output_bytes(self) -> int:
        """Return the maximum output size in bytes."""
        ...

    @property
    def rasterio_reader(self) -> RasterioReader | None:
        """Return the configured Rasterio reader."""
        ...

    @property
    def runner(self) -> ExtractorRunner | None:
        """Return the configured runner."""
        ...


__all__ = ["ExtractorExecutionConfig", "ExtractorRunner", "RasterioReader"]
