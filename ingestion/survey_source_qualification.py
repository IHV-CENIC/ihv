"""Qualify complete native M3M families against immutable headers and MRK evidence."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import timezone
from hashlib import md5, sha256
import json
import math
from pathlib import Path
import re
from typing import Any
from zoneinfo import ZoneInfo

from common.geographic_distance import haversine_distance
from ingestion.altitude_samples import altitude_sample
from ingestion.altitude_summaries import altitude_summary_from_samples
from ingestion.capture_telemetry_time import (
    calibrate_mrk_photo_clock,
    mrk_exposure_time,
    photo_filename_time,
)
from ingestion.spatial_capture_boundary_policy import big_route_boundaries_apply_to
from ingestion.unsorted_intake_sidecar_gps import parse_sidecar_gps_points_text

_PHOTO = re.compile(r"_(\d{4,})_(D|MS_G|MS_R|MS_RE|MS_NIR)(?:_point\d+)?\.(JPG|TIF)$", re.I)
_AUXILIARY = re.compile(r"^DJI_\d{14}_(\d{4,})_F(?:_point\d+)?\.JPG$", re.I)


def native_objects(inventory: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Retain root native images from a complete physical inventory."""
    return [
        dict(o)
        for o in inventory["objects"]
        if Path(o["key"]).suffix.lower() in {".jpg", ".jpeg", ".tif", ".tiff"}
    ]


def _number(tags: Mapping[str, Any], name: str) -> float:
    """Require a finite numeric native tag."""
    try:
        value = float(tags[name])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Required native tag is missing or invalid: " + name) from exc
    if not math.isfinite(value):
        raise ValueError("Native tag is not finite: " + name)
    return value


def qualify_survey_source(
    inventory: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], mrk: bytes
) -> dict[str, Any]:
    """Bind survey families to nadir headers, MRK positions and one capture day.

    Bind extra MS camera JPEG views to complete families by capture identity and clock.
    Keep all original objects and headers. Reject uncertain auxiliary images.

    Raises:
        ValueError: If any native inventory, family, clock, pose or route-policy check fails.
    """
    name, prefix = str(inventory["capture"]), str(inventory["prefix"])
    if prefix.rstrip("/").split("/")[-1] != name:
        raise ValueError("Capture identity differs from its physical prefix")
    native = {o["key"]: o for o in native_objects(inventory)}
    if not native or len(rows) != len(native) or {r["key"] for r in rows} != set(native):
        raise ValueError("Complete native header coverage is required")
    sidecars = [o for o in inventory["objects"] if str(o["key"]).lower().endswith(".mrk")]
    if (
        len(sidecars) != 1
        or len(mrk) != sidecars[0]["size"]
        or '"' + md5(mrk).hexdigest() + '"' != sidecars[0]["etag"]
    ):
        raise ValueError("One exact native MRK object is required")
    positions: dict[int, tuple[Any, Any]] = {}
    lines: dict[int, str] = {}
    for line in mrk.decode().splitlines():
        points, when = parse_sidecar_gps_points_text(line, ".mrk"), mrk_exposure_time(line)
        if not points:
            continue
        number = int(line.split()[0])
        if len(points) != 1 or when is None or number in positions or number <= 0:
            raise ValueError("Native MRK exposures must be unique and timed")
        positions[number], lines[number] = (points[0], when), line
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
        pitch = _number(tags, "GimbalPitchDegree")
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
            auxiliary_altitude = _number(tags, "RelativeAltitude")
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
    if (
        not rgb
        or len(native) != len(rgb) * 5 + len(auxiliary_images)
        or len({r[0]["exposure_id"] for r in rgb}) != len(rgb)
    ):
        raise ValueError("Native inventory family counts differ")
    if any(item["exposure_id"] not in positions for item, _ in rgb):
        raise ValueError("Native photo is absent from its MRK track")
    first = rgb[0][0]
    clock = calibrate_mrk_photo_clock(lines[first["exposure_id"]], Path(first["key"]).name)
    families, distances, residuals = [], [], []
    for item, tags in rgb:
        number, uid = item["exposure_id"], item["capture_uuid"]
        members = grouped[uid]
        if Counter(m["band"] for m in members) != Counter(
            {"RGB": 1, "Green": 1, "Red": 1, "RedEdge": 1, "NIR": 1}
        ) or any(m["exposure_id"] != number for m in members):
            raise ValueError("Every native family requires one image of each band")
        if number not in positions:
            raise ValueError("Native photo is absent from its MRK track")
        point, when = positions[number]
        lon, lat = _number(tags, "GPSLongitude"), _number(tags, "GPSLatitude")
        if not math.isfinite(lon) or not math.isfinite(lat) or abs(lon) > 180 or abs(lat) > 90:
            raise ValueError("Native photo coordinates are invalid")
        lon = -abs(lon) if str(tags["GPSLongitudeRef"]).upper() == "W" else abs(lon)
        lat = -abs(lat) if str(tags["GPSLatitudeRef"]).upper() == "S" else abs(lat)
        distance = haversine_distance(lat, lon, point[1], point[0], unit="m")
        photo = photo_filename_time(Path(item["key"]).name)
        if photo is None:
            raise ValueError("Native camera timestamp is missing")
        residual = (photo.astimezone(timezone.utc) - when).total_seconds() - clock[
            "camera_clock_offset_seconds"
        ]
        if distance >= 2 or abs(residual) > 10:
            raise ValueError("Native photo and MRK position or time disagree")
        distances.append(distance)
        residuals.append(residual)
        families.append(
            dict(
                source_id=name,
                exposure_id=number,
                capture_uuid=uid,
                image_keys=[m["key"] for m in members],
                position=list(point),
                captured_at=when.isoformat(),
            )
        )
    if auxiliary_images:
        by_capture = {family["capture_uuid"]: family for family in families}
        rgb_clocks = {
            item["capture_uuid"]: str(tags["DateTimeOriginal"]).split(".")[0]
            for item, tags in rgb
        }
        auxiliary_ids = [image["capture_uuid"] for image in auxiliary_images]
        if len(set(auxiliary_ids)) != len(auxiliary_ids):
            raise ValueError("Multiple auxiliary views claim the same survey capture")
        for image in auxiliary_images:
            family = by_capture.get(image["capture_uuid"])
            if (
                family is None
                or image["exposure_id"] != family["exposure_id"]
                or image["photo_clock"] != rgb_clocks[image["capture_uuid"]]
            ):
                raise ValueError("Auxiliary image differs from its complete survey family")
    local_days = {
        positions[f["exposure_id"]][1]
        .astimezone(ZoneInfo("America/Los_Angeles"))
        .date()
        .isoformat()
        for f in families
    }
    if len(local_days) != 1 or next(iter(local_days)).replace("-", "") != name[4:12]:
        raise ValueError("Native capture crosses or conflicts with its declared local day")
    if any(a["captured_at"] >= b["captured_at"] for a, b in zip(families, families[1:])):
        raise ValueError("Native capture time is not strictly ordered")
    altitude = altitude_summary_from_samples(altitudes)
    if len(altitudes) != len(rgb) or not big_route_boundaries_apply_to(
        source="m3m",
        asset_class="drone_multispectral",
        modality="multispectral",
        average_altitude_m=altitude.get("average_altitude_m"),
        altitude_summary=altitude,
    ):
        raise ValueError("Native height does not qualify for Big routes")
    digest = sha256(
        json.dumps(inventory["objects"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if inventory.get("inventory_sha256", digest) != digest:
        raise ValueError("Native inventory digest differs")
    summary = dict(
        source_manifest_sha256=digest,
        native_headers_checked=len(rows),
        rgb_headers=len(rgb),
        missing_pitch=0,
        incomplete_families=0,
        non_nadir=[],
        models=["M3M"],
        dimensions=[[5280, 3956]],
        all_photo_clocks_match_names=True,
        capture_uuid_present=True,
        capture_uuids_unique=len(grouped) == len(rgb),
        mrk_registration_samples=len(rgb),
        mrk_match_method="capture_id_timestamp",
        mrk_max_delta_m=max(distances),
        max_clock_residual_seconds=max(abs(r) for r in residuals),
        camera_clock=clock,
    )
    return dict(
        status="qualified",
        capture=name,
        prefix=prefix,
        capture_date=next(iter(local_days)),
        inventory_sha256=digest,
        objects=deepcopy(inventory["objects"]),
        rows=deepcopy(list(rows)),
        source_objects=[m for members in grouped.values() for m in members],
        families=families,
        summary=summary,
        altitude_summary=altitude,
        camera_serials=sorted(serials),
        **({"excluded_auxiliary_images": auxiliary_images} if auxiliary_images else {}),
    )


__all__ = ["native_objects", "qualify_survey_source"]
