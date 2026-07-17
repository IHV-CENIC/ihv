"""Validate and normalize operator field-note records.

Notes have their own observation, geometry, author, and media-attachment requirements.  Keeping
those rules independent from catalog datasets prevents note-only schema changes from expanding
the dataset contract used by registration and STAC flows.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from map.ingestion.validation import (
    ValidationError as _ValidationError,
    utc_timestamp as _utc_timestamp,
)

ALLOWED_NOTE_SCOPES = {"point", "area", "global"}
ALLOWED_NOTE_SEVERITIES = {"info", "low", "medium", "high", "critical"}


@dataclass(frozen=True)
class NoteRecord:
    """Represent one validated field note or observation record.

    Attributes:
        data: Normalized note dictionary with validated scope, observed timestamp, optional
            media attachments, and generated search text.
    """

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


def validate_note_record(record: Mapping[str, Any]) -> NoteRecord:
    """Validate and normalize a map operator note or observation.

    Args:
        record: Candidate note mapping, normally supplied by a review or observation workflow.

    Returns:
        A validated note record wrapper.

    Raises:
        ValidationError: If required fields, scope-specific geometry, attachments, or
            timestamps are invalid.
    """

    data = dict(record)
    _validate_required_fields(data)
    scope = str(data["scope"])
    _validate_enum("scope", scope, ALLOWED_NOTE_SCOPES)
    severity = str(data.get("severity") or "info")
    _validate_enum("severity", severity, ALLOWED_NOTE_SEVERITIES)
    data["severity"] = severity
    _validate_timestamp("observed_at", str(data["observed_at"]))
    _validate_geometry(scope, data.get("geometry"))
    _validate_media_uris(data.get("media_uris", []))
    data["media_uris"] = [str(uri) for uri in data.get("media_uris", [])]
    now = _utc_timestamp()
    data.setdefault("created_at", now)
    data.setdefault("updated_at", data["created_at"])
    data.setdefault("search_text", _note_search_text(data))
    _validate_timestamp("created_at", str(data["created_at"]))
    _validate_timestamp("updated_at", str(data["updated_at"]))
    return NoteRecord(data)


def _validate_required_fields(data: Mapping[str, Any]) -> None:
    """Ensure every required note field is present and truthy."""

    required = ("note_id", "scope", "text", "observed_at", "author")
    missing = [field for field in required if not data.get(field)]
    if missing:
        raise _ValidationError(f"missing required note fields: {', '.join(missing)}")


def _validate_enum(field: str, value: str, allowed: set[str]) -> None:
    """Validate that a note field value belongs to its allowed enum set."""

    if value not in allowed:
        allowed_values = ", ".join(sorted(allowed))
        raise _ValidationError(f"{field} must be one of: {allowed_values}")


def _validate_timestamp(field: str, value: str) -> None:
    """Validate that a note field contains an ISO-8601 timestamp."""

    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _ValidationError(f"{field} must be an ISO-8601 timestamp") from exc


def _validate_geometry(scope: str, geometry: Any) -> None:
    """Validate note geometry according to its requested spatial scope."""

    if scope == "global":
        return
    if not isinstance(geometry, Mapping):
        raise _ValidationError("point and area notes require GeoJSON geometry")
    geometry_type = str(geometry.get("type") or "").lower()
    if scope == "point" and geometry_type != "point":
        raise _ValidationError("point notes require Point geometry")
    if scope == "area" and geometry_type not in {"polygon", "multipolygon"}:
        raise _ValidationError("area notes require Polygon or MultiPolygon geometry")
    if "coordinates" not in geometry:
        raise _ValidationError("note geometry requires coordinates")


def _validate_media_uris(value: Any) -> None:
    """Validate optional note media attachment URIs."""

    if value is None:
        return
    if not isinstance(value, list) or not all(str(item).strip() for item in value):
        raise _ValidationError("media_uris must be a list of non-empty URI strings")


def _note_search_text(data: Mapping[str, Any]) -> str:
    """Build default note search text from the searchable note fields."""

    fields = [
        str(data.get("text") or ""),
        str(data.get("category") or ""),
        str(data.get("author") or ""),
    ]
    return " ".join(field.strip() for field in fields if field.strip())


__all__ = [
    "ALLOWED_NOTE_SCOPES",
    "ALLOWED_NOTE_SEVERITIES",
    "NoteRecord",
    "validate_note_record",
]
