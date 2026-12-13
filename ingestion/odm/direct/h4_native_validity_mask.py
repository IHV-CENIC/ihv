"""Attach a reviewed internal mask to a local copy of the December 16 H4 TIFF.

The input must be a disposable, byte-checked local copy of the retained native
orthophoto. This command changes that copy in place; it never reads or writes S3.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.enums import MaskFlags  # type: ignore[import-untyped]


SENTINEL = np.float32(2**32)
EXPECTED_WIDTH = 307_060
EXPECTED_HEIGHT = 599_500
EXPECTED_BYTES = 70_120_178_619
REVIEWED_RANGE_PATCH = (60_416, 60_928, 45_568, 46_080)
REVIEWED_RANGE_PIXELS = 4_935


def attach_mask(
    path: Path,
    report_path: Path,
    *,
    expected_grid: bool = True,
    reviewed_range_patch: tuple[int, int, int, int] | None = None,
    expected_range_pixels: int = 0,
) -> dict[str, Any]:
    """Mask invalid native pixels and admit only an exact reviewed range patch."""

    if expected_grid and path.stat().st_size != EXPECTED_BYTES:
        raise ValueError("H4 source TIFF byte count changed")
    if expected_range_pixels < 0 or (expected_range_pixels and reviewed_range_patch is None):
        raise ValueError("reviewed range pixels require a patch and nonnegative count")
    if reviewed_range_patch is not None:
        row_start, row_end, col_start, col_end = reviewed_range_patch
        if not (0 <= row_start < row_end and 0 <= col_start < col_end):
            raise ValueError("reviewed range patch must have positive bounds")
    counts = {
        "total_pixels": 0,
        "valid_pixels": 0,
        "any_zero_pixels": 0,
        "all_zero_pixels": 0,
        "any_sentinel_pixels": 0,
        "any_nonfinite_pixels": 0,
        "unexpected_range_pixels": 0,
        "unreviewed_range_pixels": 0,
    }
    unexpected: list[dict[str, Any]] = []
    mask_digest = sha256()
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK="YES"):
        with rasterio.open(path, "r+") as dataset:
            if expected_grid and (dataset.width, dataset.height) != (
                EXPECTED_WIDTH,
                EXPECTED_HEIGHT,
            ):
                raise ValueError("H4 source TIFF native grid changed")
            if dataset.count != 4 or set(dataset.dtypes) != {"float32"}:
                raise ValueError("H4 source TIFF must contain four float32 bands")
            if dataset.nodata is not None or dataset.overviews(1):
                raise ValueError("H4 source TIFF unexpectedly has nodata or overviews")
            if any(MaskFlags.all_valid not in flags for flags in dataset.mask_flag_enums):
                raise ValueError("H4 source TIFF already has a validity mask")
            for block_number, (_, window) in enumerate(dataset.block_windows(1), start=1):
                data = dataset.read(window=window)
                zero = data == 0
                sentinel = data == SENTINEL
                finite = np.isfinite(data)
                any_zero = np.any(zero, axis=0)
                any_sentinel = np.any(sentinel, axis=0)
                any_nonfinite = np.any(~finite, axis=0)
                unexpected_range = np.any(((data > 1) & ~sentinel) | (data < -1), axis=0)
                valid = ~(any_zero | any_sentinel | any_nonfinite | unexpected_range)
                if np.any(unexpected_range):
                    if reviewed_range_patch is None:
                        unreviewed = int(np.count_nonzero(unexpected_range))
                    else:
                        rows = np.arange(window.row_off, window.row_off + window.height)[
                            :, None
                        ]
                        cols = np.arange(window.col_off, window.col_off + window.width)[
                            None, :
                        ]
                        in_patch = (
                            (rows >= row_start)
                            & (rows < row_end)
                            & (cols >= col_start)
                            & (cols < col_end)
                        )
                        unreviewed = int(np.count_nonzero(unexpected_range & ~in_patch))
                    counts["unreviewed_range_pixels"] += unreviewed
                counts["total_pixels"] += int(valid.size)
                counts["valid_pixels"] += int(np.count_nonzero(valid))
                counts["any_zero_pixels"] += int(np.count_nonzero(any_zero))
                counts["all_zero_pixels"] += int(np.count_nonzero(np.all(zero, axis=0)))
                counts["any_sentinel_pixels"] += int(np.count_nonzero(any_sentinel))
                counts["any_nonfinite_pixels"] += int(np.count_nonzero(any_nonfinite))
                counts["unexpected_range_pixels"] += int(np.count_nonzero(unexpected_range))
                if len(unexpected) < 25:
                    for row, col in np.argwhere(unexpected_range)[: 25 - len(unexpected)]:
                        unexpected.append(
                            {
                                "row": int(window.row_off + row),
                                "col": int(window.col_off + col),
                                "bands": data[:, row, col].astype(float).tolist(),
                            }
                        )
                mask = valid.astype("uint8") * 255
                mask_digest.update(mask.tobytes())
                dataset.write_mask(mask, window=window)
                if block_number % 1000 == 0:
                    print(
                        f"masked_blocks={block_number} valid_pixels={counts['valid_pixels']} "
                        f"unexpected_range={counts['unexpected_range_pixels']}",
                        flush=True,
                    )
            report = {
                "schema_version": 1,
                "source_path": str(path),
                "grid": [dataset.width, dataset.height],
                "bands": dataset.count,
                "dtype": "float32",
                "sentinel": float(SENTINEL),
                "mask_rule": (
                    "all four bands finite, nonzero, different from sentinel, "
                    "and within -1 to 1"
                ),
                "reviewed_range_patch": reviewed_range_patch,
                "expected_range_pixels": expected_range_pixels,
                "mask_sha256_block_order": mask_digest.hexdigest(),
                "counts": counts,
                "unexpected_range_samples": unexpected,
            }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = report_path.with_suffix(report_path.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(report_path)
    with rasterio.open(path) as dataset:
        if MaskFlags.per_dataset not in dataset.mask_flag_enums[0]:
            raise ValueError("internal mask was not retained in H4 TIFF")
    if (
        counts["unexpected_range_pixels"] != expected_range_pixels
        or counts["unreviewed_range_pixels"]
    ):
        raise ValueError("H4 native values outside reviewed range patch need inspection")
    return report


def main() -> int:
    """Apply the mask to a disposable local TIFF copy."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = attach_mask(
        args.input,
        args.report,
        reviewed_range_patch=REVIEWED_RANGE_PATCH,
        expected_range_pixels=REVIEWED_RANGE_PIXELS,
    )
    print(json.dumps(report["counts"], sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
