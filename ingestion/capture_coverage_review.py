"""Recompute reviewed capture area estimates from live sidecars and boundaries.

Run in the map Dagster image, where S3 and read-only PostGIS access are available::

    python -m ingestion.capture_coverage_review \
      --manifest ingestion/reviewed_capture_scans.json \
      --set DJI_202607151114_003

This command does not approve assignments, group flights, tag objects, or move media.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from ingestion.capture_coverage_estimate import (
    measure_footprint_area,
    reviewed_scan_footprint,
)
from ingestion.capture_telemetry_time import calibrate_mrk_photo_clock
from ingestion.live_catalog import LiveCatalogStore
from ingestion.postgis_reference import spatial_boundary_polygons_from_records
from ingestion.review_action_s3_transport import review_action_s3_client
from ingestion.spatial_boundary_source import (
    POSTGIS_BOUNDARY_SOURCE,
    _snapshot,
)

_POLICY_PATH = Path(__file__).with_name("capture_coverage_policy.json")


def _coverage_decision(area: dict[str, float] | None, threshold: float, *, group: bool) -> str:
    """Apply the approved inclusive individual and strict group thresholds."""

    if area is None:
        return "unknown"
    complete = area["ratio"] > threshold if group else area["ratio"] >= threshold
    return ("complete_group" if group else "complete") if complete else "incomplete"


def estimate_reviewed_sets(
    manifest: dict[str, Any],
    *,
    set_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Verify source objects and return area estimates for reviewed associations.

    The manifest's boundary revision and complete source inventory must match
    current data. No estimate is emitted for an unreviewed source or boundary.
    """

    if manifest.get("schema_version") != 1:
        raise ValueError("unsupported reviewed scan manifest schema")
    bucket = str(manifest["source_bucket"])
    policy = json.loads(_POLICY_PATH.read_text(encoding="utf-8"))
    individual_threshold = float(policy["individual_complete_at_or_above"])
    group_threshold = float(policy["group_complete_strictly_above"])
    s3 = review_action_s3_client(None)
    store = LiveCatalogStore.from_env()
    results: list[dict[str, Any]] = []
    seen_set_ids: set[str] = set()
    group_inputs: dict[tuple[str, str, str], dict[str, Any]] = {}
    groups: list[dict[str, Any]] = []
    try:
        with store.connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                f"SELECT boundary_name,boundary_type,ST_AsGeoJSON(geom) "
                f"FROM {store.schema}.map_catalog_boundaries WHERE geom IS NOT NULL"
            )
            boundaries: dict[tuple[str, str], list[dict[str, Any]]] = {}
            boundary_records: list[dict[str, Any]] = []
            for name, kind, geojson in cursor.fetchall():
                geometry = json.loads(geojson)
                boundaries.setdefault((kind, name), []).append(geometry)
                boundary_records.append(
                    {"boundary_name": name, "boundary_type": kind, "geometry": geometry}
                )
            snapshot = _snapshot(
                spatial_boundary_polygons_from_records(boundary_records),
                POSTGIS_BOUNDARY_SOURCE,
            )
            if snapshot.revision != manifest.get("boundary_revision"):
                raise ValueError("reviewed boundary revision differs from live catalog")
            for capture in manifest["sets"]:
                set_id = str(capture["set_id"])
                if set_ids is not None and set_id not in set_ids:
                    continue
                if set_id in seen_set_ids:
                    raise ValueError(f"duplicate reviewed set ID: {set_id}")
                seen_set_ids.add(set_id)
                objects = _verify_source_inventory(s3, bucket, capture)
                review_prefix = str(capture["source_prefix"]).rstrip("/")
                current_prefix = str(capture.get("current_source_prefix") or review_prefix)
                current_prefix = current_prefix.rstrip("/")
                footprints: list[dict[str, Any]] = []
                diagnostics: list[dict[str, Any]] = []
                clock_alignment: dict[str, float | int | str] | None = None
                for sidecar in capture["sidecars"]:
                    key = str(sidecar["key"])
                    if not key.startswith(review_prefix + "/"):
                        raise ValueError(f"sidecar outside source prefix: {key}")
                    current_key = current_prefix + key[len(review_prefix) :]
                    blob = s3.get_object(Bucket=bucket, Key=current_key)["Body"].read()
                    if Path(key).suffix.lower() == ".mrk":
                        first_photo = next(
                            (
                                name
                                for name, _, _ in sorted(objects)
                                if "_0001_D" in name and name.lower().endswith(".jpg")
                            ),
                            None,
                        )
                        if first_photo is None:
                            raise ValueError(f"MRK/photo clock cannot be calibrated: {set_id}")
                        lines = blob.decode("utf-8", errors="replace").splitlines()
                        if not lines:
                            raise ValueError(f"empty MRK sidecar: {set_id}")
                        first_exposure = lines[0]
                        clock_alignment = calibrate_mrk_photo_clock(
                            first_exposure, Path(first_photo).name
                        )
                    footprint, details = reviewed_scan_footprint(
                        blob,
                        Path(key).suffix,
                        sidecar,
                        block_polygons=snapshot.polygons.vineyard_blocks,
                        route_boundary_polygons=snapshot.polygons.ugcs_route_boundaries,
                    )
                    if footprint:
                        footprints.append(footprint)
                    diagnostics.append(
                        {"review_key": key, "current_key": current_key, **details}
                    )
                associations = []
                seen_associations: set[tuple[str, str]] = set()
                for scope in capture["boundary_scope"]:
                    identity = (str(scope["type"]), str(scope["id"]))
                    if identity in seen_associations:
                        raise ValueError(
                            f"duplicate reviewed boundary for {set_id}: {identity}"
                        )
                    seen_associations.add(identity)
                    if identity not in boundaries:
                        raise ValueError(f"reviewed boundary missing: {identity}")
                    area = measure_footprint_area(cursor, footprints, boundaries[identity])
                    associations.append(
                        {
                            "boundary_type": identity[0],
                            "boundary_id": identity[1],
                            "coverage_status": "estimated" if area else "unknown",
                            "area": area,
                            "decision": _coverage_decision(
                                area, individual_threshold, group=False
                            ),
                        }
                    )
                    group_key = (str(capture["capture_date"]), *identity)
                    group = group_inputs.setdefault(
                        group_key,
                        {"set_ids": [], "footprints": [], "missing_set_ids": []},
                    )
                    group["set_ids"].append(set_id)
                    if footprints:
                        group["footprints"].extend(footprints)
                    else:
                        group["missing_set_ids"].append(set_id)
                results.append(
                    {
                        "set_id": set_id,
                        "capture_date": capture["capture_date"],
                        "source_prefix": capture["source_prefix"],
                        "current_source_prefix": current_prefix,
                        "source_manifest_sha256": capture["source_manifest_sha256"],
                        "clock_alignment": clock_alignment,
                        "associations": associations,
                        "sidecars": diagnostics,
                    }
                )
            for (capture_date, boundary_type, boundary_id), group in sorted(
                group_inputs.items()
            ):
                if len(group["set_ids"]) < 2:
                    continue
                area = measure_footprint_area(
                    cursor,
                    group["footprints"],
                    boundaries[(boundary_type, boundary_id)],
                )
                decision = _coverage_decision(area, group_threshold, group=True)
                if group["missing_set_ids"] and decision != "complete_group":
                    decision = "unknown"
                groups.append(
                    {
                        "capture_date": capture_date,
                        "boundary_type": boundary_type,
                        "boundary_id": boundary_id,
                        "set_ids": sorted(group["set_ids"]),
                        "missing_set_ids": sorted(group["missing_set_ids"]),
                        "coverage_status": "estimated" if area else "unknown",
                        "area": area,
                        "decision": decision,
                    }
                )
    finally:
        store.close()
    if set_ids is not None and set_ids != {row["set_id"] for row in results}:
        raise ValueError("requested set absent from reviewed scan manifest")
    return {
        "schema_version": 1,
        "method": "reviewed_scan_segment_union_area_utm10n",
        "scope": "reviewed_manifest_only",
        "policy": {
            "individual_complete_at_or_above": individual_threshold,
            "group_complete_strictly_above": group_threshold,
            "estimated": True,
        },
        "boundary_revision": snapshot.revision,
        "source_bucket": bucket,
        "summary": {
            "reviewed_set_count": len(results),
            "same_day_group_count": len(groups),
            "complete_group_count": sum(
                group["decision"] == "complete_group" for group in groups
            ),
        },
        "sets": results,
        "groups": groups,
    }


def _verify_source_inventory(
    s3: Any, bucket: str, capture: dict[str, Any]
) -> list[tuple[str, int, str]]:
    """Return the matching source listing or fail when its inventory changed."""

    review_prefix = str(capture["source_prefix"]).rstrip("/") + "/"
    prefix = str(capture.get("current_source_prefix") or review_prefix).rstrip("/") + "/"
    objects = [
        (obj["Key"], obj["Size"], obj["ETag"])
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
        for obj in page.get("Contents", [])
    ]
    if prefix == review_prefix:
        digest = sha256(json.dumps(sorted(objects)).encode()).hexdigest()
        if digest != capture.get("source_manifest_sha256"):
            raise ValueError(f"source inventory changed for {capture['set_id']}")
    else:
        shape = sorted((key[len(prefix) :], size) for key, size, _ in objects)
        digest = sha256(json.dumps(shape).encode()).hexdigest()
        if digest != capture.get("source_shape_sha256"):
            raise ValueError(f"relocated source listing changed for {capture['set_id']}")
    return objects


def main() -> None:
    """Run the read-only reviewed area estimate command."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--set", action="append", dest="set_ids")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = estimate_reviewed_sets(
        json.loads(args.manifest.read_text(encoding="utf-8")),
        set_ids=set(args.set_ids) if args.set_ids else None,
    )
    content = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(content, encoding="utf-8")
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
