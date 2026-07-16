"""Optionally execute external metadata extractors and normalize their outputs."""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from map.ingestion.extractor_s3_materialization import download_s3_object


ExtractorRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
RasterioReader = Callable[[Path], Mapping[str, Any]]
S3ObjectMaterializer = Callable[[str, str, Path, str | None], None]


@dataclass(frozen=True)
class ExtractorOutputConfig:
    """Options for recording external extractor outputs."""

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
        """Return the local path for an S3 key when a mounted bucket root is configured."""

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
    """Build extractor-output config from ingestion option fields."""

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
    """Return extractor output records for one object key when recording is enabled."""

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
        config: Enabled extractor runtime configuration.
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


def extractor_outputs_for_path(
    requirements: Sequence[Mapping[str, Any]],
    local_path: Path | None,
    config: ExtractorOutputConfig,
) -> list[dict[str, Any]]:
    """Run supported extractors for one local file and normalize their outputs."""

    return [
        _extractor_output(requirement, local_path, config)
        for requirement in requirements
        if str(requirement.get("tool") or "") != "sidecar_parser"
    ]


def extractor_output_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate extractor-output statuses across file records."""

    by_tool: dict[str, dict[str, int]] = {}
    by_status: dict[str, int] = {}
    output_count = 0
    for item in files:
        for output in item.get("extractor_outputs", []):
            if not isinstance(output, Mapping):
                continue
            output_count += 1
            tool = str(output.get("tool") or "unknown")
            status = str(output.get("status") or "unknown")
            by_status[status] = by_status.get(status, 0) + 1
            tool_counts = by_tool.setdefault(tool, {})
            tool_counts[status] = tool_counts.get(status, 0) + 1
    return {
        "output_count": output_count,
        "by_status": dict(sorted(by_status.items())),
        "by_tool": {
            tool: dict(sorted(counts.items())) for tool, counts in sorted(by_tool.items())
        },
    }


def read_rasterio_metadata(path: Path) -> dict[str, Any]:
    """Read lightweight Rasterio metadata for one local raster."""

    import rasterio  # type: ignore[import-not-found]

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


def _extractor_output(
    requirement: Mapping[str, Any],
    local_path: Path | None,
    config: ExtractorOutputConfig,
) -> dict[str, Any]:
    tool = str(requirement.get("tool") or "unknown")
    base = {
        "tool": tool,
        "package": str(requirement.get("package") or ""),
    }
    if local_path is None:
        return {
            **base,
            "status": "skipped",
            "reason": "extractor_local_root is not configured",
        }
    if not local_path.exists():
        return {
            **base,
            "status": "skipped",
            "reason": "local file is not available",
            "local_path": str(local_path),
        }
    if tool == "rasterio":
        return _rasterio_output(base, local_path, config)
    command = _command_for_tool(tool, local_path)
    if command is None:
        return {**base, "status": "skipped", "reason": "unsupported extractor tool"}
    runner = config.runner or _default_runner
    try:
        proc = runner(command)
    except OSError as exc:
        return {
            **base,
            "status": "failed",
            "command": list(command),
            "reason": str(exc),
            "local_path": str(local_path),
        }
    status = "succeeded" if proc.returncode == 0 else "failed"
    return {
        **base,
        "status": status,
        "command": list(command),
        "return_code": proc.returncode,
        "stdout": _decode_output(proc.stdout, config.max_output_bytes),
        "stderr": _decode_output(proc.stderr, config.max_output_bytes),
    }


def _rasterio_output(
    base: Mapping[str, Any],
    local_path: Path,
    config: ExtractorOutputConfig,
) -> dict[str, Any]:
    reader = config.rasterio_reader or read_rasterio_metadata
    try:
        return {
            **base,
            "status": "succeeded",
            "metadata": dict(reader(local_path)),
        }
    except Exception as exc:  # pragma: no cover - depends on optional rasterio runtime.
        return {
            **base,
            "status": "failed",
            "reason": str(exc),
            "local_path": str(local_path),
        }


def _command_for_tool(tool: str, local_path: Path) -> list[str] | None:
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


def _default_runner(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def _decode_output(value: str | bytes | None, max_bytes: int) -> Any:
    text = _bounded_text(value, max_bytes)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _bounded_text(value: str | bytes | None, max_bytes: int) -> str:
    if value is None:
        return ""
    text = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value
    encoded = text.encode("utf-8")
    if max_bytes <= 0 or len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="replace")
