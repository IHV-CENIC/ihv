"""Data-contract validation for map-visible datasets."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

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

REQUIRED_FIELDS = (
    "dataset_id",
    "asset_class",
    "modality",
    "source",
    "capture_start",
    "capture_end",
    "storage_uri",
    "processing_state",
)


class ValidationError(ValueError):
    """Raised when a map dataset record does not satisfy the planning contract."""


@dataclass(frozen=True)
class DatasetRecord:
    """Validated map dataset record.

    Attributes:
        data: Normalized dictionary containing the required schema fields and any additional
            optional metadata needed by the catalog, review queue, or downstream assets.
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
        """Return the UTC capture-start date as `YYYY-MM-DD`."""

        return str(self.data["capture_start"])[:10]

    def to_dict(self) -> dict[str, Any]:
        """Return a copy of the normalized dataset dictionary."""

        return dict(self.data)


def utc_timestamp() -> str:
    """Return an ISO-8601 UTC timestamp suitable for catalog metadata."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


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
    now = utc_timestamp()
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

    missing = [field for field in REQUIRED_FIELDS if not data.get(field)]
    if missing:
        raise ValidationError(f"missing required dataset fields: {', '.join(missing)}")


def _validate_enum(field: str, value: str, allowed: set[str]) -> None:
    """Validate that a field value belongs to the allowed enum set.

    Args:
        field: Field name being validated.
        value: Candidate field value.
        allowed: Allowed enum members for the field.

    Raises:
        ValidationError: If ``value`` is not in ``allowed``.
    """

    if value not in allowed:
        allowed_values = ", ".join(sorted(allowed))
        raise ValidationError(f"{field} must be one of: {allowed_values}")


def _validate_timestamp(field: str, value: str) -> None:
    """Validate that a field contains an ISO-8601 timestamp.

    Args:
        field: Field name being validated.
        value: Candidate timestamp string.

    Raises:
        ValidationError: If the timestamp cannot be parsed as ISO-8601.
    """

    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{field} must be an ISO-8601 timestamp") from exc


def _validate_optional_bbox(value: Any) -> None:
    """Validate an optional bounding-box payload.

    Args:
        value: Optional bounding-box value from the dataset record.

    Raises:
        ValidationError: If the bounding box is present but is not a four-number sequence.
    """

    if value is None:
        return
    if not isinstance(value, list | tuple) or len(value) != 4:
        raise ValidationError("bbox must be null or a four-number list")
    if not all(isinstance(item, int | float) for item in value):
        raise ValidationError("bbox must contain only numbers")
