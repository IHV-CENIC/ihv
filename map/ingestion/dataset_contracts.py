"""Validate, normalize, and classify review needs for map-visible datasets.

The local and live dataset components, STAC serialization, and path classifiers consume this
owner directly. Operator-note validation deliberately lives in :mod:`note_contracts` because
it has a separate schema and lifecycle.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping

from map.ingestion.contract_validation import (
    validate_enum as _validate_enum,
    validate_timestamp as _validate_timestamp,
)
from map.ingestion.validation import (
    ValidationError as _ValidationError,
    utc_timestamp as _utc_timestamp,
)

ALLOWED_ASSET_CLASSES = {
    "i360_row_video",
    "drone_rgb_image",
    "drone_rgb_video",
    "drone_multispectral",
    "sensor_timeseries",
    "derived_raster",
    "derived_3d_asset",
}

ALLOWED_PROCESSING_STATES = {
    "raw",
    "sorted",
    "registered",
    "derived",
    "published",
    "needs_review",
}

_REQUIRED_FIELDS = (
    "dataset_id",
    "asset_class",
    "modality",
    "source",
    "capture_start",
    "capture_end",
    "storage_uri",
    "processing_state",
)


def normalize_source(value: Any) -> str:
    """Normalize device-labelled iPhone source paths while preserving other tokens.

    iPhone exports are commonly stored under device-labelled folders such as ``iphone16`` while
    the catalog source contract uses the stable ``iphone`` value. Other source labels retain
    their lower-cased spelling so noncanonical values remain visible to review.

    Args:
        value: Raw source label from a path, inventory entry, or metadata payload.

    Returns:
        The canonical catalog source label, or ``"unknown"`` for an empty value.
    """

    source = str(value or "").strip().lower()
    compact = re.sub(r"[^a-z0-9]+", "", source)
    if compact.startswith("iphone"):
        return "iphone"
    if compact in {"metaglasses", "raybanmeta", "raybanmetaglasses"}:
        return "glasses"
    if compact in {"androidphone", "phone"}:
        return "phone"
    return source or "unknown"


def dataset_review_reasons(record: "DatasetRecord") -> list[str]:
    """Return stable review reasons for incomplete or ambiguous dataset metadata.

    Args:
        record: Validated dataset whose catalog readiness should be evaluated.

    Returns:
        Human-readable reasons that require an operator review record.
    """

    reasons: list[str] = []
    if record.processing_state == "needs_review":
        reasons.append("processing_state is needs_review")
    if record.asset_class != "sensor_timeseries" and not record.block_id:
        reasons.append("missing block_id for spatial media")
    if record.asset_class != "sensor_timeseries" and record.data.get("bbox") is None:
        reasons.append("missing bbox for spatial media")
    if record.data.get("assignment_confidence") in {"low", "needs_review"}:
        reasons.append("low or review-needed assignment confidence")
    if record.data.get("review_notes"):
        reasons.append("review_notes present")
    return reasons


@dataclass(frozen=True)
class DatasetRecord:
    """Represent one validated, map-visible dataset record.

    Attributes:
        data: Normalized dictionary containing the required schema fields and any additional
            metadata needed by the catalog, review queue, or downstream assets.
    """

    data: dict[str, Any]

    @property
    def dataset_id(self) -> str:
        """Return the stable dataset identifier."""

        return str(self.data["dataset_id"])

    @property
    def asset_class(self) -> str:
        """Return the normalized asset class."""

        return str(self.data["asset_class"])

    @property
    def processing_state(self) -> str:
        """Return the processing state."""

        return str(self.data["processing_state"])

    @property
    def block_id(self) -> str | None:
        """Return the assigned vineyard block when present."""

        value = self.data.get("block_id")
        return str(value) if value else None

    @property
    def source(self) -> str:
        """Return the capture source or system name."""

        return str(self.data["source"])

    @property
    def capture_date(self) -> str:
        """Return the UTC capture-start date as ``YYYY-MM-DD``."""

        return str(self.data["capture_start"])[:10]

    def to_dict(self) -> dict[str, Any]:
        """Return a copy of the normalized dataset dictionary."""

        return dict(self.data)


def validate_dataset_record(record: Mapping[str, Any]) -> DatasetRecord:
    """Validate and normalize a map dataset record.

    Args:
        record: Candidate dataset mapping, usually loaded from JSON.

    Returns:
        A validated dataset record wrapper.

    Raises:
        ValidationError: If required fields, enum values, timestamps, or bounding boxes are
            invalid.
    """

    data = dict(record)
    _validate_required_fields(data)
    _validate_enum("asset_class", str(data["asset_class"]), ALLOWED_ASSET_CLASSES)
    _validate_enum(
        "processing_state",
        str(data["processing_state"]),
        ALLOWED_PROCESSING_STATES,
    )
    _validate_timestamp("capture_start", str(data["capture_start"]))
    _validate_timestamp("capture_end", str(data["capture_end"]))
    _validate_optional_bbox(data.get("bbox"))
    now = _utc_timestamp()
    data.setdefault("created_at", now)
    data.setdefault("updated_at", data["created_at"])
    data.setdefault("processed_date", data["updated_at"])
    _validate_timestamp("created_at", str(data["created_at"]))
    _validate_timestamp("updated_at", str(data["updated_at"]))
    _validate_timestamp("processed_date", str(data["processed_date"]))
    return DatasetRecord(data)


def _validate_required_fields(data: Mapping[str, Any]) -> None:
    """Ensure every required dataset-contract field is present and truthy.

    Args:
        data: Candidate dataset mapping being normalized.

    Raises:
        ValidationError: If any required field is missing or empty.
    """

    missing = [field for field in _REQUIRED_FIELDS if not data.get(field)]
    if missing:
        raise _ValidationError(f"missing required dataset fields: {', '.join(missing)}")


def _validate_optional_bbox(value: Any) -> None:
    """Validate an optional four-number dataset bounding box."""

    if value is None:
        return
    if not isinstance(value, list | tuple) or len(value) != 4:
        raise _ValidationError("bbox must be null or a four-number list")
    if not all(isinstance(item, int | float) for item in value):
        raise _ValidationError("bbox must contain only numbers")


__all__ = [
    "ALLOWED_ASSET_CLASSES",
    "ALLOWED_PROCESSING_STATES",
    "DatasetRecord",
    "dataset_review_reasons",
    "normalize_source",
    "validate_dataset_record",
]
