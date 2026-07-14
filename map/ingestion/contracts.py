"""Data-contract validation for map-visible datasets."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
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

ALLOWED_NOTE_SCOPES = {"point", "area", "global"}
ALLOWED_NOTE_SEVERITIES = {"info", "low", "medium", "high", "critical"}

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


def normalize_source(value: Any) -> str:
    """Normalize known capture-source aliases used in path-derived records.

    iPhone exports are commonly stored under device-labelled folders such as ``iphone16``
    while the catalog source contract uses the stable ``iphone`` value. Other source labels
    retain their lower-cased spelling so unknown future sources remain visible to review.
    """

    source = str(value or "").strip().lower()
    compact = re.sub(r"[^a-z0-9]+", "", source)
    if compact.startswith("iphone"):
        return "iphone"
    if compact in {"i360", "insta360"}:
        return "i360"
    return source or "unknown"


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


@dataclass(frozen=True)
class NoteRecord:
    """Validated field note or observation record."""

    data: dict[str, Any]

    @property
    def note_id(self) -> str:
        """Return the stable note identifier."""

        return str(self.data["note_id"])

    @property
    def scope(self) -> str:
        """Return the note spatial scope."""

        return str(self.data["scope"])

    def to_dict(self) -> dict[str, Any]:
        """Return a copy of the normalized note dictionary."""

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


def validate_note_record(record: Mapping[str, Any]) -> NoteRecord:
    """Validate and normalize a map note or observation record."""

    data = dict(record)
    _validate_note_required_fields(data)
    scope = str(data["scope"])
    _validate_enum("scope", scope, ALLOWED_NOTE_SCOPES)
    severity = str(data.get("severity") or "info")
    _validate_enum("severity", severity, ALLOWED_NOTE_SEVERITIES)
    data["severity"] = severity
    _validate_timestamp("observed_at", str(data["observed_at"]))
    _validate_note_geometry(scope, data.get("geometry"))
    _validate_media_uris(data.get("media_uris", []))
    data["media_uris"] = [str(uri) for uri in data.get("media_uris", [])]
    now = utc_timestamp()
    data.setdefault("created_at", now)
    data.setdefault("updated_at", data["created_at"])
    data.setdefault("search_text", _note_search_text(data))
    _validate_timestamp("created_at", str(data["created_at"]))
    _validate_timestamp("updated_at", str(data["updated_at"]))
    return NoteRecord(data)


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


def _validate_note_required_fields(data: Mapping[str, Any]) -> None:
    """Ensure every required note-contract field is present and truthy."""

    required = ("note_id", "scope", "text", "observed_at", "author")
    missing = [field for field in required if not data.get(field)]
    if missing:
        raise ValidationError(f"missing required note fields: {', '.join(missing)}")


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


def _validate_note_geometry(scope: str, geometry: Any) -> None:
    """Validate note geometry according to the note spatial scope."""

    if scope == "global":
        return
    if not isinstance(geometry, Mapping):
        raise ValidationError("point and area notes require GeoJSON geometry")
    geometry_type = str(geometry.get("type") or "").lower()
    if scope == "point" and geometry_type != "point":
        raise ValidationError("point notes require Point geometry")
    if scope == "area" and geometry_type not in {"polygon", "multipolygon"}:
        raise ValidationError("area notes require Polygon or MultiPolygon geometry")
    if "coordinates" not in geometry:
        raise ValidationError("note geometry requires coordinates")


def _validate_media_uris(value: Any) -> None:
    """Validate optional note media attachment URIs."""

    if value is None:
        return
    if not isinstance(value, list) or not all(str(item).strip() for item in value):
        raise ValidationError("media_uris must be a list of non-empty URI strings")


def _note_search_text(data: Mapping[str, Any]) -> str:
    """Build default note search text from the searchable note fields."""

    fields = [
        str(data.get("text") or ""),
        str(data.get("category") or ""),
        str(data.get("author") or ""),
    ]
    return " ".join(field.strip() for field in fields if field.strip())
