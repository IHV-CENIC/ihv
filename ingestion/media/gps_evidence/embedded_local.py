"""Extract complete local embedded GPS and altitude metadata.

Own input batches, ExifTool command fields, CSV normalization, capture
metadata and expanded video tracks. Shared text parsers, altitude samples and
coordinate sampling retain their independent contracts."""

from __future__ import annotations
from collections.abc import Callable, Sequence, Mapping
from datetime import datetime
from pathlib import Path
import subprocess
from typing import Any
from ingestion.media.gps_evidence.embedded import (
    EXPANDED_VIDEO_GPS_EXTENSIONS as _EXPANDED_VIDEO_GPS_EXTENSIONS,
    VIDEO_EXTENSIONS as _VIDEO_EXTENSIONS,
)
from ingestion.gps.gps_exiftool_parsing import (
    parse_insta360_embedded_gps_text as _parse_insta360_embedded_gps_text,
    parse_insta360_timed_gps_text as _parse_insta360_timed_gps_text,
)
import csv
import re
from ingestion.gps.altitude_samples import (
    AltitudeSample as _AltitudeSample,
    altitude_sample as _altitude_sample,
)
from ingestion.gps.gps_coordinates import (
    coerce_nonzero_gps_point as _coerce_nonzero_gps_point,
)
from ingestion.gps.gps_sampling import sample_gps_points as _sample_gps_points


def extract_local_embedded_gps_metadata(
    media_path: str | Path,
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Extract embedded GPS points and altitude samples from one local media file.

    Args:
        media_path: Local media file to inspect.
        exiftool_cmd: Optional direct ExifTool executable override; defaults to the
            PATH-resolved ``exiftool`` command.
        sample_every: Video telemetry sampling cadence.
        max_points: Maximum points returned for the file.
        runner: Optional subprocess runner used by tests or callers needing injection.

    Returns:
        Normalized payload containing ``points`` and ``altitude_samples``.
    """

    path = Path(media_path)
    results = extract_local_embedded_gps_metadata_batch(
        [path],
        exiftool_cmd=exiftool_cmd,
        sample_every=sample_every,
        max_points=max_points,
        runner=runner,
    )
    return dict(results.get(str(path), {"points": [], "altitude_samples": []}))


def extract_local_embedded_gps_metadata_batch(
    media_paths: Sequence[str | Path],
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Extract metadata through a shared CSV batch and expanded video reads.

    Args:
        media_paths: Local media files to inspect.
        exiftool_cmd: Optional direct ExifTool executable override; defaults to the
            PATH-resolved ``exiftool`` command.
        sample_every: Video telemetry sampling cadence.
        max_points: Maximum points returned per file.
        runner: Optional subprocess runner used by tests or callers needing injection.

    Returns:
        Mapping from each input path string to a normalized extraction payload. Files
        with unavailable or unsuccessful extraction retain empty payloads.
    """

    paths = [Path(path) for path in media_paths]
    results: dict[str, dict[str, Any]] = {
        str(path): {"points": [], "altitude_samples": []} for path in paths
    }
    if not paths:
        return results
    executable = exiftool_cmd or "exiftool"
    command = [
        executable,
        "-csv",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-GPSAltitude",
        "-AbsoluteAltitude",
        "-RelativeAltitude",
        "-DateTimeOriginal",
        "-CreationDate",
        "-XMP:DateCreated",
        "-CreateDate",
        "-Duration",
        "-Make",
        "-Model",
    ]
    if any(path.suffix.lower() in _VIDEO_EXTENSIONS for path in paths):
        command.insert(1, "-ee")
    command.extend(str(path) for path in paths)
    try:
        completed = (runner or subprocess.run)(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return results
    if completed.returncode not in (0, 1):
        return results
    _update_exiftool_gps_metadata_results(
        completed.stdout,
        results,
        sample_every=sample_every,
        max_points=max_points,
    )
    _extract_expanded_video_gps_metadata(
        paths,
        results,
        exiftool_cmd=executable,
        sample_every=sample_every,
        max_points=max_points,
        runner=runner,
    )
    return results


def _extract_expanded_video_gps_metadata(
    paths: Sequence[Path],
    results: dict[str, dict[str, Any]],
    *,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None,
) -> None:
    """Enrich eligible videos with expanded telemetry and retain the longer track.

    Process-launch failures and rejected return codes leave each payload unchanged.
    Nonempty timed GPS samples replace prior samples. Coordinates replace the
    existing track only when the expanded track contains more points.

    Args:
        paths: Original local media paths.
        results: Path-keyed extraction payloads updated in place.
        exiftool_cmd: Executable selected by the batch acquisition entrypoint.
        sample_every: Expanded telemetry sampling cadence.
        max_points: Maximum expanded points and samples per file.
        runner: Optional injected subprocess runner.
    """

    command_base = [
        exiftool_cmd,
        "-ee",
    ]
    for path in paths:
        if path.suffix.lower() not in _EXPANDED_VIDEO_GPS_EXTENSIONS:
            continue
        payload = results.get(str(path))
        if payload is None:
            continue
        command = [*command_base, str(path)]
        try:
            completed = (runner or subprocess.run)(
                command,
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError:
            continue
        if completed.returncode not in (0, 1):
            continue
        points = _parse_insta360_embedded_gps_text(
            completed.stdout,
            sample_every=sample_every,
            max_points=max_points,
        )
        samples = _parse_insta360_timed_gps_text(
            completed.stdout, sample_every=sample_every, max_points=max_points
        )
        if samples:
            payload["gps_samples"] = samples
        if len(points) > len(payload.get("points") or []):
            payload["points"] = points


def _update_exiftool_gps_metadata_results(
    output: str,
    results: dict[str, dict[str, Any]],
    *,
    sample_every: int,
    max_points: int,
) -> None:
    """Accumulate ExifTool CSV rows into path-keyed extraction results.

    Args:
        output: Captured CSV output from the configured acquisition command.
        results: Existing path-keyed payloads updated in place; new source paths may be added.
        sample_every: Retain every nth row per normalized source path when greater than one.
        max_points: Maximum retained GPS points per payload; nonpositive means unlimited.

    Raises:
        csv.Error: If the CSV reader rejects the captured output.
    """

    row_counts: dict[str, int] = {}
    path_keys = {str(Path(path)): path for path in results}
    for row in csv.DictReader(output.splitlines()):
        source = row.get("SourceFile") or ""
        result_source = source
        result_payload = results.get(source)
        if result_payload is None:
            normalized_source = str(Path(source)) if source else ""
            result_payload = results.get(normalized_source)
            result_source = path_keys.get(normalized_source, source)
        if result_payload is None:
            if not source:
                continue
            result_payload = {"points": [], "altitude_samples": []}
            results[source] = result_payload
            result_source = source
        row_index = row_counts.get(result_source, 0)
        row_counts[result_source] = row_index + 1
        if sample_every > 1 and row_index % sample_every != 0:
            continue
        altitude = _row_altitude_sample(row)
        if altitude is not None:
            result_payload.setdefault("altitude_samples", []).append(altitude)
        _update_capture_metadata(result_payload, row)
        points = result_payload.setdefault("points", [])
        point = _coerce_nonzero_gps_point(row.get("GPSLongitude"), row.get("GPSLatitude"))
        if point is not None:
            points.append(point)
    for result_payload in results.values():
        points = result_payload.get("points")
        if isinstance(points, list):
            result_payload["points"] = _sample_gps_points(points, max_points)


def _row_altitude_sample(row: Mapping[str, Any]) -> _AltitudeSample | None:
    """Select relative, GPS, then absolute altitude.

    The sample constructor infers the reference from the selected tag.

    Args:
        row: ExifTool CSV row with optional altitude values.

    Returns:
        First accepted relative, GPS, or absolute sample, or None when none is usable.
    """

    for key in ("RelativeAltitude", "GPSAltitude", "AbsoluteAltitude"):
        sample = _altitude_sample(
            row.get(key),
            tag=key,
        )
        if sample is not None:
            return sample
    return None


def _update_capture_metadata(
    result_payload: dict[str, Any],
    row: Mapping[str, Any],
) -> None:
    """Fill absent capture, camera, and duration fields from one CSV row.

    Existing keys remain unchanged. When capture_datetime is absent, the first usable row
    supplies it from DateTimeOriginal, then an agreeing CreationDate, then CreateDate.

    Args:
        result_payload: Extraction payload updated in place.
        row: One ExifTool CSV row containing optional capture fields.
    """

    if "capture_datetime" not in result_payload:
        selected = _capture_datetime(row)
        if selected is not None:
            result_payload["capture_datetime"] = selected[0]
            result_payload["capture_datetime_source"] = selected[1]
    for source_key, target_key in (("Make", "camera_make"), ("Model", "camera_model")):
        value = row.get(source_key)
        if (
            target_key not in result_payload
            and isinstance(value, str)
            and (text := value.strip())
        ):
            result_payload[target_key] = text
    if "duration_seconds" not in result_payload:
        duration = _duration_seconds(row.get("Duration"))
        if duration is not None:
            result_payload["duration_seconds"] = duration


def _capture_datetime(row: Mapping[str, Any]) -> tuple[str, str] | None:
    """Select the capture time and its tag from one ExifTool row.

    An iPhone video has no DateTimeOriginal. Its QuickTime CreateDate is UTC without an
    offset, and on July 10 it came 91 to 144 seconds after the capture. Its Keys
    CreationDate holds the capture time with its offset, so it comes before CreateDate. It
    needs the offset, and an XMP DateCreated in the same file must name the same second.

    Args:
        row: One ExifTool CSV row containing optional capture fields.

    Returns:
        The normalized time and its tag name, or None when no tag is usable.
    """

    original = _normalized_exif_datetime(row.get("DateTimeOriginal"))
    if original is not None:
        return original, "DateTimeOriginal"
    creation = _normalized_exif_datetime(row.get("CreationDate"))
    creation_time = _aware_datetime(creation)
    if creation is not None and creation_time is not None:
        xmp = row.get("DateCreated")
        xmp_time = _aware_datetime(_normalized_exif_datetime(xmp))
        if not xmp or (
            xmp_time is not None and abs((xmp_time - creation_time).total_seconds()) < 1
        ):
            return creation, "CreationDate"
    create = _normalized_exif_datetime(row.get("CreateDate"))
    if create is not None:
        return create, "CreateDate"
    return None


def _aware_datetime(value: str | None) -> datetime | None:
    """Parse a normalized time that carries a UTC offset, or return None."""

    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.utcoffset() is not None else None


def _duration_seconds(value: Any) -> float | None:
    """Return a non-negative numeric ExifTool duration."""

    try:
        duration = float(value)
    except (TypeError, ValueError):
        return None
    return round(duration, 3) if duration >= 0 else None


_EXIF_DATETIME_RE = re.compile(
    r"^(?P<year>\d{4}):(?P<month>\d{2}):(?P<day>\d{2})[ T]"
    r"(?P<time>\d{2}:\d{2}:\d{2})(?P<suffix>.*)$"
)


def _normalized_exif_datetime(value: Any) -> str | None:
    """Normalize an Exif date-time string to an ISO-like report value."""

    if not isinstance(value, str):
        return None
    match = _EXIF_DATETIME_RE.match(value.strip())
    if match is None:
        return None
    return (
        f"{match.group('year')}-{match.group('month')}-{match.group('day')}T"
        f"{match.group('time')}{match.group('suffix')}"
    )


__all__ = ["extract_local_embedded_gps_metadata", "extract_local_embedded_gps_metadata_batch"]
