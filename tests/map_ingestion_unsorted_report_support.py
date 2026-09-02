"""Shared fixtures for sorted and unsorted map media report tests."""

from __future__ import annotations

import json
import subprocess

from map.ingestion.embedded_gps import EmbeddedGpsLoader
from map.ingestion.metadata_file_contracts import SidecarLoader

UNSORTED_PREFIX = "IHV_UPLOAD/_unsorted"
M3M_SET = "M3M/DJI_202603251450_001"
M3M_NIR_KEY = f"{UNSORTED_PREFIX}/{M3M_SET}/DJI_20260325150238_0001_MS_NIR.TIF"
M3M_JPG_KEY = f"{UNSORTED_PREFIX}/{M3M_SET}/DJI_20260325150238_0001_D.JPG"
M3M_SRT_KEY = f"{UNSORTED_PREFIX}/{M3M_SET}/DJI_20260325150238_0001_F_point0.SRT"
I360_KEY = f"{UNSORTED_PREFIX}/I360/DCIM/Camera01/VID_20260107_120100_00_022.insv"
I360_LRV_KEY = f"{UNSORTED_PREFIX}/I360/DCIM/Camera01/LRV_20260107_120100_01_022.lrv"
MINI_JPG_KEY = f"{UNSORTED_PREFIX}/Mini/DCIM/DJI_001/DJI_20260325150238_0001_D.JPG"
H4_FOOTPRINT_GPS_POINTS = (
    (38.488, -122.412),
    (38.488, -122.388),
    (38.512, -122.388),
    (38.512, -122.412),
)


def srt_gps_sidecar_loader(
    points: tuple[tuple[float, float], ...],
    *,
    expected_key: str | None = None,
) -> SidecarLoader:
    """Return an SRT loader for ordered latitude/longitude fixture points.

    Args:
        points: Latitude/longitude pairs rendered at consecutive 33-millisecond intervals.
        expected_key: Exact object key required from the report, when key validation matters.

    Returns:
        Sidecar loader that returns the rendered SRT payload.

    Raises:
        AssertionError: If the report requests a key other than ``expected_key``.
    """

    content = "".join(
        (
            f"{index}\n"
            f"00:00:00,{(index - 1) * 33:03d} --> 00:00:00,{index * 33:03d}\n"
            f"[latitude: {latitude}] [longitude: {longitude}]\n"
        )
        for index, (latitude, longitude) in enumerate(points, start=1)
    )

    def load_sidecar(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        """Validate the optional object key and return the rendered SRT payload."""

        if expected_key is not None:
            assert key == expected_key
        return content

    return load_sidecar


def successful_extractor_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Return successful fixture output for an external metadata extractor.

    Args:
        command: Extractor command whose executable selects the JSON fixture and whose final
            argument is echoed as the ExifTool source path.

    Returns:
        Successful completed process containing ExifTool, ffprobe, or GDAL JSON output.

    Raises:
        KeyError: If the command names an unsupported fixture extractor.
    """

    payloads = {
        "exiftool": [{"SourceFile": command[-1], "Make": "fixture"}],
        "ffprobe": {"streams": [{"codec_type": "video"}]},
        "gdalinfo": {"driverShortName": "GTiff"},
    }
    return subprocess.CompletedProcess(
        command,
        0,
        stdout=json.dumps(payloads[command[0]]),
        stderr="",
    )


def s3_object(
    key: str,
    *,
    size: int,
    modified: str | None = "2026-03-26T02:04:45+00:00",
    etag: str = "etag-1",
) -> dict[str, object]:
    """Build a minimal AWS CLI object payload for intake tests."""

    return {
        "Key": key,
        "Size": size,
        "LastModified": modified,
        "ETag": f'"{etag}"',
    }


def object_lister(objects: list[dict[str, object]]):
    """Return an S3 lister test double that validates the default intake source."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Return the configured object payloads for one intake report."""
        assert bucket == "ihv-cenic"
        assert prefix == UNSORTED_PREFIX
        return objects

    return fake_lister


def recording_embedded_gps_loader(seen_keys: list[str]) -> EmbeddedGpsLoader:
    """Return a loader that records object keys and emits the shared H4 fixture point.

    Args:
        seen_keys: Mutable list that receives each requested object key.

    Returns:
        Embedded-GPS loader compatible with sorted and unsorted report builders.
    """

    def fake_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        seen_keys.append(key)
        return {"points": [(-122.4001, 38.5001)]}

    return fake_loader


def h4_block_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    """Return a fixture block polygon containing the shared test GPS point."""

    return {
        "H4": [
            [
                (-122.41, 38.49),
                (-122.39, 38.49),
                (-122.39, 38.51),
                (-122.41, 38.51),
            ]
        ]
    }
