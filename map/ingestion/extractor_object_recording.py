"""Record metadata-extractor outputs for one mounted or S3-materialized object."""

from __future__ import annotations

from collections.abc import Mapping as _Mapping, Sequence as _Sequence
from contextlib import contextmanager as _contextmanager
from pathlib import Path as _Path
import tempfile as _tempfile
from typing import Any as _Any, Iterator as _Iterator

from map.ingestion.extractor_execution import (
    extractor_outputs_for_path as _extractor_outputs_for_path,
)
from map.ingestion.extractor_recording_config import (
    ExtractorOutputConfig as _ExtractorOutputConfig,
)
from map.ingestion.extractor_s3_materialization import (
    download_s3_object as _download_s3_object,
)


def extractor_outputs_for_key(
    key: str,
    requirements: _Sequence[_Mapping[str, _Any]],
    config: _ExtractorOutputConfig | None,
    *,
    bucket: str | None = None,
    size: int | None = None,
) -> list[dict[str, _Any]]:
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
        return _extractor_outputs_for_path(requirements, local_path, config)
    if config.s3_temp_root is None:
        return _extractor_outputs_for_path(requirements, None, config)
    if not bucket:
        return _materialization_outputs(requirements, "S3 bucket is not configured", "skipped")
    if config.max_input_bytes > 0 and (size or 0) > config.max_input_bytes:
        reason = f"object exceeds max_extractor_input_bytes={config.max_input_bytes}"
        return _materialization_outputs(requirements, reason, "skipped")
    try:
        with _materialized_s3_path(bucket, key, config) as temporary_path:
            outputs = _extractor_outputs_for_path(requirements, temporary_path, config)
    except OSError as exc:
        return _materialization_outputs(
            requirements,
            f"S3 materialization failed: {exc}",
            "failed",
        )
    return [{**output, "input_source": "s3_temporary_download"} for output in outputs]


@_contextmanager
def _materialized_s3_path(
    bucket: str,
    key: str,
    config: _ExtractorOutputConfig,
) -> _Iterator[_Path]:
    """Yield one downloaded object and remove its temporary directory afterwards."""

    assert config.s3_temp_root is not None
    config.s3_temp_root.mkdir(parents=True, exist_ok=True)
    suffix = _Path(key).suffix or ".media"
    with _tempfile.TemporaryDirectory(
        prefix="map-extractor-",
        dir=config.s3_temp_root,
    ) as temp_dir:
        local_path = _Path(temp_dir) / f"input{suffix}"
        materializer = config.s3_materializer or _download_s3_object
        materializer(bucket, key, local_path, config.endpoint_url)
        yield local_path


def _materialization_outputs(
    requirements: _Sequence[_Mapping[str, _Any]],
    reason: str,
    status: str,
) -> list[dict[str, _Any]]:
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


__all__ = ["extractor_outputs_for_key"]
