"""A reviewed video route can be spatially precise without one block label."""

from copy import deepcopy

import pytest

from ingestion.catalog.dataset_contracts import validate_dataset_record
from ingestion.catalog.dataset_review_policy import dataset_review_reasons
from ingestion.catalog.stac.items import dataset_to_stac_item


def _video(kind: str) -> dict:
    mixed = kind == "mixed_route"
    geometry = (
        {"type": "LineString", "coordinates": [[-122.899, 38.459], [-122.899, 38.455]]}
        if mixed
        else {"type": "Point", "coordinates": [-122.899, 38.455]}
    )
    areas = ["F", "outside F and I", "I"] if mixed else ["outside F and I"]
    return {
        "dataset_id": "video-route-example",
        "asset_class": "drone_rgb_video",
        "modality": "video",
        "source": "m3m",
        "capture_start": "2026-07-03T20:15:30Z",
        "capture_end": "2026-07-03T20:22:31Z",
        "storage_uri": "s3://ihv-cenic/example.mp4",
        "processing_state": "registered",
        "block_id": None,
        "bbox": [-122.899, 38.455, -122.899, 38.459],
        "geometry": geometry,
        "capture_path": {
            "type": "LineString",
            "coordinates": [[-122.899, 38.459], [-122.899, 38.455]],
        },
        "source_metadata": {
            "spatial_segments": [{"area": area, "sample_count": 100} for area in areas]
        },
        "reviewed_spatial_scope": {
            "status": "accepted",
            "kind": kind,
            "evidence_uri": "s3://ihv-cenic/reports/video-route/evidence.tgz",
            "evidence_sha256": "a" * 64,
        },
    }


@pytest.mark.parametrize("kind", ["mixed_route", "outside_blocks"])
def test_evidenced_video_route_needs_no_single_block(kind: str) -> None:
    """An accepted, evidenced video route scope clears block review and reaches STAC."""
    record = validate_dataset_record(_video(kind))

    assert dataset_review_reasons(record) == []
    item = dataset_to_stac_item(record)
    assert (
        item["properties"]["ihv:reviewed_spatial_scope"]
        == record.data["reviewed_spatial_scope"]
    )
    assert item["geometry"] == record.data["geometry"]


def test_missing_or_inconsistent_review_stays_in_queue() -> None:
    """Unverified, single-area, non-video, or pending records stay in the review queue."""
    base = _video("mixed_route")
    variants = []
    no_evidence = deepcopy(base)
    no_evidence["reviewed_spatial_scope"]["evidence_sha256"] = "unverified"
    variants.append(no_evidence)
    one_block = deepcopy(base)
    one_block["source_metadata"]["spatial_segments"] = [{"area": "F", "sample_count": 100}]
    variants.append(one_block)
    wrong_asset = deepcopy(base)
    wrong_asset["asset_class"] = "drone_rgb_image"
    variants.append(wrong_asset)
    pending = deepcopy(base)
    pending["processing_state"] = "needs_review"
    variants.append(pending)

    for candidate in variants[:3]:
        assert "missing block_id for spatial media" in dataset_review_reasons(
            validate_dataset_record(candidate)
        )
    assert "processing_state is needs_review" in dataset_review_reasons(
        validate_dataset_record(pending)
    )
