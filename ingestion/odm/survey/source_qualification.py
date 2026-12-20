"""Qualify complete native M3M families against immutable headers and MRK evidence."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import timezone
from hashlib import md5, sha256
import json
import math
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from common.values.geographic_distance import haversine_distance
from ingestion.odm.survey.source_inventory import native_objects
from ingestion.odm.survey.source_headers import (
    NativeSurveyHeaders,
    validate_native_survey_headers,
    native_tag_number,
)
from ingestion.gps.altitude_summaries import altitude_summary_from_samples
from ingestion.media.capture.telemetry_time import (
    calibrate_mrk_photo_clock,
    mrk_exposure_time,
    photo_filename_time,
)
from ingestion.spatial.capture.boundary_policy import big_route_boundaries_apply_to
from ingestion.media.gps_evidence.sidecar import parse_sidecar_gps_points_text


def _without_last_rgb_only_capture(
    name: str,
    native: Mapping[str, Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    headers: NativeSurveyHeaders,
) -> tuple[NativeSurveyHeaders, list[dict[str, Any]]]:
    """Leave out a last capture that holds only its RGB image, and return it by name.

    A flight can stop after the RGB shutter and before the band images, as the last image of
    the Ironhorse March 26 upload did. Only the last capture may lack its band images. The
    other headers are validated again without that image, so every later check stays strict.
    """
    if len(headers.rgb) < 2:
        return headers, []
    item = headers.rgb[-1][0]
    members = headers.grouped[item["capture_uuid"]]
    if len(members) != 1 or members[0]["band"] != "RGB":
        return headers, []
    kept = {key: obj for key, obj in native.items() if key != item["key"]}
    reduced = validate_native_survey_headers(
        name, kept, [row for row in rows if row["key"] != item["key"]]
    )
    excluded = {
        **deepcopy(item),
        "exclusion_reason": "rgb_only_last_capture_without_band_images",
    }
    return reduced, [excluded]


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
    headers = validate_native_survey_headers(name, native, rows)
    headers, trailing = _without_last_rgb_only_capture(name, native, rows, headers)
    if (
        not headers.rgb
        or len(native) != len(headers.rgb) * 5 + len(headers.auxiliary_images) + len(trailing)
        or len({r[0]["exposure_id"] for r in headers.rgb}) != len(headers.rgb)
    ):
        raise ValueError("Native inventory family counts differ")
    if any(item["exposure_id"] not in positions for item, _ in headers.rgb):
        raise ValueError("Native photo is absent from its MRK track")
    first = headers.rgb[0][0]
    clock = calibrate_mrk_photo_clock(lines[first["exposure_id"]], Path(first["key"]).name)
    families, distances, residuals = [], [], []
    for item, tags in headers.rgb:
        number, uid = item["exposure_id"], item["capture_uuid"]
        members = headers.grouped[uid]
        if Counter(m["band"] for m in members) != Counter(
            {"RGB": 1, "Green": 1, "Red": 1, "RedEdge": 1, "NIR": 1}
        ) or any(m["exposure_id"] != number for m in members):
            raise ValueError("Every native family requires one image of each band")
        if number not in positions:
            raise ValueError("Native photo is absent from its MRK track")
        point, when = positions[number]
        lon, lat = (
            native_tag_number(tags, "GPSLongitude"),
            native_tag_number(tags, "GPSLatitude"),
        )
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
    if headers.auxiliary_images:
        by_capture = {family["capture_uuid"]: family for family in families}
        rgb_clocks = {
            item["capture_uuid"]: str(tags["DateTimeOriginal"]).split(".")[0]
            for item, tags in headers.rgb
        }
        auxiliary_ids = [image["capture_uuid"] for image in headers.auxiliary_images]
        if len(set(auxiliary_ids)) != len(auxiliary_ids):
            raise ValueError("Multiple auxiliary views claim the same survey capture")
        for image in headers.auxiliary_images:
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
    altitude = altitude_summary_from_samples(headers.altitudes)
    if len(headers.altitudes) != len(headers.rgb) or not big_route_boundaries_apply_to(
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
        rgb_headers=len(headers.rgb),
        missing_pitch=0,
        incomplete_families=0,
        non_nadir=[],
        models=["M3M"],
        dimensions=[[5280, 3956]],
        all_photo_clocks_match_names=True,
        capture_uuid_present=True,
        capture_uuids_unique=len(headers.grouped) == len(headers.rgb),
        mrk_registration_samples=len(headers.rgb),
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
        source_objects=[m for members in headers.grouped.values() for m in members],
        families=families,
        summary=summary,
        altitude_summary=altitude,
        camera_serials=sorted(headers.serials),
        **(
            {"excluded_auxiliary_images": headers.auxiliary_images}
            if headers.auxiliary_images
            else {}
        ),
        **({"excluded_trailing_rgb_images": trailing} if trailing else {}),
    )


__all__ = ["qualify_survey_source"]
