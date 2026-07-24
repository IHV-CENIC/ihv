"""Contract tests for the CVAT-compatible SAM3 Nuclio shim."""

from __future__ import annotations

import json

from yolo.sam3_shim import cvat


def test_function_document_matches_cvat_lambda_metadata_contract() -> None:
    """Advertise the metadata CVAT's interactor discovery consumes."""
    document = cvat.function_document("pth-facebookresearch-sam3")

    annotations = document["metadata"]["annotations"]
    assert document["metadata"]["name"] == "pth-facebookresearch-sam3"
    assert annotations["type"] == "interactor"
    assert annotations["version"] == "2"
    assert json.loads(annotations["spec"]) == []
    assert document["status"]["state"] == "ready"


def test_mask_to_cvat_rle_appends_full_image_bounds() -> None:
    """Encode masks in the format the CVAT client consumes."""
    mask = [0, 0, 1, 1, 0, 1]

    assert cvat.mask_to_cvat_rle(mask, width=3, height=2) == [
        2,
        2,
        1,
        1,
        0,
        0,
        2,
        1,
    ]


def test_empty_mask_uses_cvat_empty_mask_sentinel() -> None:
    """Represent empty segmentation responses without malformed RLE."""
    assert cvat.mask_to_cvat_rle([], width=3, height=2) == [0, 0, 0, 0, 0]


def test_shape_from_mask_includes_confidence_attribute() -> None:
    """Preserve prediction confidence when the model exposes one."""
    shape = cvat.shape_from_mask([0, 1, 1, 0], width=2, height=2, confidence=0.875)

    assert shape["type"] == "mask"
    assert shape["attributes"] == [{"spec_id": 0, "value": "0.875000"}]
    assert shape["points"][-4:] == [0, 0, 1, 1]


def test_normalize_first_box_converts_cvat_rectangle_points_to_xyxy() -> None:
    """Accept CVAT's two-corner rectangle payload."""
    assert cvat.normalize_first_box([[10, 20], [4, 8]]) == [4.0, 8.0, 10.0, 20.0]
    assert cvat.normalize_first_box([[10, 20]]) is None
