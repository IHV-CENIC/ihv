"""Optional metadata extractor planning, execution, and output normalization."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ExtractorRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
RasterioReader = Callable[[Path], Mapping[str, Any]]


@dataclass(frozen=True)
class ExtractorOutputConfig:
    """Options for recording external extractor outputs."""

    enabled: bool = False
    local_root: Path | None = None
    max_output_bytes: int = 64_000
    runner: ExtractorRunner | None = None
    rasterio_reader: RasterioReader | None = None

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
) -> ExtractorOutputConfig:
    """Build extractor-output config from ingestion option fields."""

    return ExtractorOutputConfig(
        enabled=enabled,
        local_root=Path(local_root) if local_root else None,
        max_output_bytes=max_output_bytes,
        runner=runner,
        rasterio_reader=rasterio_reader,
    )


def extraction_requirements(extension: str, role: str) -> list[dict[str, str]]:
    """List the metadata extraction steps needed for a file type."""

    requirements: list[dict[str, str]] = []
    if extension in {".dng", ".jpeg", ".jpg"}:
        requirements.append(
            _extraction_requirement(
                "exiftool",
                "exiftool",
                "image EXIF/XMP metadata, capture time, GPS, camera model",
            )
        )
    if role == "media" and extension in {".insv", ".lrf", ".mov", ".mp4"}:
        requirements.extend(
            [
                _extraction_requirement(
                    "exiftool",
                    "exiftool",
                    "video container tags, capture time, GPS, camera model",
                ),
                _extraction_requirement(
                    "ffprobe",
                    "ffmpeg",
                    "video streams, duration, frame rate, codec, dimensions",
                ),
            ]
        )
    if extension in {".tif", ".tiff"}:
        requirements.extend(
            [
                _extraction_requirement(
                    "exiftool",
                    "exiftool",
                    "TIFF tags, camera metadata, capture time",
                ),
                _extraction_requirement(
                    "gdalinfo",
                    "gdal",
                    "raster CRS, transform, bounds, band count, nodata",
                ),
                _extraction_requirement(
                    "rasterio",
                    "rasterio",
                    "raster profile, bounds, band metadata, masks",
                ),
            ]
        )
    if role == "sidecar" and extension in {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}:
        requirements.append(
            _extraction_requirement(
                "sidecar_parser",
                "python",
                "GPS/timing hints from SRT, GPX, CSV, MRK, NAV, or OBS text",
            )
        )
    return requirements


def required_tools(files: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect the distinct extractor tool names referenced by file records."""

    return sorted(
        {
            str(requirement["tool"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
        }
    )


def required_extractor_packages(files: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect non-Python package names required by planned extractors."""

    return sorted(
        {
            str(requirement["package"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
            if requirement.get("package") != "python"
        }
    )


def extractor_outputs_for_key(
    key: str,
    requirements: Sequence[Mapping[str, Any]],
    config: ExtractorOutputConfig | None,
) -> list[dict[str, Any]]:
    """Return extractor output records for one object key when recording is enabled."""

    if config is None or not config.enabled:
        return []
    local_path = config.local_path_for_key(key)
    return extractor_outputs_for_path(requirements, local_path, config)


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

    import rasterio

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


def _extraction_requirement(tool: str, package: str, reason: str) -> dict[str, str]:
    return {
        "tool": tool,
        "package": package,
        "status": "planned",
        "reason": reason,
    }
