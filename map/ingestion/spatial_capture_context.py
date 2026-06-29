"""Capture-type context for spatial boundary filtering.

Spatial assignment and split-candidate detection both need to know whether a
media set can legitimately match Big-number UgCS route boundaries. This module
keeps that source/class/modality bundle in one documented value object so the
callers do not need to repeat loose string arguments.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from map.ingestion.spatial_kml import BlockPolygons
from map.ingestion.spatial_route_boundaries import filter_big_route_boundaries_for_capture


@dataclass(frozen=True)
class SpatialCaptureContext:
    """Describe the capture type used to scope spatial boundary candidates.

    Attributes:
        source: Capture source token such as ``m3m``, ``mini``, or ``i360``.
        asset_class: Normalized media asset class from classification.
        modality: Normalized modality from classification.
    """

    source: str | None = None
    asset_class: str | None = None
    modality: str | None = None

    @classmethod
    def from_values(
        cls,
        *,
        source: object = None,
        asset_class: object = None,
        modality: object = None,
    ) -> "SpatialCaptureContext":
        """Build a context from report values that may be missing or non-string.

        Args:
            source: Raw source value from path parsing or report metadata.
            asset_class: Raw asset-class value from classification.
            modality: Raw modality value from classification.

        Returns:
            A context with blank values normalized to ``None``.
        """

        return cls(
            source=_optional_text(source),
            asset_class=_optional_text(asset_class),
            modality=_optional_text(modality),
        )

    @classmethod
    def from_classification(
        cls,
        *,
        source: object = None,
        classification: Mapping[str, object] | None = None,
    ) -> "SpatialCaptureContext":
        """Build a context from a source token and classification payload.

        Args:
            source: Raw source value from path parsing or report metadata.
            classification: Classification mapping containing optional
                ``asset_class`` and ``modality`` values.

        Returns:
            A context with classification fields normalized the same way as
            direct ``from_values`` construction.
        """

        values = classification or {}
        return cls.from_values(
            source=source,
            asset_class=values.get("asset_class"),
            modality=values.get("modality"),
        )

    def applicable_polygons(
        self,
        block_polygons: BlockPolygons,
    ) -> dict[str, list[list[tuple[float, float]]]]:
        """Return boundary polygons applicable to this capture type.

        Big-number UgCS route boundaries are only retained for M3M multispectral
        captures; other sources keep field-block polygons and non-Big route
        evidence only.
        """

        return filter_big_route_boundaries_for_capture(
            block_polygons,
            source=self.source,
            asset_class=self.asset_class,
            modality=self.modality,
        )


def _optional_text(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


__all__ = ["SpatialCaptureContext"]
