"""Capture-type context for spatial boundary filtering.

Spatial assignment and split-candidate detection both need to know whether a
media set can legitimately match Big-number UgCS route boundaries. This module
keeps that source/class/modality bundle in one documented value object so the
callers do not need to repeat loose string arguments.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from map.ingestion.altitude_samples import coerce_altitude_m
from map.ingestion.spatial_kml import SpatialBoundaryPolygons
from map.ingestion.spatial_capture_boundary_policy import (
    SINGLE_BLOCK_SOURCE_TOKENS,
    filter_route_boundaries_for_capture,
)


@dataclass(frozen=True)
class SpatialCaptureContext:
    """Describe the capture type used to scope spatial boundary candidates.

    Attributes:
        source: Capture source token such as ``m3m``, ``mini``, or ``i360``.
        asset_class: Normalized media asset class from classification.
        modality: Normalized modality from classification.
        average_altitude_m: Set-level average altitude in meters when GPS
            sidecars or embedded metadata expose altitude evidence.
        altitude_summary: Set-level altitude summary, including selected
            altitude-reference provenance when available.
    """

    source: str | None = None
    asset_class: str | None = None
    modality: str | None = None
    average_altitude_m: float | None = None
    altitude_summary: Mapping[str, Any] | None = None

    @classmethod
    def from_values(
        cls,
        *,
        source: object = None,
        asset_class: object = None,
        modality: object = None,
        average_altitude_m: object = None,
        altitude_summary: Mapping[str, object] | None = None,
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
            average_altitude_m=coerce_altitude_m(average_altitude_m),
            altitude_summary=(
                MappingProxyType(dict(altitude_summary)) if altitude_summary else None
            ),
        )

    @classmethod
    def from_classification(
        cls,
        *,
        source: object = None,
        classification: Mapping[str, object] | None = None,
        altitude_summary: Mapping[str, object] | None = None,
    ) -> "SpatialCaptureContext":
        """Build a context from a source token and classification payload.

        Args:
            source: Raw source value from path parsing or report metadata.
            classification: Classification mapping containing optional
                ``asset_class`` and ``modality`` values.
            altitude_summary: Optional set-level altitude summary containing
                ``average_altitude_m``.

        Returns:
            A context with classification fields normalized the same way as
            direct ``from_values`` construction.
        """

        values = classification or {}
        altitude = altitude_summary or {}
        return cls.from_values(
            source=source,
            asset_class=values.get("asset_class"),
            modality=values.get("modality"),
            average_altitude_m=altitude.get("average_altitude_m"),
            altitude_summary=altitude,
        )

    def applicable_boundaries(
        self,
        boundaries: SpatialBoundaryPolygons,
    ) -> SpatialBoundaryPolygons:
        """Return separately typed boundary polygons applicable to this capture type.

        Big-number UgCS route boundaries are only retained for M3M multispectral
        captures; other sources keep field-block polygons and non-Big route
        evidence only.
        """

        source = self.source
        if self.asset_class == "i360_row_video":
            source = "i360"
        return SpatialBoundaryPolygons(
            vineyard_blocks=boundaries.vineyard_blocks,
            ugcs_route_boundaries=filter_route_boundaries_for_capture(
                boundaries.ugcs_route_boundaries,
                source=source,
                asset_class=self.asset_class,
                modality=self.modality,
                average_altitude_m=self.average_altitude_m,
                altitude_summary=self.altitude_summary,
            ),
        )

    def requires_single_block(self) -> bool:
        """Return whether this source must resolve to exactly one field block."""

        source = str(self.source or "").strip().lower()
        return self.asset_class == "i360_row_video" or source in SINGLE_BLOCK_SOURCE_TOKENS


def _optional_text(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


__all__ = ["SpatialCaptureContext"]
