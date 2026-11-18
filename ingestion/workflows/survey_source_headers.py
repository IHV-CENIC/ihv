"""Own requested native survey tags and validate complete per-image header evidence."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
import math
from pathlib import Path
import re
from typing import Any

from ingestion.media.altitude_samples import AltitudeSample, altitude_sample


NATIVE_HEADER_TAGS = (
    "ExifImageWidth",
    "ExifImageHeight",
    "Model",
    "ImageWidth",
    "ImageHeight",
    "GimbalPitchDegree",
    "GPSLatitude",
    "GPSLongitude",
    "GPSLatitudeRef",
    "GPSLongitudeRef",
    "CaptureUuid",
    "BandName",
    "DateTimeOriginal",
    "RelativeAltitude",
    "SerialNumber",
    "ImageSource",
)


_PHOTO = re.compile(r"_(\d{4,})_(D|MS_G|MS_R|MS_RE|MS_NIR)(?:_point\d+)?\.(JPG|TIF)$", re.I)
_AUXILIARY = re.compile(r"^DJI_\d{14}_(\d{4,})_F(?:_point\d+)?\.JPG$", re.I)


def native_tag_number(tags: Mapping[str, Any], name: str) -> float:
    """Require a finite numeric native tag."""
    try:
        value = float(tags[name])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Required native tag is missing or invalid: " + name) from exc
    if not math.isfinite(value):
        raise ValueError("Native tag is not finite: " + name)
    return value


@dataclass(frozen=True)
class NativeSurveyHeaders:
    """Preserve grouped spectral headers and excluded auxiliary camera evidence.

    Attributes:
        grouped: Spectral images keyed by capture UUID, retaining source order.
        rgb: RGB images and original tags, ordered by exposure identity.
        altitudes: Valid relative-altitude samples from RGB headers.
        serials: Nonempty camera serials from RGB headers.
        auxiliary_images: Extra camera views requiring later family and clock checks.
    """

    grouped: dict[str, list[dict[str, Any]]]
    rgb: list[tuple[dict[str, Any], Mapping[str, Any]]]
    altitudes: list[AltitudeSample]
    serials: set[str]
    auxiliary_images: list[dict[str, Any]]


def validate_native_survey_headers(
    name: str, native: Mapping[str, Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]
) -> NativeSurveyHeaders:
    """Validate native object identities, camera geometry and filename clocks.

    Args:
        name: Physical source identity attached to each image record.
        native: Complete source objects indexed by exact key.
        rows: Extracted headers in source order, already checked for complete coverage.

    Returns:
        Spectral groups, sorted RGB evidence, altitude samples and auxiliary views.

    Raises:
        ValueError: If a header identity, digest, camera, pose or clock is invalid.
    """
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rgb, altitudes, serials = [], [], set()
    auxiliary_images: list[dict[str, Any]] = []
    for row in rows:
        obj, tags = native[row["key"]], row["tags"]
        match = _PHOTO.search(Path(row["key"]).name)
        auxiliary = _AUXILIARY.fullmatch(Path(row["key"]).name)
        identity = match or auxiliary
        if identity is None or any(row.get(k) != obj[k] for k in ("key", "size", "etag")):
            raise ValueError("Native header object identity differs")
        uid, band = (
            str(tags.get("CaptureUuid") or ""),
            "RGB" if match and match[2].upper() == "D" else tags.get("BandName"),
        )
        if not re.fullmatch(r"[0-9a-f]{32}", uid) or not re.fullmatch(
            r"[0-9a-f]{64}", str(row.get("header_sha256") or "")
        ):
            raise ValueError("Native capture and header digests are required")
        dimensions = (5280, 3956) if band == "RGB" else (2592, 1944)
        pitch = native_tag_number(tags, "GimbalPitchDegree")
        if (
            tags.get("Model") != "M3M"
            or (tags.get("ImageWidth"), tags.get("ImageHeight")) != dimensions
            or not math.isfinite(pitch)
            or abs(pitch + 90) > 10
        ):
            raise ValueError("Native capture is not compatible nadir M3M imagery")
        stamp = re.search(r"DJI_(\d{14})_", Path(row["key"]).name)
        from datetime import datetime

        if stamp is None or str(tags.get("DateTimeOriginal")).split(".")[
            0
        ] != datetime.strptime(stamp[1], "%Y%m%d%H%M%S").strftime("%Y:%m:%d %H:%M:%S"):
            raise ValueError("Native photo clock differs from its filename")
        item = {k: deepcopy(row[k]) for k in ("key", "size", "etag", "header_sha256")}
        item.update(source_id=name, band=band, capture_uuid=uid, exposure_id=int(identity[1]))
        if auxiliary:
            auxiliary_altitude = native_tag_number(tags, "RelativeAltitude")
            if tags.get("ImageSource") != "MS_CAMERA" or band is not None:
                raise ValueError(
                    "Auxiliary camera image is not an unbanded multispectral JPEG"
                )
            item.update(
                relative_altitude_m=auxiliary_altitude,
                photo_clock=str(tags["DateTimeOriginal"]).split(".")[0],
                exclusion_reason="ms_camera_jpeg_view_of_complete_family",
            )
            auxiliary_images.append(item)
            continue
        grouped[uid].append(item)
        if band == "RGB":
            rgb.append((item, tags))
            value = altitude_sample(tags.get("RelativeAltitude"), tag="RelativeAltitude")
            if value:
                altitudes.append(value)
            if tags.get("SerialNumber"):
                serials.add(str(tags["SerialNumber"]))
    rgb.sort(key=lambda pair: pair[0]["exposure_id"])
    return NativeSurveyHeaders(grouped, rgb, altitudes, serials, auxiliary_images)
