"""Publish GPS plots and atomically update the public capture gallery manifest.

Each plot uses a content-addressed key. A Postgres advisory lock serializes manifest
read/merge/write operations across ingestion pods. A failed render leaves the current
manifest intact. Publication failures propagate to the ingestion step for retry. Report
projection and replacement watermarks stay private to this complete operation.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
import hashlib
import math
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping
from datetime import datetime, timezone

from ingestion.capture_date_scope import capture_date_from_prefix, same_date_capture_files
from ingestion.report_sets import report_capture_source
from ingestion.sorted_paths import parse_sorted_set_path
from ingestion.live_catalog import LiveCatalogStore
from ingestion.review_action_s3_transport import review_action_s3_client
from ingestion.spatial_boundary_labels import block_alias, route_boundary_alias
from ingestion.spatial_boundary_source import load_spatial_boundary_snapshot
from storage.s3_uri import parse_s3_uri


_SOURCES = {"m3m", "mini", "i360"}


def _valid(point: Any) -> bool:
    """Accept finite geographic coordinates, excluding the empty GPS sentinel."""
    return (
        isinstance(point, (list, tuple))
        and len(point) >= 2
        and all(isinstance(v, (int, float)) and math.isfinite(v) for v in point[:2])
        and -180 <= point[0] <= 180
        and -90 <= point[1] <= 90
        and tuple(point[:2]) != (0, 0)
    )


def _tracks(files: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Keep file and GPS provenance separate, retaining sampled track endpoints."""
    result = []
    for file in sorted(files, key=lambda row: row.get("file_name", "")):
        for kind in ("sidecar", "embedded"):
            metadata = file.get(f"{kind}_gps_metadata") or {}
            points = [p[:2] for p in metadata.get("points", []) if _valid(p)]
            if not points:
                points = [
                    sample["point"][:2]
                    for sample in metadata.get("gps_samples", [])
                    if _valid(sample.get("point"))
                ]
            if (
                not points
                and metadata.get("point_count") == 1
                and _valid(metadata.get("first_point"))
            ):
                points = [metadata["first_point"][:2]]
            if not points:
                continue
            sample = points[:: max(1, math.ceil(len(points) / 2000))]
            if sample[-1] != points[-1]:
                sample.append(points[-1])
            result.append({"file": file.get("file_name"), "kind": kind, "points": sample})
    return result


def _record(
    row: Mapping[str, Any], files: list[dict[str, Any]], state: str
) -> dict[str, Any] | None:
    """Project a capture without inferring a route from disconnected summary geometry."""
    source = report_capture_source(row)
    path = str(row.get("set_prefix") or "").rstrip("/")
    if source not in _SOURCES or not path or "/_correction_backups/" in path:
        return None
    extracted = row.get("extracted_metadata") or {}
    metadata = row.get("path_metadata") or {}
    capture_date = extracted.get("capture_date") or metadata.get("capture_date")
    if source in {"m3m", "mini"} and path.rsplit("/", 1)[-1].startswith("DJI_"):
        capture_date = capture_date_from_prefix(path) or capture_date
    tracks = _tracks(same_date_capture_files(files, path, capture_date=capture_date))
    return {
        "id": hashlib.sha256(path.encode()).hexdigest()[:16],
        "source": source,
        "state": state,
        "path": path,
        "name": extracted.get("set_name")
        or metadata.get("set_name")
        or path.rsplit("/", 1)[-1],
        "date": capture_date or "Unknown",
        "files": len(files),
        "current_block": metadata.get("block_id"),
        "current_route": metadata.get("route_boundary_id"),
        "tracks": tracks,
        "gps_status": "available" if tracks else "not_available_in_reports",
    }


def _gallery_records(report: Mapping[str, Any], state: str) -> list[dict[str, Any]]:
    """Split grouped sorted reports into physical paths and project unsorted records."""
    records = []
    if state == "sorted":
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for file in report.get("files", []):
            groups[file["key"].rsplit("/", 1)[0]].append(file)
        for path, files in groups.items():
            if "/_correction_backups/" in path:
                continue
            parsed = parse_sorted_set_path(path.removeprefix("IHV/SORTED/"))
            row = {
                "set_prefix": path,
                "path_metadata": {
                    "source": parsed.source,
                    "block_id": parsed.block_id,
                    "route_boundary_id": parsed.route_boundary_id,
                    "capture_date": parsed.capture_date,
                    "set_name": parsed.set_name,
                },
            }
            record = _record(row, files, state)
            if record:
                records.append(record)
    elif state == "unsorted":
        for row in report.get("sets", []):
            record = _record(row, row.get("files", []), state)
            if record:
                records.append(record)
    else:
        raise ValueError("Gallery report state must be sorted or unsorted")
    return records


def _deferred_gallery_records(objects: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Include current deferred captures without assigning a location."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in objects:
        key = item["Key"]
        parts = key.split("/")
        if (
            len(parts) < 7
            or parts[:3] != ["IHV_UPLOAD", "_unsorted", "NO_GPS"]
            or parts[4].lower() not in _SOURCES
            or not parts[-1]
            or parts[-1] == ".DS_Store"
            or parts[-1].startswith("._")
        ):
            continue
        groups["/".join(parts[:6])].append(dict(item))
    return [
        {
            "id": hashlib.sha256(path.encode()).hexdigest()[:16],
            "source": path.split("/")[4].lower(),
            "state": "NO_GPS",
            "path": path,
            "name": path.split("/")[-1],
            "date": path.split("/")[3],
            "files": len(files),
            "current_block": None,
            "current_route": None,
            "tracks": [],
            "gps_status": "deferred_no_gps",
        }
        for path, files in groups.items()
    ]


def publish_report_gallery(
    report: Mapping[str, Any],
    state: str,
    *,
    complete: bool = False,
    boundary_source: str | None = None,
    observed_at: str | None = None,
) -> None:
    """Publish configured report plots, optionally reconciling a complete state inventory."""
    uri = os.environ.get("MAP_CAPTURE_GALLERY_URI", "").strip()
    if not uri:
        return
    source = report.get("source") or {}
    bucket, _ = parse_s3_uri(uri)
    expected = {"sorted": "IHV/SORTED", "unsorted": "IHV_UPLOAD/_unsorted"}
    complete = (
        complete
        and observed_at is not None
        and source.get("bucket") == bucket
        and str(source.get("prefix", "")).strip("/") == expected[state]
    )
    snapshot = load_spatial_boundary_snapshot(
        boundary_source or "postgis://gis/map_catalog_boundaries"
    )
    if snapshot is None:
        raise ValueError("Capture gallery requires current spatial boundaries")
    boundaries = {
        "revision": snapshot.revision,
        "blocks": [
            {"id": key, "label": block_alias(key), "rings": rings}
            for key, rings in snapshot.polygons.vineyard_blocks.items()
        ],
        "routes": [
            {"id": key, "label": route_boundary_alias(key), "rings": rings}
            for key, rings in snapshot.polygons.ugcs_route_boundaries.items()
        ],
    }
    _publish_gallery_records(
        _gallery_records(report, state),
        boundaries,
        uri,
        replace_state=state if complete else None,
        observed_at=observed_at,
    )

    if complete and state == "unsorted":
        bucket, _ = parse_s3_uri(uri)
        client = review_action_s3_client(None)
        deferred_observed_at = datetime.now(timezone.utc).isoformat()
        objects = [
            item
            for page in client.get_paginator("list_objects_v2").paginate(
                Bucket=bucket, Prefix="IHV_UPLOAD/_unsorted/NO_GPS/"
            )
            for item in page.get("Contents", [])
        ]
        _publish_gallery_records(
            _deferred_gallery_records(objects),
            boundaries,
            uri,
            replace_state="NO_GPS",
            observed_at=deferred_observed_at,
        )


def _publish_gallery_records(
    records: list[dict[str, Any]],
    boundaries: dict[str, Any],
    uri: str,
    *,
    replace_state: str | None = None,
    observed_at: str | None = None,
) -> dict[str, Any]:
    """Render a private state snapshot, then reconcile its manifest under the database lock."""
    from ingestion.capture_gallery_render import render

    observed_at = observed_at or datetime.now(timezone.utc).isoformat()
    bucket, prefix = parse_s3_uri(uri)
    prefix = prefix.rstrip("/")
    client = review_action_s3_client(None)
    entries = []
    with tempfile.TemporaryDirectory(prefix="capture-gallery-") as directory:
        root = Path(directory)
        for record in records:
            digest = hashlib.sha256(
                json.dumps(
                    {"renderer_version": 1, "record": record, "boundaries": boundaries},
                    sort_keys=True,
                ).encode()
            ).hexdigest()
            image = f"images/{record['id']}-{digest}.png"
            key = f"{prefix}/{image}"
            try:
                client.head_object(Bucket=bucket, Key=key)
            except client.exceptions.ClientError as error:
                if str(error.response["Error"]["Code"]) not in {
                    "404",
                    "NoSuchKey",
                    "NotFound",
                }:
                    raise
                path = root / render(record, boundaries, root)
                client.put_object(
                    Bucket=bucket,
                    Key=key,
                    Body=path.read_bytes(),
                    ContentType="image/png",
                    CacheControl="public, max-age=31536000, immutable",
                )
                path.unlink()
            entries.append(
                {
                    key: record[key]
                    for key in (
                        "id",
                        "source",
                        "state",
                        "name",
                        "date",
                        "path",
                        "gps_status",
                        "files",
                    )
                }
                | {
                    "image": image,
                    "observed_at": observed_at,
                    "boundary_revision": boundaries["revision"],
                    "plotted_points": sum(len(track["points"]) for track in record["tracks"]),
                }
            )
    store = LiveCatalogStore.from_env()
    try:
        with store.connection, store.connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '120s'")
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", (734198266,))
            key = f"{prefix}/manifest.json"
            try:
                response = client.get_object(Bucket=bucket, Key=key)
                existing = json.loads(response["Body"].read())
            except client.exceptions.ClientError as error:
                if str(error.response["Error"]["Code"]) not in {
                    "404",
                    "NoSuchKey",
                    "NotFound",
                }:
                    raise
                existing = {"sets": []}
            watermarks = dict(existing.get("inventory_watermarks", {}))
            generated_at = datetime.now(timezone.utc).isoformat()
            by_id = {
                row["id"]: row
                for row in existing["sets"]
                if row["state"] != replace_state or row.get("observed_at", "") > observed_at
            }
            for row in entries:
                previous = by_id.get(row["id"], {})
                watermark = watermarks.get(row["state"], "")
                if observed_at >= max(previous.get("observed_at", ""), watermark):
                    by_id[row["id"]] = row
            manifest: dict[str, Any] = {
                "generated_at": generated_at,
                "sets": sorted(
                    by_id.values(), key=lambda row: (row["date"], row["path"]), reverse=True
                ),
            }
            if replace_state:
                watermarks[replace_state] = max(watermarks.get(replace_state, ""), observed_at)
            manifest["inventory_watermarks"] = watermarks
            client.put_object(
                Bucket=bucket,
                Key=key,
                Body=json.dumps(manifest).encode(),
                ContentType="application/json",
                CacheControl="no-cache",
            )
            return manifest
    finally:
        store.close()
