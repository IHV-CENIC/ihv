"""Verify reviewed S3 inventories and read sidecar footprints from one boundary snapshot."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from ingestion.media.capture.coverage_estimate import reviewed_scan_footprint
from ingestion.media.capture.telemetry_time import calibrate_mrk_photo_clock
from ingestion.catalog.live.spatial_boundary_source import SpatialBoundarySnapshot


@dataclass(frozen=True)
class ReviewedCaptureFootprints:
    """Verified geometry and provenance consumed by coverage and same-day aggregation."""

    current_prefix: str
    footprints: list[dict[str, Any]]
    diagnostics: list[dict[str, Any]]
    clock_alignment: dict[str, float | int | str] | None


@dataclass(frozen=True)
class ReviewedCaptureSource:
    """Read reviewed captures against one S3 bucket and verified boundary snapshot.

    The caller must validate the manifest's boundary revision before reading captures.
    Source listings, sidecar hashes and reviewed ranges must match before geometry is returned.
    """

    s3: Any
    bucket: str
    snapshot: SpatialBoundarySnapshot

    def read(self, capture: dict[str, Any]) -> ReviewedCaptureFootprints:
        """Verify one inventory and return its selected footprints and source diagnostics.

        Raises:
            ValueError: If the inventory, sidecar location, clock or reviewed selection fails
                validation. S3 read and parsing errors propagate to the caller.
        """

        set_id = str(capture["set_id"])
        objects = _verify_source_inventory(self.s3, self.bucket, capture)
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
            blob = self.s3.get_object(Bucket=self.bucket, Key=current_key)["Body"].read()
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
                block_polygons=self.snapshot.polygons.vineyard_blocks,
                route_boundary_polygons=self.snapshot.polygons.ugcs_route_boundaries,
            )
            if footprint:
                footprints.append(footprint)
            diagnostics.append({"review_key": key, "current_key": current_key, **details})
        return ReviewedCaptureFootprints(
            current_prefix, footprints, diagnostics, clock_alignment
        )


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
