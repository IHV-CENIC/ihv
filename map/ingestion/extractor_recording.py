"""Locate extractor inputs and attach bounded execution records to report files.

Local command construction, Rasterio inspection, and output decoding are owned by
``map.ingestion.extractor_execution``; per-report aggregation belongs to
``map.ingestion.extractor_output_summary``. This module decides whether a mounted path or a
temporary S3 download can be used, then attaches the resulting records to report file payloads.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import tempfile
from typing import Any, Iterator

from map.ingestion.extractor_execution import extractor_outputs_for_path
from map.ingestion.extractor_execution_contracts import (
    ExtractorRunner,
    RasterioReader,
)
from map.ingestion.extractor_s3_materialization import download_s3_object


S3ObjectMaterializer = Callable[[str, str, Path, str | None], None]


@dataclass(frozen=True)
class ExtractorOutputConfig:
    """Options that determine whether and where extractor records can be attached."""

    enabled: bool = False
    local_root: Path | None = None
    max_output_bytes: int = 64_000
    runner: ExtractorRunner | None = None
    rasterio_reader: RasterioReader | None = None
    s3_temp_root: Path | None = None
    max_input_bytes: int = 0
    endpoint_url: str | None = None
    s3_materializer: S3ObjectMaterializer | None = None

    def local_path_for_key(self, key: str) -> Path | None:
        """Return the mounted local path for an S3 key when a bucket root is configured."""

        if self.local_root is None:
            return None
        return self.local_root / key.strip("/")


def build_extractor_output_config(
    *,
    enabled: bool,
    local_root: str | Path | None,
    max_output_bytes: int = 64_000,
    runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
    s3_temp_root: str | Path | None = None,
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
        local_root=Path(local_root) if local_root else None,
        max_output_bytes=max_output_bytes,
        runner=runner,
        rasterio_reader=rasterio_reader,
        s3_temp_root=Path(s3_temp_root) if s3_temp_root else None,
        max_input_bytes=max_input_bytes,
        endpoint_url=endpoint_url,
        s3_materializer=s3_materializer,
    )


def extractor_outputs_for_key(
    key: str,
    requirements: Sequence[Mapping[str, Any]],
    config: ExtractorOutputConfig | None,
    *,
    bucket: str | None = None,
    size: int | None = None,
) -> list[dict[str, Any]]:
    """Return extractor output records for one object key when recording is enabled.

    Mounted paths are preferred. Without a mount, an explicitly configured temporary S3 root
    can materialize a bounded object, while unsupported or unavailable inputs become normalized
    skipped or failed records instead of aborting report construction.

    Args:
        key: Object key under the configured bucket.
        requirements: Planned extractor requirements for the object.
        config: Optional extractor recording settings.
        bucket: S3 bucket required for temporary materialization.
        size: Object size used to enforce the materialization input limit.

    Returns:
        Normalized output records, or an empty list when recording is disabled.
    """

    if config is None or not config.enabled:
        return []
    local_path = config.local_path_for_key(key)
    if local_path is not None:
        return extractor_outputs_for_path(requirements, local_path, config)
    if config.s3_temp_root is None:
        return extractor_outputs_for_path(requirements, None, config)
    if not bucket:
        return _materialization_outputs(requirements, "S3 bucket is not configured", "skipped")
    if config.max_input_bytes > 0 and (size or 0) > config.max_input_bytes:
        reason = f"object exceeds max_extractor_input_bytes={config.max_input_bytes}"
        return _materialization_outputs(requirements, reason, "skipped")
    try:
        with _materialized_s3_path(bucket, key, config) as temporary_path:
            outputs = extractor_outputs_for_path(requirements, temporary_path, config)
    except OSError as exc:
        return _materialization_outputs(
            requirements,
            f"S3 materialization failed: {exc}",
            "failed",
        )
    return [{**output, "input_source": "s3_temporary_download"} for output in outputs]


def attach_extractor_outputs(
    bucket: str,
    files: list[dict[str, Any]],
    *,
    config: ExtractorOutputConfig,
    workers: int,
) -> None:
    """Attach bounded parallel extractor results to eligible file records.

    Args:
        bucket: S3 bucket containing the input objects.
        files: Mutable intake file records with optional extraction requirements.
        config: Enabled extractor recording settings.
        workers: Maximum number of files to process concurrently.

    Side Effects:
        Adds ``extractor_outputs`` to eligible file records that yield one or more results.
    """

    candidates = [item for item in files if item.get("extraction_requirements")]
    if not candidates:
        return

    def extract(item: Mapping[str, Any]) -> list[dict[str, Any]]:
        size = item.get("size")
        return extractor_outputs_for_key(
            str(item["key"]),
            item.get("extraction_requirements") or [],
            config,
            bucket=bucket,
            size=int(size) if size is not None else None,
        )

    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        outputs_by_file = list(executor.map(extract, candidates))
    for item, outputs in zip(candidates, outputs_by_file, strict=True):
        if outputs:
            item["extractor_outputs"] = outputs


@contextmanager
def _materialized_s3_path(
    bucket: str,
    key: str,
    config: ExtractorOutputConfig,
) -> Iterator[Path]:
    """Yield one downloaded object and remove its temporary directory afterwards."""

    assert config.s3_temp_root is not None
    config.s3_temp_root.mkdir(parents=True, exist_ok=True)
    suffix = Path(key).suffix or ".media"
    with tempfile.TemporaryDirectory(
        prefix="map-extractor-",
        dir=config.s3_temp_root,
    ) as temp_dir:
        local_path = Path(temp_dir) / f"input{suffix}"
        materializer = config.s3_materializer or download_s3_object
        materializer(bucket, key, local_path, config.endpoint_url)
        yield local_path


def _materialization_outputs(
    requirements: Sequence[Mapping[str, Any]],
    reason: str,
    status: str,
) -> list[dict[str, Any]]:
    """Return one normalized materialization outcome per executable requirement."""

    return [
        {
            "tool": str(requirement.get("tool") or "unknown"),
            "package": str(requirement.get("package") or ""),
            "status": status,
            "reason": reason,
        }
        for requirement in requirements
        if str(requirement.get("tool") or "") != "sidecar_parser"
    ]


__all__ = [
    "ExtractorOutputConfig",
    "S3ObjectMaterializer",
    "attach_extractor_outputs",
    "build_extractor_output_config",
    "extractor_outputs_for_key",
]
