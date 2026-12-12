"""Define metadata-extractor recording configuration and injectable input typing."""

from __future__ import annotations

from collections.abc import Callable as _Callable, Mapping as _Mapping, Sequence as _Sequence
from dataclasses import dataclass as _dataclass
from pathlib import Path as _Path

from typing import Any as _Any, TYPE_CHECKING as _TYPE_CHECKING

if _TYPE_CHECKING:
    from subprocess import CompletedProcess as _CompletedProcess


ExtractorRunner = _Callable[[_Sequence[str]], "_CompletedProcess[str]"]
RasterioReader = _Callable[[_Path], _Mapping[str, _Any]]


S3ObjectMaterializer = _Callable[[str, str, _Path, str | None], None]


@_dataclass(frozen=True)
class ExtractorOutputConfig:
    """Configure whether and where extractor records can be attached.

    Attributes:
        enabled: Whether planned extractors should run.
        local_root: Optional mounted root mirroring S3 object keys.
        max_output_bytes: Maximum bytes retained from each command stream.
        runner: Optional injectable external-command runner.
        rasterio_reader: Optional injectable Rasterio metadata reader.
        s3_temp_root: Optional temporary root for materialized S3 inputs.
        max_input_bytes: Maximum object size permitted for temporary download.
        endpoint_url: Optional S3 endpoint used for temporary downloads.
        s3_materializer: Optional injectable S3 object downloader.
    """

    enabled: bool = False
    local_root: _Path | None = None
    max_output_bytes: int = 64_000
    runner: ExtractorRunner | None = None
    rasterio_reader: RasterioReader | None = None
    s3_temp_root: _Path | None = None
    max_input_bytes: int = 0
    endpoint_url: str | None = None
    s3_materializer: S3ObjectMaterializer | None = None

    def local_path_for_key(self, key: str) -> _Path | None:
        """Return the mounted local path for an S3 key when a bucket root is configured.

        Args:
            key: S3 object key relative to the mounted bucket root.

        Returns:
            The mounted local path, or ``None`` when no local root is configured.
        """

        if self.local_root is None:
            return None
        return self.local_root / key.strip("/")


def build_extractor_output_config(
    *,
    enabled: bool,
    local_root: str | _Path | None,
    max_output_bytes: int = 64_000,
    runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
    s3_temp_root: str | _Path | None = None,
    max_input_bytes: int = 0,
    endpoint_url: str | None = None,
    s3_materializer: S3ObjectMaterializer | None = None,
) -> ExtractorOutputConfig:
    """Build extractor recording config from intake or sorted-report option fields.

    Args:
        enabled: Whether report generation should invoke planned extractors.
        local_root: Mounted S3 bucket root, when available.
        max_output_bytes: Per-stream output limit for local command records.
        runner: Optional external-command test double.
        rasterio_reader: Optional Rasterio metadata-reader test double.
        s3_temp_root: Temporary root for opt-in S3 input materialization.
        max_input_bytes: Maximum object size allowed before S3 download.
        endpoint_url: Optional S3 endpoint used for temporary downloads.
        s3_materializer: Optional S3-download test double.

    Returns:
        Normalized immutable extractor recording settings.
    """

    return ExtractorOutputConfig(
        enabled=enabled,
        local_root=_Path(local_root) if local_root else None,
        max_output_bytes=max_output_bytes,
        runner=runner,
        rasterio_reader=rasterio_reader,
        s3_temp_root=_Path(s3_temp_root) if s3_temp_root else None,
        max_input_bytes=max_input_bytes,
        endpoint_url=endpoint_url,
        s3_materializer=s3_materializer,
    )


__all__ = [
    "ExtractorOutputConfig",
    "ExtractorRunner",
    "RasterioReader",
    "S3ObjectMaterializer",
    "build_extractor_output_config",
]
