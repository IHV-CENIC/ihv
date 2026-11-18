"""Record complete extractor outcomes for one mounted or S3-materialized object.

Private local execution binds the admitted input and actual recording settings. S3 acquisition,
concurrent file attachment, and pure report summaries retain their direct owners.
"""

from __future__ import annotations

from collections.abc import Mapping as _Mapping, Sequence as _Sequence
from contextlib import contextmanager as _contextmanager
from dataclasses import dataclass as _dataclass
import json as _json
import subprocess as _subprocess
from pathlib import Path as _Path
import tempfile as _tempfile
from typing import Any as _Any, Iterator as _Iterator

from ingestion.media.extractor_recording_config import (
    ExtractorOutputConfig as _ExtractorOutputConfig,
)
from ingestion.media.extractor_s3_materialization import (
    download_s3_object as _download_s3_object,
)


@_dataclass(frozen=True)
class _LocalExtraction:
    """Bind one admitted local input and recording settings to extractor results.

    Construction stores references. Execution checks the selected path before each requirement.

    Attributes:
        local_path: Mounted or temporarily downloaded input selected by the complete owner.
        config: Real recording settings with optional runner and Rasterio adapters.
    """

    local_path: _Path
    config: _ExtractorOutputConfig

    def outputs(
        self,
        requirements: _Sequence[_Mapping[str, _Any]],
    ) -> list[dict[str, _Any]]:
        """Run supported extractors for one local file and normalize their outputs.

        Args:
            requirements: Planned extractor requirements for the media object.

        Returns:
            One status record for each executable requirement. Sidecars stay out of band.
        """

        return [
            self.output(requirement)
            for requirement in requirements
            if str(requirement.get("tool") or "") != "sidecar_parser"
        ]

    def output(
        self,
        requirement: _Mapping[str, _Any],
    ) -> dict[str, _Any]:
        """Return one normalized result for an executable metadata requirement."""

        tool = str(requirement.get("tool") or "unknown")
        base = {
            "tool": tool,
            "package": str(requirement.get("package") or ""),
        }
        if not self.local_path.exists():
            return {
                **base,
                "status": "skipped",
                "reason": "local file is not available",
                "local_path": str(self.local_path),
            }
        if tool == "rasterio":
            return self.rasterio_output(base)
        command = _command_for_tool(tool, self.local_path)
        if command is None:
            return {**base, "status": "skipped", "reason": "unsupported extractor tool"}
        runner = self.config.runner or _default_runner
        try:
            proc = runner(command)
        except OSError as exc:
            return {
                **base,
                "status": "failed",
                "command": list(command),
                "reason": str(exc),
                "local_path": str(self.local_path),
            }
        status = "succeeded" if proc.returncode == 0 else "failed"
        return {
            **base,
            "status": status,
            "command": list(command),
            "return_code": proc.returncode,
            "stdout": self.decode_output(proc.stdout),
            "stderr": self.decode_output(proc.stderr),
        }

    def rasterio_output(
        self,
        base: _Mapping[str, _Any],
    ) -> dict[str, _Any]:
        """Run the optional Rasterio reader and normalize its success or failure record."""

        reader = self.config.rasterio_reader or _read_rasterio_metadata
        try:
            return {
                **base,
                "status": "succeeded",
                "metadata": dict(reader(self.local_path)),
            }
        except Exception as exc:  # pragma: no cover - depends on optional Rasterio runtime.
            return {
                **base,
                "status": "failed",
                "reason": str(exc),
                "local_path": str(self.local_path),
            }

    def decode_output(self, value: str | bytes | None) -> _Any:
        """Bound UTF-8 output before JSON decoding, retaining plain text when needed."""
        max_bytes = self.config.max_output_bytes
        if value is None:
            text = ""
        else:
            text = (
                value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value
            )
            encoded = text.encode("utf-8")
            if max_bytes > 0 and len(encoded) > max_bytes:
                text = encoded[:max_bytes].decode("utf-8", errors="replace")
        if not text:
            return None
        try:
            return _json.loads(text)
        except _json.JSONDecodeError:
            return text


def _read_rasterio_metadata(path: _Path) -> dict[str, _Any]:
    """Read lightweight Rasterio metadata for one local raster.

    Args:
        path: Local raster file made available by the recording owner.

    Returns:
        CRS, bounds, band, data-type, dimension, and nodata metadata from Rasterio.
    """

    import rasterio  # type: ignore

    with rasterio.open(path) as dataset:
        bounds = dataset.bounds
        return {
            "crs": str(dataset.crs) if dataset.crs else None,
            "bounds": [bounds.left, bounds.bottom, bounds.right, bounds.top],
            "count": dataset.count,
            "dtypes": list(dataset.dtypes),
            "height": dataset.height,
            "nodata": dataset.nodata,
            "width": dataset.width,
        }


def _command_for_tool(tool: str, local_path: _Path) -> list[str] | None:
    """Return the safe command for one supported external metadata tool."""

    path = str(local_path)
    if tool == "exiftool":
        return ["exiftool", "-json", path]
    if tool == "ffprobe":
        return [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            path,
        ]
    if tool == "gdalinfo":
        return ["gdalinfo", "-json", path]
    return None


def _default_runner(command: _Sequence[str]) -> _subprocess.CompletedProcess[str]:
    """Run one metadata command while collecting text output without raising on failure."""

    return _subprocess.run(command, check=False, capture_output=True, text=True)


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
        return _LocalExtraction(local_path, config).outputs(requirements)
    if config.s3_temp_root is None:
        return _unavailable_input_outputs(
            requirements, "extractor_local_root is not configured", "skipped"
        )
    if not bucket:
        return _unavailable_input_outputs(
            requirements, "S3 bucket is not configured", "skipped"
        )
    if config.max_input_bytes > 0 and (size or 0) > config.max_input_bytes:
        reason = f"object exceeds max_extractor_input_bytes={config.max_input_bytes}"
        return _unavailable_input_outputs(requirements, reason, "skipped")
    try:
        with _materialized_s3_path(bucket, key, config) as temporary_path:
            outputs = _LocalExtraction(temporary_path, config).outputs(requirements)
    except OSError as exc:
        return _unavailable_input_outputs(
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


def _unavailable_input_outputs(
    requirements: _Sequence[_Mapping[str, _Any]],
    reason: str,
    status: str,
) -> list[dict[str, _Any]]:
    """Return one unavailable-input outcome per executable requirement."""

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
