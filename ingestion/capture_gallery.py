"""Publish GPS plots and atomically update the public capture gallery manifest.

Each plot uses a content-addressed key. A Postgres advisory lock serializes manifest
read/merge/write operations across ingestion pods. A failed render leaves the current
manifest intact. Publication failures propagate to the ingestion step for retry.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping
from datetime import datetime, timezone

from ingestion.capture_gallery_records import (
    deferred_gallery_records,
    gallery_records,
    merge_gallery_entries,
)
from ingestion.live_catalog import LiveCatalogStore
from ingestion.review_action_s3_transport import review_action_s3_client
from ingestion.spatial_boundary_labels import block_alias, route_boundary_alias
from ingestion.spatial_boundary_source import load_spatial_boundary_snapshot
from storage.s3_uri import parse_s3_uri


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
    publish_gallery_records(
        gallery_records(report, state),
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
        publish_gallery_records(
            deferred_gallery_records(objects),
            boundaries,
            uri,
            replace_state="NO_GPS",
            observed_at=deferred_observed_at,
        )


def publish_gallery_records(
    records: list[dict[str, Any]],
    boundaries: dict[str, Any],
    uri: str,
    *,
    replace_state: str | None = None,
    observed_at: str | None = None,
) -> dict[str, Any]:
    """Publish a prepared capture snapshot through the same path used by routine ingestion."""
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
            manifest: dict[str, Any] = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "sets": merge_gallery_entries(
                    existing["sets"],
                    entries,
                    replace_state=replace_state,
                    observed_at=observed_at,
                    watermarks=watermarks,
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
