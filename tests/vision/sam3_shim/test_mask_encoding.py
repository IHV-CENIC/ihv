"""Check that the SAM3 shim encodes array masks exactly like CVAT's list encoder."""

from __future__ import annotations

import numpy as np
import pytest

from vision.cvat.cvat_shim import mask_to_cvat_rle
from vision.sam3_shim.cvat import shape_from_mask


@pytest.mark.parametrize(
    "mask",
    [
        np.zeros((3, 4), np.uint8),
        np.ones((3, 4), np.uint8),
        np.array([[1, 0, 0, 1], [1, 1, 0, 0], [0, 0, 0, 1]], np.uint8),
        np.array([[0, 0, 0, 0], [0, 1, 1, 0], [0, 0, 0, 0]], np.uint8),
    ],
)
def test_array_masks_encode_like_the_list_encoder(mask):
    """Edge masks give the same CVAT points from an array as from a list."""
    height, width = mask.shape
    expected = mask_to_cvat_rle(mask.reshape(-1).tolist(), width, height)
    assert shape_from_mask(mask.reshape(-1), width, height)["points"] == expected


def test_random_array_masks_encode_like_the_list_encoder():
    """Random masks of mixed density give the same CVAT points from an array."""
    rng = np.random.default_rng(7)
    for density in (0.01, 0.5, 0.99):
        mask = (rng.random((37, 53)) < density).astype(np.uint8)
        expected = mask_to_cvat_rle(mask.reshape(-1).tolist(), 53, 37)
        points = shape_from_mask(mask.reshape(-1), 53, 37)["points"]
        assert points == expected
        assert all(type(value) is int for value in points)
