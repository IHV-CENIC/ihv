"""Validated API request contracts for protected field capture."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class SessionCreateRequest(BaseModel):
    """Create a user's field-capture session."""

    started_at: datetime
    metadata: dict[str, object] = Field(default_factory=dict)


class TrackPointCreateRequest(BaseModel):
    """Append a GPS point to an owned field-capture session."""

    observed_at: datetime
    longitude: Annotated[float, Field(ge=-180, le=180)]
    latitude: Annotated[float, Field(ge=-90, le=90)]
    accuracy_meters: Annotated[float | None, Field(default=None, ge=0)] = None
    altitude_meters: float | None = None
    heading_degrees: Annotated[float | None, Field(default=None, ge=0, lt=360)] = None
    speed_mps: Annotated[float | None, Field(default=None, ge=0)] = None


class ScoutEventCreateRequest(BaseModel):
    """Create a note or scout observation at an explicitly supplied point."""

    session_id: UUID | None = None
    event_type: Literal["note", "scout_observation"]
    text: Annotated[str, Field(min_length=1, max_length=10000)]
    severity: Literal["info", "low", "medium", "high", "critical"] = "info"
    observed_at: datetime
    longitude: Annotated[float, Field(ge=-180, le=180)]
    latitude: Annotated[float, Field(ge=-90, le=90)]
    metadata: dict[str, object] = Field(default_factory=dict)
    visibility: Literal["private", "public"] = "private"


class ScoutEventVisibilityUpdateRequest(BaseModel):
    """Change one authenticated owner's event visibility without changing its contents."""

    visibility: Literal["private", "public"]


class ScoutEventEditRequest(BaseModel):
    """Replace user-editable fields of an owned record at one known revision."""

    expected_revision: Annotated[int, Field(ge=1)]
    event_type: Literal["note", "scout_observation"]
    text: Annotated[str, Field(min_length=1, max_length=10000)]
    title: Annotated[str, Field(max_length=255)]
    transcript_draft: Annotated[str, Field(max_length=10000)] = ""
    severity: Literal["info", "low", "medium", "high", "critical"]
    visibility: Literal["private", "public"]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    latitude: Annotated[float, Field(ge=-90, le=90)]


class ScoutEventRevisionRequest(BaseModel):
    """Require a known current version for deletion or recovery."""

    expected_revision: Annotated[int, Field(ge=1)]


class ScoutEventRestoreRequest(ScoutEventRevisionRequest):
    """Choose a retained version to restore into a new current version."""

    target_revision: Annotated[int, Field(ge=1)]


class PresignUploadRequest(BaseModel):
    """Request one server-owned S3 PUT URL for an event or capture session."""

    session_id: UUID | None = None
    event_id: UUID | None = None
    filename: Annotated[str, Field(min_length=1, max_length=255)]
    media_kind: Literal["photo", "audio", "video"]
    content_type: Annotated[str, Field(min_length=3, max_length=255)]
    content_length: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def requires_parent_record(self) -> "PresignUploadRequest":
        """Prevent unattached media from becoming an unowned upload surface."""

        if self.session_id is None and self.event_id is None:
            raise ValueError("an upload must belong to a session or event")
        return self


class CompleteUploadRequest(BaseModel):
    """Confirm that a presigned upload has completed and queue processing."""

    sha256: Annotated[str | None, Field(default=None, min_length=64, max_length=64)] = None
