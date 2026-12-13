"""Keep the December 16 H4 band values while labeling empty native pixels."""

from __future__ import annotations

import json
from pathlib import Path

from affine import Affine
import numpy as np
import pytest
import rasterio
from rasterio.enums import MaskFlags

from ingestion.odm.direct.h4_native_validity_mask import SENTINEL, attach_mask


def _source(path: Path, data: np.ndarray) -> None:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=data.shape[2],
        height=data.shape[1],
        count=4,
        dtype="float32",
        crs="EPSG:32610",
        transform=Affine(1, 0, 0, 0, -1, 256),
        tiled=True,
        blockxsize=128,
        blockysize=128,
    ) as dataset:
        dataset.write(data)


def test_windowed_mask_preserves_all_four_float_bands(tmp_path: Path) -> None:
    """Mask zero and sentinel pixels in place and keep all four float bands unchanged."""
    source = tmp_path / "source.tif"
    report_path = tmp_path / "report.json"
    original = np.full((4, 256, 256), 0.2, dtype="float32")
    original[:, :20, :20] = SENTINEL
    original[2, 30:40, 30:40] = 0
    original[:, 50:58, 50:58] = 0
    original[0, 70:75, 70:75] = -0.05
    _source(source, original)

    report = attach_mask(source, report_path, expected_grid=False)

    expected = np.all(np.isfinite(original) & (original != 0) & (original != SENTINEL), axis=0)
    assert report["counts"] == {
        "total_pixels": 256 * 256,
        "valid_pixels": int(expected.sum()),
        "any_zero_pixels": 100 + 64,
        "all_zero_pixels": 64,
        "any_sentinel_pixels": 400,
        "any_nonfinite_pixels": 0,
        "unexpected_range_pixels": 0,
        "unreviewed_range_pixels": 0,
    }
    assert json.loads(report_path.read_text())["counts"] == report["counts"]
    with rasterio.open(source) as dataset:
        assert np.array_equal(dataset.read(), original)
        assert np.array_equal(dataset.read_masks(1) == 255, expected)
        assert MaskFlags.per_dataset in dataset.mask_flag_enums[0]
        assert dataset.count == 4 and dataset.nodata is None
        assert dataset.files == [str(source)]


def test_unexpected_native_range_stops_recovery_with_coordinates(tmp_path: Path) -> None:
    """Stop on band values outside the reviewed range and report their pixel coordinates."""
    source = tmp_path / "source.tif"
    report_path = tmp_path / "report.json"
    data = np.full((4, 256, 256), 0.2, dtype="float32")
    data[0, 17, 23] = 2.0
    data[1, 127, 211] = -2.0
    _source(source, data)

    with pytest.raises(ValueError, match="outside reviewed range"):
        attach_mask(source, report_path, expected_grid=False)

    report = json.loads(report_path.read_text())
    assert report["counts"]["unexpected_range_pixels"] == 2
    assert {(item["row"], item["col"]) for item in report["unexpected_range_samples"]} == {
        (17, 23),
        (127, 211),
    }


def test_reviewed_range_patch_masks_exact_anomalies_without_changing_bands(
    tmp_path: Path,
) -> None:
    """Mask the expected out-of-range pixels in a reviewed patch and keep band values."""
    source = tmp_path / "source.tif"
    report_path = tmp_path / "report.json"
    data = np.full((4, 256, 256), 0.2, dtype="float32")
    data[0, 17, 23] = 2.0
    data[1, 127, 211] = -2.0
    _source(source, data)

    report = attach_mask(
        source,
        report_path,
        expected_grid=False,
        reviewed_range_patch=(0, 128, 0, 256),
        expected_range_pixels=2,
    )

    assert report["counts"]["unexpected_range_pixels"] == 2
    assert report["counts"]["unreviewed_range_pixels"] == 0
    assert report["counts"]["valid_pixels"] == 256 * 256 - 2
    with rasterio.open(source) as dataset:
        assert np.array_equal(dataset.read(), data)
        assert dataset.read_masks(1)[17, 23] == 0
        assert dataset.read_masks(1)[127, 211] == 0


def test_reviewed_range_patch_rejects_anomaly_outside_its_bounds(tmp_path: Path) -> None:
    """Reject an out-of-range pixel that lies outside the reviewed patch."""
    source = tmp_path / "source.tif"
    report_path = tmp_path / "report.json"
    data = np.full((4, 256, 256), 0.2, dtype="float32")
    data[0, 17, 23] = 2.0
    data[1, 127, 211] = -2.0
    _source(source, data)

    with pytest.raises(ValueError, match="outside reviewed range patch"):
        attach_mask(
            source,
            report_path,
            expected_grid=False,
            reviewed_range_patch=(0, 128, 0, 128),
            expected_range_pixels=2,
        )
    assert json.loads(report_path.read_text())["counts"]["unreviewed_range_pixels"] == 1
