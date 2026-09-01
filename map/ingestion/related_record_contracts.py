"""Define related-record kinds and persistence metadata shared by catalog backends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RelatedRecordKind = Literal["asset", "product"]


@dataclass(frozen=True)
class RelatedRecordSpec:
    """Describe the storage identity shared by one related-record kind.

    Attributes:
        kind: Logical asset or processed-product record category.
        directory_name: Local catalog directory containing the records.
        table_name: Live catalog table containing the records.
        identifier_field: Payload field containing the stable record identifier.
        audit_action: Lifecycle action written when the record is persisted.
    """

    kind: RelatedRecordKind
    directory_name: str
    table_name: str
    identifier_field: str
    audit_action: str


_RELATED_RECORD_SPECS: dict[RelatedRecordKind, RelatedRecordSpec] = {
    "asset": RelatedRecordSpec(
        kind="asset",
        directory_name="assets",
        table_name="map_catalog_assets",
        identifier_field="asset_id",
        audit_action="asset_attached",
    ),
    "product": RelatedRecordSpec(
        kind="product",
        directory_name="products",
        table_name="map_catalog_products",
        identifier_field="product_name",
        audit_action="asset_processed",
    ),
}


def related_record_spec(kind: RelatedRecordKind) -> RelatedRecordSpec:
    """Return the shared storage identity for a related-record kind.

    Args:
        kind: Asset or processed-product category to resolve.

    Returns:
        Immutable local, live, identifier, and audit metadata for the category.

    Raises:
        ValueError: If ``kind`` is not a supported related-record category.
    """

    try:
        return _RELATED_RECORD_SPECS[kind]
    except KeyError as error:
        raise ValueError(f"unsupported related-record kind: {kind}") from error


__all__ = ["RelatedRecordKind", "RelatedRecordSpec", "related_record_spec"]
