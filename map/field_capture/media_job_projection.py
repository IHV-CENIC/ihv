"""Project claimed Field Capture media-job rows into immutable worker records."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class MediaProcessingJob:
    """Represent one atomically claimed private media record for the background worker.

    Attributes:
        job_id: Durable media-job identifier in the Field Capture queue.
        media_id: Private media record claimed by this job.
        bucket: S3-compatible bucket holding the uploaded object.
        object_key: Private storage key read by the worker.
        media_kind: Declared photo or audio type used to select processing.
        content_type: Declared upload MIME type.
        content_length: Declared object size used for worker validation.
    """

    job_id: UUID
    media_id: UUID
    bucket: str
    object_key: str
    media_kind: str
    content_type: str
    content_length: int


def media_processing_job_from_database_row(row: Sequence[Any]) -> MediaProcessingJob:
    """Project one ordered queue-claim row into an immutable worker record.

    Args:
        row: Database values selected by the media-job queue repository.

    Returns:
        A typed media-processing job with normalized UUID, text, and size values.
    """

    return MediaProcessingJob(
        job_id=UUID(str(row[0])),
        media_id=UUID(str(row[1])),
        bucket=str(row[2]),
        object_key=str(row[3]),
        media_kind=str(row[4]),
        content_type=str(row[5]),
        content_length=int(row[6]),
    )


__all__ = ["MediaProcessingJob", "media_processing_job_from_database_row"]
