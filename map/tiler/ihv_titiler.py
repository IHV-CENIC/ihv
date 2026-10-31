"""Serve ODM imagery with correct band descriptions and byte-valued float alpha."""

from functools import cached_property
from importlib import import_module
from typing import Any
import warnings

import numpy as np
from rio_tiler.constants import WGS84_CRS  # type: ignore[import-not-found]
from rio_tiler.errors import ExpressionMixingWarning  # type: ignore[import-not-found]
from rio_tiler.expression import parse_expression  # type: ignore[import-not-found]
from rio_tiler.io import Reader  # type: ignore[import-not-found]
from titiler.application import main  # type: ignore[import-not-found]

from map.tiler.public_sources import PublicRasterMiddleware


# Rasterio is an image dependency whose host typing metadata can vary.
ColorInterp = import_module("rasterio.enums").ColorInterp
_open_raster = import_module("rasterio").open


class ByteAlphaReader(Reader):
    """Keep reflectance values intact while interpreting ODM's 0..255 float alpha."""

    dataset: Any

    def __attrs_post_init__(self) -> None:
        """Open only GeoTIFF sources before applying the upstream reader setup."""
        if self.dataset is None:
            self.dataset = self._ctx_stack.enter_context(
                _open_raster(self.input, driver="GTiff")
            )
        elif self.dataset.driver != "GTiff":
            raise ValueError("Only GeoTIFF raster sources are supported.")
        super().__attrs_post_init__()

    @cached_property
    def _byte_alpha_index(self) -> int | None:
        """Detect byte-valued float alpha once from a bounded overview read."""
        if (
            self.dataset.nodata is not None
            or ColorInterp.alpha not in self.dataset.colorinterp
        ):
            return None
        index = self.dataset.colorinterp.index(ColorInterp.alpha) + 1
        if not np.issubdtype(np.dtype(self.dataset.dtypes[index - 1]), np.floating):
            return None
        alpha = self.dataset.read((index,), out_shape=(1, 64, 64))[0]
        if np.isfinite(alpha).all() and alpha.min() >= 0 and alpha.max() == 255:
            return index
        return None

    def _restore_band_descriptions(self, data: Any) -> None:
        """Match source descriptions to raw band names before expression evaluation."""
        data.band_descriptions = [
            self.dataset.descriptions[int(name[1:]) - 1] or name for name in data.band_names
        ]

    def _restore_band_metadata_and_alpha_validity(self, image: Any) -> Any:
        """Restore band descriptions and validity before statistics or expressions."""
        self._restore_band_descriptions(image)
        if self._byte_alpha_index is not None and image.alpha_mask is not None:
            alpha = image.alpha_mask
            image.array.mask = np.broadcast_to(alpha <= 0, image.array.shape).copy()
            image.alpha_mask = np.clip(alpha, 0, 255).astype("uint8")
        return image

    def read(self, indexes: Any = None, expression: str | None = None, **kwargs: Any) -> Any:
        """Normalize the source read used by previews and statistics."""
        image = self._restore_band_metadata_and_alpha_validity(
            super().read(indexes=_indexes(indexes, expression), **kwargs)
        )
        return image.apply_expression(expression) if expression else image

    def part(
        self,
        bbox: Any,
        dst_crs: Any = None,
        bounds_crs: Any = WGS84_CRS,
        indexes: Any = None,
        expression: str | None = None,
        max_size: int | None = None,
        height: int | None = None,
        width: int | None = None,
        buffer: float | None = None,
        **kwargs: Any,
    ) -> Any:
        """Normalize the spatial read used by map tiles and bounding boxes."""
        image = self._restore_band_metadata_and_alpha_validity(
            super().part(
                bbox,
                dst_crs=dst_crs,
                bounds_crs=bounds_crs,
                indexes=_indexes(indexes, expression),
                max_size=max_size,
                height=height,
                width=width,
                buffer=buffer,
                **kwargs,
            )
        )
        return image.apply_expression(expression) if expression else image

    def point(
        self,
        lon: float,
        lat: float,
        coord_crs: Any = WGS84_CRS,
        indexes: Any = None,
        expression: str | None = None,
        **kwargs: Any,
    ) -> Any:
        """Use the original alpha sample to preserve point-query validity."""
        point = super().point(
            lon, lat, coord_crs=coord_crs, indexes=_indexes(indexes, expression), **kwargs
        )
        self._restore_band_descriptions(point)
        options = {**self.options, **kwargs}
        if self._byte_alpha_index is not None and options.get("nodata") is None:
            alpha = super().point(
                lon, lat, coord_crs=coord_crs, indexes=self._byte_alpha_index, **kwargs
            )
            point.array.mask = np.broadcast_to(alpha.data[0] <= 0, point.array.shape).copy()
        return point.apply_expression(expression) if expression else point


def _indexes(indexes: Any, expression: str | None) -> Any:
    """Retain upstream expression band selection before normalizing the result."""
    if indexes and expression:
        warnings.warn(
            "Expression overrides the supplied band indexes.",
            ExpressionMixingWarning,
            stacklevel=3,
        )
    return parse_expression(expression) if expression else indexes


# Factory routes consult their reader at request time. Keep the upstream application,
# middleware, and all endpoint contracts while replacing only the COG reader.
main.cog.reader = ByteAlphaReader
app = main.app
app.add_middleware(PublicRasterMiddleware)
