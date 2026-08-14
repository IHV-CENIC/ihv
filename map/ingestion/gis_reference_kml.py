"""Parse retained KML payloads and compose their normalized GIS projections."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import xml.etree.ElementTree as ET

from map.ingestion import gis_reference_feature_records as _feature_owner
from map.ingestion import gis_reference_kml_queries as _query_owner


@dataclass(frozen=True)
class GisReferenceKml:
    """Normalized records extracted from one retained KML payload.

    Attributes:
        document_name: Direct name of the root KML document, when present.
        features: Placemark records in source traversal order.
        containers: Document and Folder metadata in source traversal order.
        styles: Serialized Style and StyleMap definitions.
        schemas: Serialized KML Schema definitions.
        geometry_counts: Feature counts keyed by normalized geometry kind.
    """

    document_name: str | None
    features: tuple[dict[str, Any], ...]
    containers: list[dict[str, Any]]
    styles: list[dict[str, Any]]
    schemas: list[dict[str, Any]]
    geometry_counts: dict[str, int]


def parse_gis_reference_kml(payload: bytes, *, archive_id: str) -> GisReferenceKml:
    """Parse a retained KML payload into queryable GIS reference records.

    Args:
        payload: Complete KML document bytes from the source archive.
        archive_id: Stable identity copied into every feature record.

    Returns:
        Normalized document metadata, features, containers, styles, schemas, and geometry
        counts.

    Raises:
        ET.ParseError: If the payload is not well-formed XML.
        ValueError: If a KML coordinate contains a nonnumeric value.
    """
    root = ET.fromstring(payload)
    features, containers = _feature_owner.feature_records(root, archive_id)
    return GisReferenceKml(
        document_name=_query_owner.direct_text(_query_owner.document(root), "name"),
        features=features,
        containers=containers,
        styles=_query_owner.serialized_elements(root, {"Style", "StyleMap"}),
        schemas=_query_owner.serialized_elements(root, {"Schema"}),
        geometry_counts=_geometry_counts(features),
    )


def _geometry_counts(features: tuple[dict[str, Any], ...]) -> dict[str, int]:
    """Count features by normalized geometry kind in stable key order.

    Args:
        features: Normalized feature records.

    Returns:
        Alphabetically keyed geometry counts.
    """
    counts: dict[str, int] = {}
    for feature in features:
        kind = str(feature["feature_kind"])
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


__all__ = ["GisReferenceKml", "parse_gis_reference_kml"]
