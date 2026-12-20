"""Exercise the deployed TiTiler reader against actual float-alpha GeoTIFFs.

Only the pinned TiTiler image has ``rio_tiler`` and ``titiler``, so ``make test-titiler`` and
the ``titiler-cases`` CI job run this module there with ``python -W error -m``. Pytest does not
collect this module.
"""

import importlib
from pathlib import Path
import tempfile
from types import ModuleType
import unittest
from typing import Any

import numpy as np


class TiTilerAlphaTests(unittest.TestCase):
    """Check validity and rendering through the production reader interface."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.reader: Any = importlib.import_module("map.tiler.ihv_titiler").ByteAlphaReader

    def fixture(self, dtype: str, opaque: float) -> Path:
        """Write a bounded image with valid pixels and a transparent border."""
        from affine import Affine
        import rasterio  # type: ignore[import-not-found]
        from rasterio.enums import ColorInterp  # type: ignore[import-not-found]

        path = Path(self.temp.name) / "alpha.tif"
        data = np.ones((4, 64, 64), dtype=dtype)
        data[0] *= 0.02 if dtype == "float32" else 2
        data[1] *= 0.03 if dtype == "float32" else 3
        data[2] *= 0.08 if dtype == "float32" else 8
        data[3] *= opaque
        data[:, :16, :] = 0
        if dtype == "float32" and opaque == 255:
            data[3, 32, 32] = 128
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=64,
            height=64,
            count=4,
            dtype=dtype,
            crs="EPSG:4326",
            transform=Affine(0.001, 0, -123, 0, -0.001, 39),
        ) as dataset:
            dataset.write(data)
            dataset.colorinterp = (
                ColorInterp.red,
                ColorInterp.green,
                ColorInterp.blue,
                ColorInterp.alpha,
            )
        return path

    def test_float_byte_alpha_preview_statistics_and_spatial_reads(self) -> None:
        """Keep valid samples and transparency through every affected endpoint path."""
        with self.reader(str(self.fixture("float32", 255))) as reader:
            image = reader.preview(max_size=64)
            self.assertEqual(image.array.count(), 3 * 48 * 64)
            self.assertEqual(reader.statistics(max_size=64)["b1"].valid_pixels, 48 * 64)
            image.rescale(((0, 0.1),))
            self.assertEqual((image.mask.min(), image.mask.max()), (0, 255))
            self.assertGreater(image.data.max(), 0)
            self.assertEqual(image.mask[32, 32], 128)
            part = reader.part((-123, 38.936, -122.936, 39), width=64, height=64)
            self.assertGreater(part.array.count(), 0)
            self.assertEqual(reader.point(-122.968, 38.968).array.count(), 3)
            self.assertEqual(reader.point(-122.968, 38.996).array.count(), 0)
            expression = reader.preview(expression="b1/b2", max_size=64)
            self.assertEqual(expression.array.count(), 48 * 64)
            alpha_expression = reader.preview(expression="b4", max_size=64)
            self.assertEqual(alpha_expression.array.count(), 48 * 64)
            self.assertEqual(alpha_expression.data.max(), 255)
            self.assertEqual(reader.point(-122.9675, 38.9675, expression="b4").data[0], 128)
            self.assertGreater(
                reader.part(
                    (-123, 38.936, -122.936, 39), expression="b4", width=64, height=64
                ).array.count(),
                0,
            )
            np.testing.assert_allclose(expression.array.compressed(), 2 / 3, rtol=1e-6)

    def test_statistics_keep_each_selected_band_description(self) -> None:
        """Keep each band's description for full and reordered statistics reads."""
        import rasterio

        path = self.fixture("float32", 255)
        with rasterio.open(path, "r+") as dataset:
            for index, description in enumerate(["Red", "Green", "NIR"], start=1):
                dataset.set_band_description(index, description)
        with self.reader(str(path)) as reader:
            for indexes in [(1, 2, 3), (3, 1), (1,)]:
                statistics = reader.statistics(indexes=indexes, max_size=64)
                self.assertEqual(
                    [statistics[f"b{index}"].description for index in indexes],
                    [["Red", "Green", "NIR"][index - 1] for index in indexes],
                )
                expected = [["Red", "Green", "NIR"][index - 1] for index in indexes]
                image = reader.read(indexes=indexes, max_size=64)
                self.assertEqual(image.band_descriptions, expected)
                np.testing.assert_allclose(
                    [statistics[f"b{index}"].mean for index in indexes],
                    [[0.02, 0.03, 0.08][index - 1] for index in indexes],
                    rtol=1e-6,
                )
                self.assertEqual(
                    reader.part(
                        (-123, 38.936, -122.936, 39), indexes=indexes, width=64, height=64
                    ).band_descriptions,
                    expected,
                )
                self.assertEqual(
                    reader.point(-122.968, 38.968, indexes=indexes).band_descriptions,
                    expected,
                )
            expression = reader.read(expression="b1/b2", max_size=64)
            self.assertEqual(expression.band_descriptions, ["Red/Green"])
            np.testing.assert_allclose(expression.array.compressed(), 2 / 3, rtol=1e-6)
            self.assertEqual(reader.read(indexes=4).band_descriptions, ["b4"])
            self.assertEqual(reader.read(indexes=(4, 1)).band_descriptions, ["b4", "Red"])
            self.assertEqual(reader.read().band_descriptions, ["Red", "Green", "NIR"])

    def test_uint8_alpha_retains_upstream_behavior(self) -> None:
        """Leave ordinary byte imagery on the unmodified reader path."""
        with self.reader(str(self.fixture("uint8", 255))) as reader:
            self.assertEqual(reader.preview(max_size=64).array.count(), 3 * 48 * 64)

    def test_non_geotiff_sources_are_rejected_before_reading(self) -> None:
        """Do not let a public object select another GDAL resource driver."""
        import rasterio.errors
        from rasterio.shutil import copy

        path = Path(self.temp.name) / "alternate.png"
        copy(self.fixture("uint8", 255), path, driver="PNG")
        with self.assertRaises(rasterio.errors.RasterioIOError), self.reader(str(path)):
            pass

    def test_virtual_raster_inputs_cannot_open_another_source(self) -> None:
        """Reject virtual input while keeping internal reprojection available."""
        import rasterio.errors
        from rasterio.shutil import copy

        path = Path(self.temp.name) / "indirect.vrt"
        copy(self.fixture("uint8", 255), path, driver="VRT")
        with self.assertRaises(rasterio.errors.RasterioIOError), self.reader(str(path)):
            pass

    def test_full_range_float_alpha_retains_upstream_behavior(self) -> None:
        """Leave alpha expressed in the full float range unchanged."""
        with self.reader(
            str(self.fixture("float32", float(np.finfo("float32").max)))
        ) as reader:
            self.assertEqual(reader.preview(max_size=64).array.count(), 3 * 48 * 64)

    def test_explicit_nodata_overrides_alpha(self) -> None:
        """Keep caller-selected nodata semantics ahead of alpha compatibility."""
        with self.reader(str(self.fixture("float32", 255))) as reader:
            self.assertEqual(
                reader.preview(
                    indexes=1, max_size=64, nodata=float(np.float32(0.02))
                ).array.count(),
                16 * 64,
            )


def run_cases(module: str | ModuleType = "__main__") -> int:
    """Run the cases of one module and fail unless at least one ran and none failed or skipped.

    A skipped reader case would pass ``unittest`` without checking the deployed reader, so a
    skip fails this run.

    Args:
        module: The module whose cases run, or the name of an imported module.

    Returns:
        Zero when at least one case ran and each case passed, otherwise one.
    """
    result = unittest.main(module=module, argv=["titiler_alpha_cases"], exit=False).result
    return int(not (result.testsRun and result.wasSuccessful() and not result.skipped))


if __name__ == "__main__":
    raise SystemExit(run_cases())
